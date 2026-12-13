# E1: a criterion may pin its own command timeout (integer seconds 1..3600); cf.py check honours it; bad values are refused.
import json, sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path("tests").resolve()))
from test_flow_integrity import Flow, cf, run  # existing fixture drives the real CLI

SLEEP = "python -c \"import time; time.sleep(4)\""
class Timeout(Flow):
    def test_a_pinned_timeout_is_honoured_by_check(self):
        crit = [{"id": "AC1", "text": "slow command with a short pinned timeout", "command": SLEEP, "timeout": 1},
                {"id": "AC2", "text": "slow command with a long pinned timeout", "command": SLEEP, "timeout": 30}]
        self.to_verifier(crit, stage3=False)
        base = json.loads((self.dir / "baseline.json").read_text(encoding="utf-8"))
        pinned = {c["id"]: c.get("timeout") for c in base["criteria"]}
        self.assertEqual(pinned, {"AC1": 1, "AC2": 30}, "baseline.json must pin each criterion's timeout")
        rows = {r["id"]: r for r in json.loads((self.dir / "check-a1.json").read_text(encoding="utf-8"))["criteria"]}
        self.assertEqual(rows["AC1"]["result"], "fail"); self.assertIn("timeout after 1s", rows["AC1"]["evidence"])
        self.assertEqual(rows["AC2"]["result"], "pass", rows["AC2"]["evidence"])

    def test_invalid_timeouts_are_refused_at_start(self):
        for bad in (0, -5, 3601, "10", True, 1.5):
            with self.subTest(bad=bad):
                crit = [{"id": "AC1", "text": "t", "command": "python -c \"pass\"", "timeout": bad}]
                cfile = Path(self.tmp) / "bad.json"; cfile.write_text(json.dumps(crit), encoding="utf-8")
                code, _, _ = run("start", "TB", "--runs", Path(self.tmp) / "b.jsonl", "--criteria", cfile)
                self.assertNotEqual(code, 0, f"timeout {bad!r} must be refused")

    def test_default_stays_120_seconds(self):
        self.assertEqual(cf.EXEC_TIMEOUT, 120)

if __name__ == "__main__":
    r = unittest.main(exit=False, verbosity=1).result
    sys.exit(0 if r.wasSuccessful() and r.testsRun == 3 and not r.skipped else 1)
