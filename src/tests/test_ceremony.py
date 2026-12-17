"""Ceremony cuts, end to end: live findings, folder globs, check scripts, the outbox, the hashed nonce."""
import json
from pathlib import Path
from unittest import mock

from helpers import ADD, FIXED, PY, RepoCase
from councilflow import cache, spec
from councilflow.state import sha

SCRIPT = 'import sys; sys.path.insert(0, ".")\nimport calc\nsys.exit(0 if calc.add(2, 2) == 4 else 1)\n'
SCRIPT_CRIT = {"id": "AC1", "text": "add returns the sum", "script": "AC1.py"}


def spec_md(writes=("calc.py",), criteria=None, script=None) -> str:
    block = {"schema": "cf3-spec-1", "task": "fix add in calc", "workdir": ".",
             "criteria": criteria or [ADD], "writes": list(writes)}
    fence = f"\n```python cf-check AC1\n{script}```\n" if script else ""
    return f"# S\n\n```json cf-spec\n{json.dumps(block)}\n```\n{fence}"


class Base(RepoCase):
    def start_spec(self, text, *flags):
        p = self.tmp / "spec.md"
        p.write_text(text, encoding="utf-8", newline="\n")
        out = self.ok("start", "--spec", str(p), *flags)
        self.d = Path(out["run"])
        return out

    def baseline(self):
        return json.loads((self.d / "baseline.json").read_text(encoding="utf-8"))

    def put(self, path, obj):
        path = Path(path)
        path.write_text(json.dumps(obj), encoding="utf-8")


class LiveFindingsTests(Base):
    def test_saved_report_renders_findings_at_once(self):
        self.start()
        self.packet()
        self.write("calc.py", FIXED)
        self.report(findings=[{"path": "calc.py", "note": "add lives here"}])
        text = (self.repo / ".councilflow/cache/findings.md").read_text(encoding="utf-8")
        self.assertIn("add lives here", text)

    def test_refused_report_adds_nothing(self):
        self.start()
        self.packet()
        code, _ = self.cf("save-json", self.d, "--kind", "report", "--from", self.jfile(
            "r.json", self.report_obj(attempt=2, findings=[{"path": "calc.py", "note": "ghost"}])))
        self.assertEqual(code, 1)
        self.assertFalse((self.repo / ".councilflow/cache/findings.md").exists())

    def test_packet_prints_findings_path(self):
        self.start()
        cache.record(self.repo, "worker", "001_x", [{"path": "calc.py", "note": "n"}])
        self.assertEqual(self.packet()["findings_path"], ".councilflow/cache/findings.md")


class ExpansionStartTests(Base):
    def setUp(self):
        super().setUp()
        self.write("docs/a.md", "a")
        self.write("docs/b.md", "b")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "docs")
        self.write("docs/c.md", "c")  # untracked

    def test_start_expands_and_packet_freezes_exact_files(self):
        out = self.start_spec(spec_md(("docs/**", "calc.py")))
        self.assertEqual(out["expansion"], {"docs/**": 3})
        self.assertEqual(self.baseline()["spec"]["writes"], ["calc.py", "docs/a.md", "docs/b.md", "docs/c.md"])
        self.packet(writes=["docs/**"])
        frozen = json.loads((self.d / "lead/PACKET-1.json").read_text(encoding="utf-8"))
        self.assertEqual(frozen["writes"], ["docs/a.md", "docs/b.md", "docs/c.md"])

    def test_new_file_is_a_scope_problem(self):
        self.start_spec(spec_md(("docs/**", "calc.py")))
        self.packet(writes=["docs/**", "calc.py"], planner="used")
        self.write("docs/new.md", "n")
        self.write("calc.py", FIXED)
        self.report(changed=["calc.py"])
        out = self.ok("check", self.d)
        self.assertIn("changed outside the declared writes: docs/new.md", " ".join(out["scope_problems"]))

    def test_empty_glob_refused(self):
        p = self.tmp / "s.md"
        p.write_text(spec_md(("empty/**",)), encoding="utf-8")
        self.refused("start", "--spec", str(p), contains="matches no files")

    def test_cap(self):
        p = self.tmp / "s.md"
        p.write_text(spec_md(("docs/**",)), encoding="utf-8")
        with mock.patch.object(spec, "EXPAND_CAP", 2):
            self.refused("start", "--spec", str(p), contains="--allow-large-expansion")
            self.assertEqual(self.ok("start", "--spec", str(p), "--allow-large-expansion")["expansion"], {"docs/**": 3})

    def test_undeclared_packet_glob_refused(self):
        self.start_spec(spec_md(("docs/**", "calc.py")))
        self.refused("packet", self.d, "--from", self.jfile("p.json", self.packet_obj(writes=["calc.py", "src/**"])),
                     contains="folder glob the spec did not declare")


