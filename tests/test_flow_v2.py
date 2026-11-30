"""CouncilFlow 2.0 helper and agent-file tests. Offline: these check the handoff rules, not live agents."""
import contextlib
import copy
import importlib.util
import io
import json
from pathlib import Path
import re
import sys
import tempfile
import time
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

DRAFT = {
    "objective": "Add --currency flag", "context": "receipt.py prints totals.",
    "instructions": ["add flag", "thread it to format"], "files": ["receipt.py"], "constraints": ["no new deps"],
    "criteria": copy.deepcopy(PACKET["criteria"]), "expected_output": "report JSON", "tests": ["pytest -q"],
    "decisions": [], "risks": ["symbol table may be incomplete"], "route_tags": "small bug fix",
    "worker": {"model": "sonnet", "effort": "medium", "reason": "two-function change"},
    "questions": ["Which currencies?"],
}
LOG_EVENTS = [json.loads(line) for line in """\
{"event":"start","task_id":"cfdash-tui","ts":1796035203.718}
{"effort":"high","event":"dispatch","model":"sonnet","repo_scans":0,"role":"planner","seconds":130,"task_id":"cfdash-tui","tokens":60147,"ts":1796035372.689}
{"effort":"high","event":"dispatch","model":"sonnet","repo_scans":0,"role":"planner","seconds":130,"task_id":"cfdash-tui","tokens":60147,"ts":1796035439.175}
{"effort":"high","event":"dispatch","model":"sonnet","packet_chars":19109,"repo_scans":0,"role":"worker","seconds":468,"task_id":"cfdash-tui","tokens":102812,"ts":1796035920.212}
{"effort":"high","event":"dispatch","model":"sonnet","packet_chars":19109,"repo_scans":0,"role":"verifier","seconds":181,"task_id":"cfdash-tui","tokens":64957,"ts":1796036126.956}
{"attempt":1,"event":"verdict","task_id":"cfdash-tui","ts":1796036127.05,"verdict":"FAIL"}
{"effort":"high","event":"dispatch","model":"sonnet","packet_chars":20367,"repo_scans":0,"role":"worker","seconds":159,"task_id":"cfdash-tui","tokens":54250,"ts":1796036321.566}
{"effort":"high","event":"dispatch","model":"sonnet","packet_chars":20367,"repo_scans":0,"role":"verifier","seconds":134,"task_id":"cfdash-tui","tokens":43814,"ts":1796036469.715}
{"attempt":2,"event":"verdict","task_id":"cfdash-tui","ts":1796036469.805,"verdict":"PASS"}
{"event":"end","outcome":"verified","regressions":[],"seconds":1266,"task_id":"cfdash-tui","ts":1796036474.566}
""".splitlines()]
FIX = [{"criterion": "AC1", "fix": "use $", "location": "receipt.py:12"}]


