"""`cf.py lessons`: read-only retrospective over past runs. Run state is made with real cf.py commands where they
exist (start, log, end); role outputs (verdicts, bundles) are hand-written because no command writes them."""
import contextlib
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("cf_lessons", ROOT / "plugins/councilflow/skills/flow/scripts/cf.py")
cf = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cf)

PY = f'"{sys.executable}"'
CRITERIA = [{"id": "AC1", "text": "empty input returns an empty slug", "command": PY + " -c \"pass\""}]


def run(*args):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = cf.main([str(a) for a in args])
    return code, out.getvalue(), err.getvalue()


def jdump(path, data):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(data, indent=2), encoding="utf-8")


def tree_hash(root):
    h = hashlib.sha256()
    for p in sorted(Path(root).rglob("*")):
        h.update(p.relative_to(root).as_posix().encode())
        if p.is_file():
            h.update(p.read_bytes())
    return h.hexdigest()


class Lessons(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)
        self.v2 = self.tmp / "v2"
        self.log = self.v2 / "runs.jsonl"
        self.crit = self.tmp / "criteria.json"
        jdump(self.crit, CRITERIA)

    def task(self, tid, fix=None, escalate=False, tokens=None):
        self.assertEqual(run("start", tid, "--runs", self.log, "--criteria", self.crit)[0], 0)
        if tokens is not None:
            run("log", self.log, json.dumps({"task_id": tid, "event": "usage", "role": "worker", "attempt": 1, "tokens": tokens}))
        if fix:
            jdump(self.v2 / tid / "verdict-a1.json", {
                "task_id": tid, "attempt": 1, "verdict": "FAIL", "regressions": [],
                "criteria": [{"id": "AC1", "result": "fail", "basis": "observed", "evidence": "exit 1"}],
                "corrections": [{"criterion": "AC1", "fix": fix, "location": "x"}]})
        if escalate:
            self.assertEqual(run("end", tid, "escalated", "--runs", self.log)[0], 0)

    def lessons(self, *extra):
        code, out, err = run("lessons", "--runs", self.log, "--dir", self.v2, *extra)
        self.assertEqual(code, 0, err)
        return json.loads(out)

    def sigs(self, report):
        return {p["signature"]: p for p in report["patterns"]}

    def test_recurring_failure_is_grouped_with_evidence(self):
        self.task("A", fix="Return '' for empty input in src/slug_a.py line 12")
        self.task("B", fix="Return 'x' for empty input in src/slug_b.py line 40")
        p = self.sigs(self.lessons())["verdict_fail_correction: return '_' for empty input in <path> line N"]
        self.assertEqual((p["count"], p["tasks"]), (2, ["A", "B"]))
        self.assertEqual([e["file"] for e in p["evidence"]], ["A/verdict-a1.json", "B/verdict-a1.json"])
        self.assertTrue(p["suggestion"].startswith("hypothesis, not a fix: "))
        crit = self.sigs(self.lessons())["verdict_fail_criterion: empty input returns an empty slug"]
        self.assertEqual(crit["count"], 2)

    def test_escalation_is_always_listed(self):
        self.task("A", escalate=True)
        r = self.lessons("--min-count", "5")
        esc = [p for p in r["patterns"] if p["kind"] == "run_escalated"]
        self.assertEqual(len(esc), 1)
        self.assertEqual((esc[0]["count"], esc[0]["tasks"]), (1, ["A"]))
        self.assertIn("runs.jsonl:", esc[0]["evidence"][0]["file"])
        self.assertIn("state_at_end", esc[0]["evidence"][0]["detail"])

    def test_signal_below_min_count_is_hidden(self):
        self.task("A")
        jdump(self.v2 / "A" / "bundle-worker-a1.json", {"role": "worker", "blocked": True, "blocked_by": ["m-x: missing: gone"]})
        r = self.lessons()
        self.assertFalse([p for p in r["patterns"] if p["kind"] == "bundle_blocked"])
        self.assertGreaterEqual(r["hidden_below_min_count"], 1)
        shown = [p for p in self.lessons("--min-count", "1")["patterns"] if p["kind"] == "bundle_blocked"]
        self.assertEqual(shown[0]["signature"], "bundle_blocked: worker: m-x: missing: gone")

    def test_missing_tokens_recur_across_tasks(self):
        self.task("A", tokens=0)
        self.task("B", tokens=None)
        run("log", self.log, json.dumps({"task_id": "B", "event": "usage", "role": "worker", "attempt": 1}))
        self.assertEqual(self.sigs(self.lessons())["dispatch_tokens_missing: worker"]["tasks"], ["A", "B"])

    def test_corrupt_files_are_skipped_with_a_warning(self):
        self.task("A")
        (self.v2 / "A" / "verdict-a1.json").write_text("{not json", encoding="utf-8")
        (self.v2 / "A" / "mutation-a1.json").write_text('{"criteria": "not a list", "status": "ran"}', encoding="utf-8")
        with open(self.log, "a", encoding="utf-8") as fh:
            fh.write("garbage line\n")
        r = self.lessons()
        self.assertTrue(any("A/verdict-a1.json" in w for w in r["warnings"]))
        self.assertTrue(any("runs.jsonl:" in w for w in r["warnings"]))
        missing = run("lessons", "--dir", self.tmp / "nowhere")
        self.assertEqual(missing[0], 0)
        self.assertTrue(json.loads(missing[1])["warnings"])

    def test_out_refuses_to_overwrite(self):
        self.task("A", escalate=True)
        out = self.tmp / "lessons.json"
        self.lessons("--out", out)
        before = out.read_bytes()
        code, _, err = run("lessons", "--runs", self.log, "--dir", self.v2, "--out", out)
        self.assertEqual(code, 2)
        self.assertEqual(out.read_bytes(), before)

    def test_never_modifies_the_run_directory(self):
        self.task("A", fix="fix it", escalate=True)
        self.task("B", fix="fix it")
        (self.v2 / "B" / "rejected").mkdir()
        jdump(self.v2 / "B" / "rejected" / "verdict-a1-1.json", {"task_id": "B", "attempt": 1, "verdict": "MAYBE"})
        before = tree_hash(self.v2)
        self.lessons("--out", self.tmp / "out.json")
        self.assertEqual(tree_hash(self.v2), before)

    def test_output_is_deterministic(self):
        self.task("B", fix="fix it", escalate=True)
        self.task("A", fix="fix it", tokens=0)
        first = run("lessons", "--runs", self.log, "--dir", self.v2)[1]
        self.assertEqual(run("lessons", "--runs", self.log, "--dir", self.v2)[1], first)

    def test_usage_errors_exit_2(self):
        for bad in (["--bogus", "x"], ["--min-count", "0"], ["--min-count"], ["--min-count", "two"]):
            self.assertEqual(run("lessons", *bad)[0], 2, bad)


if __name__ == "__main__":
    unittest.main()
