"""3.1 modes: executable specs (/cf:think save, /cf:exec start --spec, /cf:read review), role issues/findings,
the findings cache and run lessons (14-think-exec-read)."""
import json
from pathlib import Path

from helpers import ADD, CRITERIA, FIXED, RepoCase


def spec_md(workdir=".", writes=("calc.py",), criteria=CRITERIA, **extra) -> str:
    block = {"schema": "cf3-spec-1", "task": "fix add in calc", "workdir": workdir, "criteria": criteria,
             "writes": list(writes), **extra}
    return f"# Fix add\n\nMake `add` return the sum.\n\n```json cf-spec\n{json.dumps(block, indent=1)}\n```\n"


class SpecTests(RepoCase):
    def save_spec(self, text=None, to="docs/specs/fix.md", *flags):
        src = self.tmp / "spec-in.md"
        src.write_text(text or spec_md(), encoding="utf-8")
        return self.cf("think", "save", "--from", str(src), "--to", to, "--kind", "spec", *flags)

    def test_think_save_validates_and_refuses_overwrite(self):
        code, out = self.save_spec()
        self.assertEqual(code, 0, out)
        self.assertEqual(out["workdir"], ".")
        self.assertTrue((self.repo / "docs/specs/fix.md").is_file())
        self.assertIn("--force", self.save_spec()[1]["error"])
        self.assertEqual(self.save_spec(None, "docs/specs/fix.md", "--force")[0], 0)
        self.assertIn("exactly one", self.save_spec("# no block\n", "docs/x.md")[1]["error"])
        self.assertIn("outside workdir", self.save_spec(spec_md(workdir="web"), "docs/y.md")[1]["error"])
        self.assertIn("CouncilFlow's own folder", self.save_spec(None, ".councilflow/x.md")[1]["error"])

    def test_think_save_warns_on_commands_that_already_pass(self):
        code, out = self.save_spec()  # calc.py is buggy: AC1 fails, the AC2 import guard already passes
        self.assertEqual(code, 0, out)
        self.assertEqual(out["already_passing"], ["AC2"])
        self.assertIn("cannot support `verified`", out["warning"])

    def test_notes_are_saved_without_a_spec_block(self):
        src = self.tmp / "notes.md"
        src.write_text("# Ideas\n- a website\n", encoding="utf-8")
        self.assertEqual(self.ok("think", "save", "--from", str(src), "--to", "docs/ideas/site.md")["kind"], "notes")

    def test_exec_from_spec_ends_verified_and_freezes_the_spec(self):
        self.save_spec()
        out = self.ok("start", "--spec", "docs/specs/fix.md")
        self.d = Path(out["run"])
        self.assertEqual(out["spec"], "planner/SPEC.md")
        self.assertIn("the spec is the plan", out["next_action"])
        self.assertTrue((self.d / "planner/PLAN-1.json").is_file())
        self.assertEqual(json.loads((self.d / "baseline.json").read_text(encoding="utf-8"))["spec"]["writes"], ["calc.py"])
        self.to_dispatch(planner="used")
        code, v = self.save_verdict(self.verdict_obj())
        self.assertEqual(code, 0, v)
        self.assertEqual(self.ok("end", self.d, "--outcome", "verified")["status"], "VERIFIED")

    def test_start_needs_exactly_one_source_of_criteria(self):
        self.save_spec()
        self.refused("start", "--spec", "docs/specs/fix.md", "--criteria", self.jfile("c.json", CRITERIA),
                     contains="exactly one")
        self.refused("start", "--criteria", self.jfile("c.json", CRITERIA), contains="--task is required")

    def test_packet_outside_the_spec_workdir_is_refused(self):
        self.write("lib/calc2.py", "x = 1\n")
        self.save_spec(spec_md(workdir="lib", writes=("lib/calc2.py",)))
        self.d = Path(self.ok("start", "--spec", "docs/specs/fix.md")["run"])
        self.refused("packet", self.d, "--from", self.jfile("p.json", self.packet_obj(planner="used")),
                     contains="outside the spec workdir")

    def test_unknown_spec_skill_is_refused(self):
        self.save_spec(spec_md(skills=["no-such-skill"]))
        self.refused("start", "--spec", "docs/specs/fix.md", contains="not installed")

    def test_review_reports_reviewed_never_verified(self):
        self.save_spec()
        self.write("calc.py", FIXED)
        out = self.ok("review", "start", "docs/specs/fix.md")
        self.assertEqual(out["failed"], [])
        disp = json.loads((Path(out["review"]) / "REVIEW.json").read_text(encoding="utf-8"))
        v = {"schema": "cf3-verdict-1", "attempt": 1, "nonce": disp["nonce"], "outcome": "PASS",
             "criteria": [{"id": c["id"], "result": "pass", "basis": "ran it"} for c in CRITERIA],
             "command_meaningfulness": [{"id": c["id"], "meaningful": True, "would_fail_without_change": "unclear",
                                         "basis": "existing code", "evidence_refs": ["calc.py"]} for c in CRITERIA],
             "issues": [], "findings": [{"path": "calc.py", "note": "add lives here"}]}
        self.refused("review", "verdict", out["review"], "--from", self.jfile("bad.json", dict(v, nonce="x")),
                     contains="nonce")
        res = self.ok("review", "verdict", out["review"], "--from", self.jfile("v.json", v))
        self.assertEqual((res["outcome"], res["verdict"]), ("reviewed", "PASS"))
        self.assertIn("add lives here", (self.repo / ".councilflow/cache/findings.md").read_text(encoding="utf-8"))

    def test_review_pass_on_red_command_is_refused(self):
        self.save_spec()
        out = self.ok("review", "start", "docs/specs/fix.md")
        self.assertEqual(out["failed"], ["AC1"])
        nonce = json.loads((Path(out["review"]) / "REVIEW.json").read_text(encoding="utf-8"))["nonce"]
        bad = {"schema": "cf3-verdict-1", "attempt": 1, "nonce": nonce, "outcome": "PASS",
               "criteria": [{"id": c["id"], "result": "pass", "basis": "x"} for c in CRITERIA],
               "command_meaningfulness": [], "issues": [], "findings": []}
        self.refused("review", "verdict", out["review"], "--from", self.jfile("v.json", bad), contains="cannot rest")


