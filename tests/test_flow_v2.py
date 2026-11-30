"""CouncilFlow 2.0 helper and agent-file tests. Offline: these check the handoff rules, not live agents."""
import copy
import importlib.util
import json
from pathlib import Path
import re
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
FLOW = ROOT / "plugins/councilflow/skills/flow"
AGENTS = ROOT / "plugins/councilflow/agents"
spec = importlib.util.spec_from_file_location("cf2", FLOW / "scripts/cf.py")
cf = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cf)

PACKET = {
    "task_id": "T1", "attempt": 1, "objective": "Add --currency flag",
    "context": "receipt.py prints totals. [12 items compressed to 3. hash=abcdef0123]",
    "instructions": ["add flag", "thread it to format"], "files": ["receipt.py"],
    "constraints": ["no new deps"],
    "criteria": [{"id": "AC1", "text": "--currency USD prints $", "check": "python receipt.py --currency USD"},
                 {"id": "AC2", "text": "default output unchanged", "check": "pytest"}],
    "expected_output": "report JSON", "tests": ["pytest -q"], "decisions": [],
    "worker": {"model": "sonnet", "effort": "medium", "reason": "two-function change"},
}


def frontmatter(path):
    m = re.match(r"---\n(.*?)\n---\n", path.read_text(encoding="utf-8"), re.S)
    return dict(line.split(": ", 1) for line in m.group(1).splitlines())


class PacketTests(unittest.TestCase):
    def test_valid_packet_with_compressed_context(self):
        self.assertEqual(cf.check_packet(PACKET), [])

    def test_compressed_criteria_rejected(self):
        p = copy.deepcopy(PACKET)
        p["criteria"][0]["text"] = "[5 items compressed. hash=abcdef0123]"
        self.assertTrue(any("compression marker" in e for e in cf.check_packet(p)))

    def test_unsupported_worker_tiers_rejected(self):
        for model, effort in (("haiku", "medium"), ("sonnet", "low"), ("gpt4", "high"), ("opus", None)):
            p = copy.deepcopy(PACKET)
            p["worker"] = {"model": model, "effort": effort, "reason": "x"}
            self.assertTrue(cf.check_packet(p), (model, effort))

    def test_router_floor_enforced_unless_overridden(self):
        p = copy.deepcopy(PACKET)
        p["route"] = {"worker_floor": {"model": "opus", "effort": "medium"}}
        self.assertTrue(any("router floor" in e for e in cf.check_packet(p)))
        p["worker"]["override_reason"] = "change is mechanical despite tag"
        self.assertEqual(cf.check_packet(p), [])

    def test_retry_cannot_change_criteria(self):
        retry = copy.deepcopy(PACKET)
        retry.update(attempt=2, prior_failure=[{"criterion": "AC1", "fix": "x"}])
        self.assertEqual(cf.check_packet(retry, PACKET), [])
        retry["criteria"] = retry["criteria"][:1]  # dropping a failed criterion = weakening
        self.assertTrue(any("criteria" in e for e in cf.check_packet(retry, PACKET)))
        no_failure = copy.deepcopy(PACKET)
        no_failure["attempt"] = 2
        self.assertTrue(any("prior_failure" in e for e in cf.check_packet(no_failure, PACKET)))

    def test_missing_fields(self):
        self.assertIn("missing field: criteria", cf.check_packet({k: v for k, v in PACKET.items() if k != "criteria"}))


class ReportTests(unittest.TestCase):
    def test_worker_cannot_self_approve(self):
        r = {"task_id": "T1", "attempt": 1, "status": "done", "changed_files": [], "commands": [], "verdict": "PASS"}
        self.assertTrue(any("self-evaluate" in e for e in cf.check_report(PACKET, r)))

    def test_blocked_needs_reason(self):
        r = {"task_id": "T1", "attempt": 1, "status": "blocked", "changed_files": [], "commands": []}
        self.assertTrue(cf.check_report(PACKET, r))
        r["blocker"] = "AC1 currency symbol table not specified"
        self.assertEqual(cf.check_report(PACKET, r), [])


