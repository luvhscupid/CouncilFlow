"""M1 acceptance: the full offline lifecycle with an empty skill profile, and FAIL -> retry -> PASS."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import unittest

from helpers import CRITERIA, FIXED, SRC, WRONG, RepoCase


class LifecycleTests(RepoCase):
    def test_start_to_verified(self):
        self.verified_run()
        self.assertEqual(self.ok("next", self.d)["next_action"], "run `cf end <run> --outcome verified`")
        self.assertEqual(self.ok("end", self.d, "--outcome", "verified")["status"], "VERIFIED")
        self.assertEqual(self.run_json()["status"], "VERIFIED")
        self.assertEqual(self.ledger_tail(), "commit")
        # OD-2 layout: numbered, dated, slugged run folder with per-role files
        self.assertRegex(self.d.name, r"^001_\d{4}-\d{2}-\d{2}_\d{4}_fix-add-in-calc$")
        for p in ("baseline.json", "cf/START-SNAPSHOT.json", "cf/HOST.json", "cf/SKILLS-SNAPSHOT.json",
                  "lead/PACKET-1.json", "worker/REPORT-1.json", "cf/CHECK-1.json", "cf/DISPATCH-1.json",
                  "verifier/VERDICT-1.json", "checkpoint.md"):
            self.assertTrue((self.d / p).is_file(), p)
        index = (self.repo / ".councilflow/lib/index.md").read_text(encoding="utf-8")
        self.assertIn(f"{self.d.name} · VERIFIED", index)
        check = json.loads((self.d / "cf/CHECK-1.json").read_text(encoding="utf-8"))
        self.assertFalse(check["independent"])

    def test_fail_retry_pass(self):
        self.start()
        self.to_dispatch(code=WRONG)
        code, out = self.save_verdict(self.verdict_obj(outcome="FAIL"))
        self.assertEqual(code, 0, out)
        self.assertEqual(self.run_json()["state"], "FAILED")
        out = self.ok("retry", self.d)
        self.assertEqual((out["attempt"], out["prior_failure"]), (2, "verifier/VERDICT-1.json"))
        self.to_dispatch(code=FIXED, attempt=2)
        packet = json.loads((self.d / "lead/PACKET-2.json").read_text(encoding="utf-8"))
        self.assertEqual(packet["prior_failure"], "verifier/VERDICT-1.json")
        code, out = self.save_verdict(self.verdict_obj(attempt=2), "v2.json")
        self.assertEqual(code, 0, out)
        self.ok("end", self.d, "--outcome", "verified")
        self.assertEqual([a["result"] for a in self.run_json()["attempts"]], ["FAIL", "PASS"])

    def test_planner_used_needs_a_plan(self):
        self.start()
        self.refused("packet", self.d, "--from", self.jfile("p.json", self.packet_obj(planner="used")),
                     contains="no plan was saved")
        plan = {"schema": "cf3-plan-1", "attempt": 1, "summary": "one-line fix", "risks": [], "issues": [], "findings": []}
        self.ok("save-json", self.d, "--kind", "plan", "--from", self.jfile("plan.json", plan))
        self.ok("packet", self.d, "--from", self.jfile("p.json", self.packet_obj(planner="used")))

    def test_planner_skip_refused_for_prose_criteria_or_many_files(self):
        self.start(CRITERIA + [{"id": "AC3", "text": "the docstring reads well"}])
        self.refused("packet", self.d, "--from", self.jfile("p.json", self.packet_obj()), contains="Planner may be skipped")

    def test_real_cli_entry_point(self):
        """The same lifecycle start works through `python -m councilflow` in a fresh process."""
        crit = self.jfile("c.json", CRITERIA)
        r = subprocess.run([sys.executable, "-m", "councilflow", "start", "--task", "t", "--criteria", crit],
                           cwd=self.repo, capture_output=True, text=True, env={**os.environ, "PYTHONPATH": str(SRC)})
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(json.loads(r.stdout)["ok"])

    def test_core_never_imports_the_2x_plugin(self):
        for py in (SRC / "councilflow").rglob("*.py"):
            text = py.read_text(encoding="utf-8")
            self.assertIsNone(re.search(r"^\s*(from|import)\s+.*plugins", text, re.M), py)
            self.assertNotIn("plugins/councilflow", text, py)

    def test_every_gate_names_the_failure_it_prevents(self):
        gates = (SRC / "councilflow" / "gates.py").read_text(encoding="utf-8")
        for fn in ("def pin", "def planner_skip", "def scope", "def unchanged_since", "def verdict(", "def meaningfulness"):
            body = gates.split(fn, 1)[1].split("\ndef ", 1)[0]
            self.assertIn("# Prevents:", body, fn)



class RecheckTests(RepoCase):
    def test_tree_moved_after_check_then_recheck_before_dispatch(self):
        # M6 live finding: a Lead deleted helper files after `cf check`; the run must be recoverable by re-measuring.
        self.start()
        self.packet()
        self.write("calc.py", FIXED)
        self.report()
        self.write("helper.json", "{}")
        self.assertTrue(self.ok("check", self.d)["scope_problems"])
        (self.repo / "helper.json").unlink()
        self.refused("dispatch", self.d, contains="run `cf check <run>` again")
        self.assertEqual(self.ok("check", self.d)["scope_problems"], [])
        self.ok("dispatch", self.d)
        self.assertEqual(len(list((self.d / "rejected").glob("CHECK-1-superseded-*.json"))), 1)
        code, out = self.save_verdict(self.verdict_obj())
        self.assertEqual(code, 0, out)
        self.assertEqual(self.ok("end", self.d, "--outcome", "verified")["status"], "VERIFIED")


class RunsOverviewTests(RepoCase):
    def test_runs_is_read_only_and_reports_tampering(self):
        self.verified_run()
        self.ok("end", self.d, "--outcome", "verified")
        before = sorted((p.as_posix(), p.stat().st_mtime_ns) for p in self.d.rglob("*"))
        rows = self.ok("runs")["runs"]
        self.assertEqual([(r["status"], r["integrity"]) for r in rows], [("VERIFIED", "ok")])
        self.assertEqual(sorted((p.as_posix(), p.stat().st_mtime_ns) for p in self.d.rglob("*")), before)
        (self.d / "lead/PACKET-1.json").write_text("{}", encoding="utf-8")
        self.assertIn("not verified", self.ok("runs")["runs"][0]["integrity"])

if __name__ == "__main__":
    unittest.main()