class NotesTests(RepoCase):
    def test_report_without_issues_and_findings_is_refused(self):
        self.start()
        self.packet()
        r = self.report_obj()
        del r["issues"]
        self.refused("save-json", self.d, "--kind", "report", "--from", self.jfile("r.json", r),
                     contains="`issues` and `findings` are required")

    def test_findings_cache_marks_stale_entries(self):
        self.start()
        self.packet()
        self.write("calc.py", FIXED)
        self.report(findings=[{"path": "calc.py", "note": "add() is the only function"},
                              {"path": f"{self.d.relative_to(self.repo).as_posix()}/planner", "note": "run plans"}])
        cache = (self.repo / ".councilflow/cache/findings.json")
        self.assertEqual(json.loads(cache.read_text(encoding="utf-8"))["entries"][0]["role"], "worker")
        (self.repo / ".serena").mkdir()
        self.ok("end", self.d, "--outcome", "abandoned")
        md = (self.repo / ".serena/memories/cf_findings.md").read_text(encoding="utf-8")
        self.assertIn("add() is the only function", md)
        self.assertIn("add() is the only function (worker, 001)\n", md)
        self.write("calc.py", "def add(a, b):\n    return b + a\n")
        out = self.ok("start", "--task", "again", "--criteria", self.jfile("c.json", [ADD]))
        self.assertTrue((self.repo / out["findings_path"]).read_text(encoding="utf-8").rstrip().endswith("(stale)"))

    def test_lessons_collect_issues_failures_and_log_once(self):
        self.start()
        self.packet()
        self.write("calc.py", FIXED)
        self.report(issues=[{"what": "tests were slow", "why": "no cache", "kind": "tool", "instead": "ran one file"}])
        self.ok("check", self.d)
        self.ok("dispatch", self.d)
        self.save_verdict(self.verdict_obj(outcome="FAIL"))
        out = self.ok("lessons", self.d)
        whats = [i["what"] for i in out["lessons"]]
        self.assertIn("tests were slow", whats)
        self.assertIn("attempt 1 ended FAIL", whats)
        self.ok("lessons", self.d)
        log = (self.repo / ".councilflow/lessons.md").read_text(encoding="utf-8")
        self.assertEqual(log.count(f"## {self.d.name} "), 1)
        self.assertIn("Instead: ran one file", log)

    def test_lessons_name_the_refusal_and_keep_rejected_issues(self):
        self.start()
        self.to_dispatch()
        bad = self.verdict_obj(nonce="not-the-nonce", issues=[
            {"what": "guard criterion", "why": "passes without the change", "kind": "spec", "instead": "said no"}])
        self.assertEqual(self.save_verdict(bad)[0], 1)
        items = self.ok("lessons", self.d)["lessons"]
        rej = next(i for i in items if i["what"].startswith("cf rejected VERDICT-1-"))
        self.assertIn("nonce does not match", rej["why"])
        self.assertIn("guard criterion", [i["what"] for i in items])