class ScriptRunTests(Base):
    def start_script(self, *flags):
        return self.start_spec(spec_md(criteria=[SCRIPT_CRIT], script=SCRIPT), *flags)

    def test_script_runs_pins_and_is_tamper_evident(self):
        self.start_script()
        self.assertEqual((self.d / "checks/AC1.py").read_text(encoding="utf-8"), SCRIPT)
        c = self.baseline()["criteria"][0]
        self.assertEqual(c["script_sha256"], sha(SCRIPT.encode()))
        self.assertIn("AC1.py", c["command"])
        self.packet(planner="used")
        self.write("calc.py", FIXED)
        self.report()
        self.assertEqual(self.ok("check", self.d)["failed"], [])
        (self.d / "checks/AC1.py").write_text("import sys\nsys.exit(0)\n", encoding="utf-8")
        self.assertTrue(self.cf("next", self.d)[1].get("tampered"))

    def test_script_fails_on_buggy_code(self):
        self.start_script()
        self.packet(planner="used")
        self.report()
        self.assertTrue(self.ok("check", self.d)["failed"])

    def test_criteria_file_with_script_refused(self):
        self.refused("start", "--task", "t", "--criteria", self.jfile("c.json", [SCRIPT_CRIT]),
                     contains="script criteria need --spec")

    def test_mutation_probe_discriminates_script(self):
        self.start_script("--mutation-probe", "on")
        self.packet(planner="used")
        self.write("calc.py", FIXED)
        self.report()
        self.ok("check", self.d)
        out = self.ok("mutate", self.d)
        self.assertEqual(out["not_discriminating"], [])


class OutboxTests(Base):
    def test_report_and_verdict_from_outbox(self):
        self.start()
        out = self.packet()
        self.assertTrue(out["outbox"].replace("\\", "/").endswith("outbox/report-1.json"))
        self.assertIn("outbox", self.ok("next", self.d)["outbox"])
        self.write("calc.py", FIXED)
        self.put(out["outbox"], self.report_obj())
        self.ok("save-json", self.d, "--kind", "report")
        self.assertFalse(Path(out["outbox"]).exists())
        self.ok("check", self.d)
        disp = self.ok("dispatch", self.d)
        self.assertTrue(disp["outbox"].replace("\\", "/").endswith("outbox/verdict-1.json"))
        self.put(disp["outbox"], self.verdict_obj())
        self.assertEqual(self.ok("save-json", self.d, "--kind", "verdict")["state"], "PASSED")
        self.assertFalse(Path(disp["outbox"]).exists())

    def test_wrong_nonce_in_outbox_refused_and_deleted(self):
        self.start()
        self.to_dispatch()
        box = self.d / "outbox/verdict-1.json"
        self.put(box, self.verdict_obj(nonce="wrong"))
        self.refused("save-json", self.d, "--kind", "verdict", contains="nonce")
        self.assertFalse(box.exists())
        self.assertTrue(list((self.d / "rejected").glob("VERDICT-1-*.json")))

    def test_missing_outbox_refused(self):
        self.start()
        self.packet()
        self.refused("save-json", self.d, "--kind", "report", contains="report-1.json")

    def test_plan_needs_from(self):
        self.start()
        self.refused("save-json", self.d, "--kind", "plan", contains="--from is required")

    def test_next_shows_outbox_in_dispatch_worker(self):
        self.start()
        self.packet()
        self.assertTrue(self.ok("next", self.d)["outbox"].replace("\\", "/").endswith("outbox/report-1.json"))


class NonceDispatchTests(Base):
    def test_only_hash_stored(self):
        self.start()
        self.packet()
        self.write("calc.py", FIXED)
        self.report()
        self.ok("check", self.d)
        raw = self.ok("dispatch", self.d)["nonce"]
        disp = json.loads((self.d / "cf/DISPATCH-1.json").read_text(encoding="utf-8"))
        self.assertNotIn("nonce", disp)
        self.assertEqual(disp["nonce_sha256"], sha(raw.encode()))
        self.assertEqual(self.save_verdict(self.verdict_obj())[0], 0)

    def test_hash_echoed_as_nonce_refused(self):
        self.start()
        self.to_dispatch()
        h = json.loads((self.d / "cf/DISPATCH-1.json").read_text(encoding="utf-8"))["nonce_sha256"]
        code, out = self.save_verdict(self.verdict_obj(nonce=h))
        self.assertEqual(code, 1)
        self.assertIn("nonce", out["error"])
