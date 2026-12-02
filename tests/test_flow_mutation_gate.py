"""CouncilFlow 2.x mutation gate: inconclusive rows that must still be guarded (needs_guard), and the malformed-evidence summary."""
import json
import unittest
from unittest import mock

from test_flow_exec_safety import ADD, IMPORTS, PY, ExecCase
from test_flow_integrity import cf, jdump

# passes in the unreverted copy (add is fixed there), hangs once calc.py is reverted to the buggy base
HANGS_AFTER_REVERT = {"id": "AC3", "text": "hangs only after the revert", "command":
                      f"{PY} -c \"import calc, sys, time; sys.exit(0) if calc.add(2, 2) == 4 else time.sleep(60)\""}


class InconclusiveGateTests(ExecCase):
    def mutation(self):
        return {r["id"]: r for r in json.loads((self.dir / "mutation-a1.json").read_text(encoding="utf-8"))["criteria"]}

    def refused_then_guarded(self, crit, nonce, ids, phrase):
        """A PASS without regression_guard is refused naming the case; with it the run ends verified."""
        v = self.verdict_file(1, nonce=nonce, criteria=crit)
        code, _, err = self.end_verified()
        self.assertEqual(code, 2)
        for i in ids:
            self.assertIn(f"criterion {i}: its command {phrase}", err)
        for a in v["command_assessments"]:
            if a["id"] in ids:
                a.update(regression_guard=True, reason="guards the behaviour the probe could not run")
        jdump(self.dir / "verdict-a1.json", v)
        code, _, err = self.end_verified()
        self.assertEqual(code, 0, err)

    def test_reverted_run_timeout_needs_regression_guard(self):
        repo = self.git_repo()
        self.chdir(repo)
        crit = [ADD, HANGS_AFTER_REVERT]
        with mock.patch.object(cf, "EXEC_TIMEOUT", 5):
            nonce = self.to_verifier(crit, changed=["calc.py"], repo=repo)
        row = self.mutation()["AC3"]
        self.assertEqual((row["control_exit"], row["baseline_exit"], row["discriminates"], row["needs_guard"]), (0, None, None, True))
        self.assertNotIn("needs_guard", self.mutation()["AC1"])
        self.refused_then_guarded(crit, nonce, ["AC3"], "was not run or its reverted run timed out")

    def test_absolute_path_command_needs_regression_guard(self):
        repo = self.git_repo()
        self.chdir(repo)
        crit = [ADD] + [{"id": f"P{i}", "text": "uses the absolute path", "command":
                         f"{PY} -c \"import sys; sys.path.insert(0, r'{p}'); import calc; sys.exit(0 if calc.add(2, 2) == 4 else 1)\""}
                        for i, p in enumerate([str(repo), repo.as_posix()])]
        nonce = self.to_verifier(crit, changed=["calc.py"], repo=repo)
        rows = self.mutation()
        for i in ("P0", "P1"):
            self.assertEqual((rows[i]["control_exit"], rows[i]["discriminates"], rows[i]["needs_guard"]), (None, None, True))
        self.refused_then_guarded(crit, nonce, ["P0", "P1"], "was not run or its reverted run timed out")

    def test_control_failed_row_stays_non_blocking(self):
        repo = self.git_repo()
        self.chdir(repo)
        needs_git = {"id": "AC3", "text": "t", "command": f"{PY} -c \"import os, sys; sys.exit(0 if os.path.isdir('.git') else 1)\""}
        crit = [ADD, needs_git]
        nonce = self.to_verifier(crit, changed=["calc.py"], repo=repo)
        row = self.mutation()["AC3"]
        self.assertEqual((row["control_exit"], row["discriminates"]), (1, None))
        self.assertNotIn("needs_guard", row)
        self.verdict_file(1, nonce=nonce, criteria=crit)
        code, _, err = self.end_verified()
        self.assertEqual(code, 0, err)

    def test_validate_mutation_checks_needs_guard(self):
        repo = self.git_repo()
        self.chdir(repo)
        self.to_verifier([ADD, IMPORTS], changed=["calc.py"], repo=repo)
        packet = json.loads((self.dir / "packet-a1.json").read_text(encoding="utf-8"))
        path = self.dir / "mutation-a1.json"
        original = json.loads(path.read_text(encoding="utf-8"))

        def errors(index, **fields):
            m = json.loads(json.dumps(original))
            m["criteria"][index].update(fields)
            jdump(path, m)
            return cf.validate_mutation(self.dir, 1, packet)

        self.assertEqual(errors(0), [])  # rows without the key are legacy-compatible
        self.assertTrue(errors(0, needs_guard="yes"))
        self.assertTrue(errors(0, needs_guard=True))  # discriminates True
        self.assertTrue(errors(1, needs_guard=True))  # discriminates False
        self.assertEqual(errors(0, control_exit=None, baseline_exit=None, discriminates=None,
                                reason="not run", needs_guard=True), [])

    def test_malformed_capability_evidence_does_not_crash_end_verified(self):
        repo = self.git_repo()
        self.chdir(repo)
        nonce = self.to_verifier([ADD], changed=["calc.py"], repo=repo)
        self.verdict_file(1, nonce=nonce, criteria=[ADD])
        # _load rejects a JSON list, so capability_report sees no host evidence; the file never reaches the summary as a list
        (self.dir / "host-evidence-verifier-a1.json").write_text("[]", encoding="utf-8")
        # any AttributeError from the report is recorded in the summary instead of aborting the end
        with mock.patch.object(cf, "capability_report", side_effect=AttributeError("'list' object has no attribute 'get'")):
            code, _, err = self.end_verified()
        self.assertEqual(code, 0, err)
        last = [json.loads(line) for line in self.log.read_text(encoding="utf-8").splitlines()][-1]
        self.assertIn("has no attribute", last["evidence"]["capability_summary"]["error"])


if __name__ == "__main__":
    unittest.main()