def run(*args):
    """Call cf.main and return (exit, stdout, stderr)."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = cf.main([str(a) for a in args])
    return code, out.getvalue(), err.getvalue()


def write(path, data):
    Path(path).write_text(json.dumps(data), encoding="utf-8")
    return str(path)


def verdict(attempt, v, corrections=None, **extra):
    res = "pass" if v == "PASS" else "fail"
    return {"task_id": "T1", "attempt": attempt, "verdict": v, "corrections": corrections or [],
            "criteria": [{"id": c["id"], "result": res, "evidence": "pytest exit 0"} for c in PACKET["criteria"]], **extra}


def report(attempt, **extra):
    return {"task_id": "T1", "attempt": attempt, "status": "done", "changed_files": ["receipt.py"], "commands": [], **extra}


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


class TmpDirCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)


class PacketRetryTests(TmpDirCase):
    def build(self, draft=DRAFT):
        return run("packet", write(self.d / "draft.json", draft), "--task-id", "T1", "--dir", self.d / "run")

    def test_packet_builds_valid_a1(self):
        code, out, _ = self.build()
        info = json.loads(out)
        packet = json.loads((self.d / "run/packet-a1.json").read_text(encoding="utf-8"))
        self.assertEqual(code, 0)
        self.assertEqual((packet["task_id"], packet["attempt"], packet["route"]["route"]), ("T1", 1, "simple_change"))
        for dropped in ("risks", "route_tags", "questions"):
            self.assertNotIn(dropped, packet)
        self.assertEqual(json.loads((self.d / "run/risks.json").read_text(encoding="utf-8")), DRAFT["risks"])
        self.assertEqual(run("check-packet", self.d / "run/packet-a1.json")[0], 0)
        self.assertEqual((info["worker"], info["verifier"]), ({"model": "sonnet", "effort": "medium"}, {"model": "sonnet", "effort": "medium"}))
        self.assertEqual((info["questions"], info["criteria_ids"], info["raised_to_floor"]), (DRAFT["questions"], ["AC1", "AC2"], False))

    def test_below_floor_worker_is_raised(self):
        code, out, _ = self.build(dict(DRAFT, route_tags="security sensitive change"))
        info = json.loads(out)
        self.assertEqual(code, 0)
        self.assertEqual((info["worker"], info["verifier"], info["raised_to_floor"]),
                         ({"model": "opus", "effort": "medium"}, {"model": "opus", "effort": "high"}, True))

    def test_invalid_draft_writes_nothing(self):
        code, _, err = self.build({k: v for k, v in DRAFT.items() if k != "criteria"})
        self.assertEqual(code, 2)
        self.assertIn("missing field: criteria", err)
        self.assertFalse((self.d / "run").exists())

    def test_retry_writes_next_packet(self):
        pf = write(self.d / "packet-a1.json", PACKET)
        code, out, _ = run("retry", pf, write(self.d / "verdict-a1.json", verdict(1, "FAIL", FIX)))
        new = json.loads((self.d / "packet-a2.json").read_text(encoding="utf-8"))
        self.assertEqual((code, json.loads(out)["attempt"]), (0, 2))
        self.assertEqual((new["attempt"], new["prior_failure"], new["criteria"]), (2, FIX, PACKET["criteria"]))
        self.assertEqual(cf.check_packet(new, PACKET), [])

    def test_retry_refuses_pass_and_escalates_at_max(self):
        pf = write(self.d / "packet-a1.json", PACKET)
        self.assertEqual(run("retry", pf, write(self.d / "v.json", verdict(1, "PASS")))[0], 2)
        p3 = write(self.d / "packet-a3.json", dict(PACKET, attempt=3, prior_failure=FIX))
        code, out, _ = run("retry", p3, write(self.d / "v3.json", verdict(3, "FAIL", FIX)))
        self.assertEqual((code, json.loads(out)), (2, {"next": "escalate"}))
        self.assertFalse((self.d / "packet-a4.json").exists())
        self.assertFalse((self.d / "packet-a2.json").exists())

    def test_retry_from_blocked_report(self):
        pf = write(self.d / "packet-a1.json", PACKET)
        rp = write(self.d / "report-a1.json", report(1, status="blocked", blocker="symbol table missing"))
        self.assertEqual(run("retry", pf, rp, "--note", "use ISO symbols")[0], 0)
        new = json.loads((self.d / "packet-a2.json").read_text(encoding="utf-8"))
        self.assertEqual((new["prior_failure"], new["decisions"]), ([{"blocker": "symbol table missing"}], ["use ISO symbols"]))
        self.assertEqual(run("retry", pf, write(self.d / "r.json", report(1)))[0], 2)  # a done report is not a retry reason


class NextTests(TmpDirCase):
    def nxt(self):
        code, out, _ = run("next", self.d)
        self.assertEqual(code, 0)
        return json.loads(out)

    def test_states(self):
        self.assertEqual(self.nxt(), {"action": "plan"})
        write(self.d / "packet-a1.json", PACKET)
        a = self.nxt()
        self.assertEqual((a["action"], a["attempt"], a["model"], a["effort"]), ("dispatch_worker", 1, "sonnet", "medium"))
        write(self.d / "report-a1.json", report(1, verdict="PASS"))
        self.assertEqual(self.nxt()["action"], "fix_invalid")
        write(self.d / "report-a1.json", report(1, status="blocked", blocker="no table"))
        a = self.nxt()
        self.assertEqual((a["action"], a["blocker"]), ("blocked", "no table"))
        self.assertIn("cf.py retry", a["command"])
        write(self.d / "report-a1.json", report(1))
        write(self.d / "risks.json", ["r"])
        a = self.nxt()
        self.assertEqual((a["action"], a["risks"], a["report"]), ("dispatch_verifier", str(self.d / "risks.json"), str(self.d / "report-a1.json")))
        write(self.d / "verdict-a1.json", dict(verdict(1, "PASS"), verdict="MAYBE"))
        self.assertEqual(self.nxt()["action"], "fix_invalid")
        write(self.d / "verdict-a1.json", verdict(1, "PASS"))
        self.assertEqual(self.nxt(), {"action": "done", "attempt": 1})
        write(self.d / "verdict-a1.json", verdict(1, "FAIL", FIX))
        a = self.nxt()
        self.assertEqual((a["action"], a["verdict"]), ("retry", str(self.d / "verdict-a1.json")))
        write(self.d / "packet-a2.json", dict(PACKET, attempt=2, prior_failure=FIX))
        a = self.nxt()
        self.assertEqual((a["action"], a["attempt"]), ("dispatch_worker", 2))
        write(self.d / "packet-a3.json", dict(PACKET, attempt=3, prior_failure=FIX))
        write(self.d / "report-a3.json", report(3))
        write(self.d / "verdict-a3.json", verdict(3, "FAIL", FIX))
        self.assertEqual(self.nxt()["action"], "escalate")

    def test_verifier_tier_comes_from_route_and_missing_risks_is_null(self):
        write(self.d / "packet-a1.json", dict(PACKET, route={"verifier": {"model": "opus", "effort": "high"}}))
        write(self.d / "report-a1.json", report(1))
        a = self.nxt()
        self.assertEqual((a["model"], a["effort"], a["risks"]), ("opus", "high", None))

    def test_unreadable_packet_and_missing_dir(self):
        (self.d / "packet-a1.json").write_text("{not json", encoding="utf-8")
        self.assertEqual(self.nxt()["action"], "fix_invalid")
        self.assertEqual(run("next", self.d / "nope")[0], 2)

    def test_read_only(self):
        write(self.d / "packet-a1.json", PACKET)
        write(self.d / "report-a1.json", report(1))
        snap = lambda: {p.name: (p.read_bytes(), p.stat().st_mtime_ns) for p in self.d.iterdir()}
        before = snap()
        self.nxt()
        self.assertEqual(before, snap())


class RunLogTests(TmpDirCase):
    def setUp(self):
        super().setUp()
        self.log = self.d / "runs.jsonl"

    def lines(self):
        return self.log.read_text(encoding="utf-8").splitlines()

    def test_log_skips_exact_duplicate_ignoring_ts(self):
        self.assertEqual(run("log", self.log, '{"task_id":"A","event":"verdict","attempt":1,"verdict":"FAIL"}')[0], 0)
        code, out, _ = run("log", self.log, '{"task_id":"A","event":"verdict","attempt":1,"verdict":"FAIL","ts":5}')
        self.assertEqual((code, len(self.lines()), "duplicate" in out), (0, 1, True))
        run("log", self.log, '{"task_id":"A","event":"verdict","attempt":2,"verdict":"FAIL"}')
        self.assertEqual(len(self.lines()), 2)

    def test_start_and_end_compute_seconds(self):
        code, out, _ = run("start", "A", "--runs", self.log)
        self.assertEqual(code, 0)
        self.assertTrue(Path(json.loads(out)["dir"]).is_dir())
        run("start", "A", "--runs", self.log)
        self.assertEqual(len(self.lines()), 1)
        start = json.loads(self.lines()[0])
        start["ts"] = round(time.time() - 100, 3)
        self.log.write_text(json.dumps(start) + "\n", encoding="utf-8")
        self.assertEqual(run("end", "A", "bogus", "--runs", self.log)[0], 2)
        self.assertEqual(run("end", "A", "verified", "--runs", self.log)[0], 0)
        end = json.loads(self.lines()[-1])
        self.assertEqual((end["event"], end["outcome"], end["regressions"]), ("end", "verified", []))
        self.assertTrue(100 <= end["seconds"] < 110)

    def test_end_without_start_warns(self):
        code, out, _ = run("end", "B", "abandoned", "--runs", self.log)
        self.assertEqual(code, 0)
        self.assertTrue(json.loads(out)["warnings"])
        self.assertNotIn("seconds", json.loads(self.lines()[0]))

    def test_metrics_dedupes_real_log(self):
        self.log.write_text("".join(json.dumps(e) + "\n" for e in LOG_EVENTS), encoding="utf-8")
        m = cf.metrics(self.log)
        self.assertEqual(m["tokens_per_verified_result"], 325980.0)
        self.assertNotIn("planner", m["avg_packet_chars_by_role"])
        self.assertEqual(m["avg_packet_chars_by_role"]["worker"], round((19109 + 20367) / 2))


class CheckTests(TmpDirCase):
    OK = f'"{sys.executable}" -c "import sys; sys.exit(0)"'
    BAD = f'"{sys.executable}" -c "import sys; sys.exit(3)"'

    def setup_run(self, cmds, attempt=1, rep=None):
        crit = [{"id": f"C{i}", "text": "t", **({"command": c} if c else {})} for i, c in enumerate(cmds, 1)]
        packet = dict(PACKET, attempt=attempt, criteria=crit)
        write(self.d / f"packet-a{attempt}.json", packet)
        write(self.d / f"report-a{attempt}.json", rep or report(attempt))
        return packet

    def verdict_file(self, n=1):
        return json.loads((self.d / f"verdict-a{n}.json").read_text(encoding="utf-8"))

    def test_check_command_all_pass_writes_pass_verdict(self):
        packet = self.setup_run([self.OK, self.OK])
        code, _, _ = run("check", self.d)
        v = self.verdict_file()
        self.assertEqual((code, v["verdict"], v["verified_by"]), (0, "PASS", "cf.py check"))
        self.assertEqual(cf.check_verdict(packet, v)[0], [])

    def test_check_command_failure_writes_fail_with_corrections(self):
        packet = self.setup_run([self.OK, self.BAD])
        self.assertEqual(run("check", self.d)[0], 0)
        v = self.verdict_file()
        self.assertEqual(v["verdict"], "FAIL")
        self.assertEqual([(c["criterion"], c["command"]) for c in v["corrections"]], [("C2", self.BAD)])
        self.assertTrue(v["criteria"][1]["evidence"].startswith("exit 3"))
        self.assertEqual(cf.check_verdict(packet, v)[0], [])
        self.assertEqual(cf.next_action(self.d)["action"], "retry")

    def test_check_command_invalid_report_exits_2(self):
        write(self.d / "packet-a1.json", dict(PACKET, criteria=[{"id": "C1", "text": "t", "command": self.OK}]))
        self.assertEqual(run("check", self.d)[0], 2)
        write(self.d / "report-a1.json", report(1, status="blocked", blocker="stuck"))
        self.assertEqual(run("check", self.d)[0], 2)
        self.assertFalse((self.d / "verdict-a1.json").exists())

    def test_check_command_uses_latest_attempt(self):
        self.setup_run([self.OK])
        self.setup_run([self.OK], attempt=2)
        self.assertEqual(run("check", self.d)[0], 0)
        self.assertTrue((self.d / "verdict-a2.json").exists())
        self.assertFalse((self.d / "verdict-a1.json").exists())

    def test_check_needs_verifier_when_a_criterion_lacks_command(self):
        self.setup_run([self.OK, None])
        code, out, _ = run("check", self.d)
        self.assertEqual((code, json.loads(out)), (0, {"needs_verifier": True, "criteria": ["C2"]}))
        self.assertFalse((self.d / "verdict-a1.json").exists())

    def test_next_action_run_check_only_for_all_command_packets(self):
        write(self.d / "packet-a1.json", PACKET)
        write(self.d / "report-a1.json", report(1))
        self.assertEqual(cf.next_action(self.d)["action"], "dispatch_verifier")
        self.setup_run([self.OK])
        snap = lambda: {p.name: p.read_bytes() for p in self.d.iterdir()}
        before = snap()
        a = cf.next_action(self.d)
        self.assertEqual((a["action"], before), ("run_check", snap()))
        self.assertIn("cf.py check", a["command"])
        run("check", self.d)
        self.assertEqual(cf.next_action(self.d)["action"], "done")

    def test_check_packet_rejects_non_string_command(self):
        for bad in (5, "", "  "):
            crit = [{"id": "C1", "text": "t", "command": bad}]
            self.assertIn("criterion C1 command must be a non-empty string", cf.check_packet(dict(PACKET, criteria=crit)))


class CostTests(TmpDirCase):
    def setUp(self):
        super().setUp()
        self.log = self.d / "runs.jsonl"

    def end(self, events):
        self.log.write_text("".join(json.dumps(e) + "\n" for e in events), encoding="utf-8")
        code, out, _ = run("end", "cfdash-tui", "verified", "--runs", self.log)
        self.assertEqual(code, 0)
        return json.loads(out)

    def test_end_prints_cost_per_role(self):
        c = self.end(LOG_EVENTS)["cost"]
        self.assertEqual((c["by_role"]["planner"], c["by_role"]["worker"], c["by_role"]["verifier"]),
                         ({"tokens": 60147, "seconds": 130}, {"tokens": 102812 + 54250, "seconds": 468 + 159},
                          {"tokens": 64957 + 43814, "seconds": 181 + 134}))
        self.assertEqual(c["total_tokens"], 60147 + 102812 + 54250 + 64957 + 43814)
        self.assertEqual(c["warnings"], [])

    def test_end_cost_warns_on_missing_or_zero_tokens(self):
        evs = [{"task_id": "cfdash-tui", "event": "dispatch", "role": "worker", "attempt": 1, "seconds": 5},
               {"task_id": "cfdash-tui", "event": "dispatch", "role": "verifier", "attempt": 1, "tokens": 0, "seconds": 7},
               {"task_id": "cfdash-tui", "event": "dispatch", "role": "planner", "tokens": 10, "seconds": 1}]
        out = self.end(evs)
        self.assertEqual(len(out["cost"]["warnings"]), 2)
        self.assertEqual(out["warnings"][-2:], out["cost"]["warnings"])
        self.assertEqual(out["cost"]["total_tokens"], 10)


class WarningTests(TmpDirCase):
    def check_report(self, files, listed):
        pf = write(self.d / "p.json", dict(PACKET, files=listed))
        code, out, _ = run("check-report", pf, write(self.d / "r.json", report(1, changed_files=files)))
        self.assertEqual(code, 0)
        return json.loads(out)["warnings"]

    def test_report_warnings(self):
        w = self.check_report(["other.py"], ["receipt.py"])
        self.assertEqual(len(w), 1)
        self.assertIn("other.py", w[0])
        self.assertEqual(self.check_report(["src/a/b.py", "./receipt.py"], ["src/", "receipt.py"]), [])
        self.assertEqual(self.check_report(["src\\a\\b.py"], ["src"]), [])
        self.assertEqual(len(self.check_report(["srcx\\b.py"], ["src"])), 1)

    def test_big_packet_warns_naming_three_largest_fields(self):
        big = dict(PACKET, context="c" * 9000, instructions=["i" * 3000], constraints=["k" * 2000])
        code, out, _ = run("check-packet", write(self.d / "p.json", big))
        info = json.loads(out)
        self.assertEqual(code, 0)
        self.assertTrue(info["valid"] and len(info["warnings"]) == 1)
        w = info["warnings"][0]
        self.assertTrue(w.index("context") < w.index("instructions") < w.index("constraints"))
        self.assertEqual(json.loads(run("check-packet", write(self.d / "s.json", PACKET))[1])["warnings"], [])


class DoctorTests(TmpDirCase):
    def setUp(self):
        super().setUp()
        self.agents = self.d / "agents"
        self.agents.mkdir()
        for role in ("planner", "worker", "verifier"):
            (self.agents / f"flow-{role}.md").write_text((AGENTS / f"flow-{role}.md").read_text(encoding="utf-8"), encoding="utf-8")

    def doctor(self, config=FLOW / "routes.json"):
        return run("doctor", "--agents", self.agents, "--config", config)[0]

    def inject(self, role, new):
        f = self.agents / f"flow-{role}.md"
        f.write_text(re.sub(r"^tools: ", new, f.read_text(encoding="utf-8"), count=1, flags=re.M), encoding="utf-8")

    def test_real_repo_passes(self):
        self.assertTrue(all(r["ok"] for r in cf.doctor()))
        self.assertEqual(run("doctor")[0], 0)
        self.assertEqual(self.doctor(), 0)

    def test_write_on_verifier_fails(self):
        self.inject("verifier", "tools: Write, ")
        self.assertEqual(self.doctor(), 2)

    def test_agent_on_planner_fails(self):
        self.inject("planner", "tools: Agent, ")
        self.assertEqual(self.doctor(), 2)

    def test_missing_agent_fails(self):
        (self.agents / "flow-planner.md").unlink()
        self.assertEqual(self.doctor(), 2)

    def test_invalid_routes_fails(self):
        bad = self.d / "routes.json"
        bad.write_text("{}", encoding="utf-8")
        self.assertEqual(self.doctor(bad), 2)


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