class VerdictTests(unittest.TestCase):
    def verdict(self, v, results, **extra):
        return {"task_id": "T1", "attempt": extra.pop("attempt", 1), "verdict": v,
                "criteria": [{"id": i, "result": r, "evidence": "pytest exit 0"} for i, r in results], **extra}

    def test_pass(self):
        self.assertEqual(cf.check_verdict(PACKET, self.verdict("PASS", [("AC1", "pass"), ("AC2", "pass")])), ([], "done"))

    def test_pass_with_unverified_is_invalid(self):
        errors, nxt = cf.check_verdict(PACKET, self.verdict("PASS", [("AC1", "pass"), ("AC2", "unverified")]))
        self.assertEqual(nxt, "invalid")

    def test_pass_missing_criterion_is_invalid(self):
        self.assertEqual(cf.check_verdict(PACKET, self.verdict("PASS", [("AC1", "pass")]))[1], "invalid")

    def test_pass_with_regression_is_invalid(self):
        v = self.verdict("PASS", [("AC1", "pass"), ("AC2", "pass")], regressions=["old flag broke"])
        self.assertEqual(cf.check_verdict(PACKET, v)[1], "invalid")

    def test_fail_retries_then_escalates(self):
        fix = [{"criterion": "AC1", "fix": "use $", "location": "receipt.py:12"}]
        v = self.verdict("FAIL", [("AC1", "fail"), ("AC2", "pass")], corrections=fix)
        self.assertEqual(cf.check_verdict(PACKET, v), ([], "retry"))
        third = dict(PACKET, attempt=3)
        self.assertEqual(cf.check_verdict(third, dict(v, attempt=3)), ([], "escalate"))

    def test_fail_without_corrections_invalid(self):
        self.assertEqual(cf.check_verdict(PACKET, self.verdict("FAIL", [("AC1", "fail"), ("AC2", "pass")]))[1], "invalid")


class RouteAndMetricsTests(unittest.TestCase):
    def test_route_tiers_and_no_match(self):
        self.assertEqual(cf.route("small bug fix")["worker_floor"], {"model": "sonnet", "effort": "medium"})
        self.assertEqual(cf.route("security sensitive change")["verifier"], {"model": "opus", "effort": "high"})
        miss = cf.route("make tea for the team")
        self.assertEqual((miss["status"], miss["worker_floor"]), ("NO_MATCH", None))

    def test_router_only_emits_worker_tiers(self):
        cfg = json.loads((FLOW / "routes.json").read_text(encoding="utf-8"))
        for r in cfg["routes"]:
            m = r["metadata"]
            self.assertIn((m["worker_model"], m["worker_effort"]), cf.WORKER_TIERS)

    def test_metrics(self):
        events = [
            {"task_id": "A", "event": "dispatch", "role": "worker", "packet_chars": 1000, "tokens": 9000},
            {"task_id": "A", "event": "verdict", "verdict": "FAIL"},
            {"task_id": "A", "event": "dispatch", "role": "worker", "packet_chars": 1200, "tokens": 7000},
            {"task_id": "A", "event": "verdict", "verdict": "PASS"},
            {"task_id": "A", "event": "end", "outcome": "verified", "seconds": 300},
            {"task_id": "B", "event": "verdict", "verdict": "PASS"},
            {"task_id": "B", "event": "end", "outcome": "verified", "seconds": 100},
        ]
        with tempfile.TemporaryDirectory() as d:
            log = Path(d) / "runs.jsonl"
            for e in events:
                self.assertEqual(cf.main(["log", str(log), json.dumps(e)]), 0)
            m = cf.metrics(log)
        self.assertEqual((m["completion_rate"], m["first_pass_rate"], m["retries_per_task"]), (1.0, 0.5, 0.5))
        self.assertEqual((m["seconds_per_verified_result"], m["tokens_per_verified_result"]), (200.0, 8000.0))


class AgentFileTests(unittest.TestCase):
    def test_static_and_dynamic_models(self):
        self.assertEqual({k: frontmatter(FLOW / "SKILL.md")[k] for k in ("model", "effort")}, {"model": "sonnet", "effort": "medium"})
        self.assertEqual({k: frontmatter(AGENTS / "flow-planner.md")[k] for k in ("model", "effort")}, {"model": "sonnet", "effort": "high"})

    def test_role_tool_boundaries(self):
        tools = {r: {t.strip() for t in frontmatter(AGENTS / f"flow-{r}.md")["tools"].split(",")} for r in ("planner", "worker", "verifier")}
        for role, ts in tools.items():
            self.assertNotIn("Agent", ts)  # only the Lead dispatches
            self.assertEqual("Edit" in ts or "Write" in ts, role == "worker")  # Planner and Verifier never edit
        self.assertNotIn("Bash", tools["planner"])
        self.assertIn("Bash", tools["verifier"])  # it must rerun tests itself
        self.assertTrue(any("codebase-memory" in t for t in tools["planner"]))


if __name__ == "__main__":
    unittest.main()
