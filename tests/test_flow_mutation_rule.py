"""Table tests for the mutation-evidence rule (cfmutation), plus the gate's fail-closed path on a bad file."""
import importlib.util
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_flow_integrity as integrity  # noqa: E402  (the run fixture)

SCRIPTS = Path(__file__).resolve().parents[1] / "plugins/councilflow/skills/flow/scripts"
spec = importlib.util.spec_from_file_location("cfmutation_rule", SCRIPTS / "cfmutation.py")
rule = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rule)

PACKET = {"task_id": "t", "criteria": [{"id": "C1", "command": "x"}, {"id": "C2", "text": "no command"}]}


def result(status="ran", **row):
    row = {"id": "C1", "control_exit": 0, "baseline_exit": 1, "discriminates": True, **row}
    return {"schema": "cf-mutation-1", "task_id": "t", "attempt": 1, "status": status, "reason": "r",
            "packet_sha256": "p", "report_sha256": "q", "criteria": [row] if status == "ran" else []}


class RuleTests(unittest.TestCase):
    def test_table(self):
        cases = [  # name, mutation file, has errors, unproven ids
            ("discriminates", result(), False, []),
            ("passes reverted", result(baseline_exit=0, discriminates=False), False, ["C1"]),
            ("inconclusive", result(control_exit=1, discriminates=None, reason="control failed"), False, ["C1"]),
            ("unavailable", result("unavailable"), False, ["C1"]),
            ("error", result("error"), False, ["C1"]),
            ("missing", None, True, ["C1"]),
            ("empty", {}, True, ["C1"]),
            ("stale", {**result(), "report_sha256": "old"}, True, ["C1"]),
            ("contradictory row", result(baseline_exit=0), True, ["C1"]),
            ("row omitted", {**result(), "criteria": []}, True, ["C1"]),
        ]
        for name, m, bad, unproven in cases:
            with self.subTest(name):
                ev = rule.evaluate(m, PACKET, 1, "p", "q")
                self.assertEqual(bool(ev.errors), bad, ev.errors)
                self.assertEqual(list(ev.unproven), unproven)
                self.assertEqual(list(rule.blocked(ev, set(), "mutation-a1.json")), unproven)
                self.assertEqual(rule.blocked(ev, {"C1"}, "mutation-a1.json"), {})

    def test_summary_counts_commands_from_the_packet(self):
        self.assertEqual(rule.summary(result("unavailable"), None, PACKET)["needs_regression_guard"], 1)


class DirectGateTests(integrity.Flow):
    def test_gate_alone_refuses_an_unguarded_pass_when_the_mutation_file_is_unusable(self):
        nonce = self.to_verifier()
        verdict = self.verdict_file(1, nonce=nonce)
        for a in verdict["command_assessments"]:
            a.pop("regression_guard", None)
        packet = json.loads((self.dir / "packet-a1.json").read_text(encoding="utf-8"))
        path = self.dir / "mutation-a1.json"
        for name, damage in (("unreadable", lambda: path.write_text("{", encoding="utf-8")), ("missing", path.unlink)):
            with self.subTest(name):
                damage()
                errors, nxt = integrity.cf.check_independent_verdict(self.dir, 1, packet, verdict)
                self.assertEqual(nxt, "invalid")
                self.assertTrue(any("the mutation file is unusable" in e for e in errors), errors)


if __name__ == "__main__":
    unittest.main()
