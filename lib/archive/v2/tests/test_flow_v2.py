"""CouncilFlow 2.0 helper and agent-file tests. Offline: these check the handoff rules, not live agents."""
import contextlib
import copy
import importlib.util
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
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
    "instructions": ["add flag", "thread it to format"], "files": ["receipt.py"], "writes": ["receipt.py"],
    "constraints": ["no new deps"],
    "criteria": [{"id": "AC1", "text": "--currency USD prints $", "check": "python receipt.py --currency USD"},
                 {"id": "AC2", "text": "default output unchanged", "check": "pytest"}],
    "expected_output": "report JSON", "tests": ["pytest -q"], "decisions": [],
    "worker": {"model": "sonnet", "effort": "medium", "reason": "two-function change"},
    "route": {"tags": ["small bug fix"]},
}

DRAFT = {
    "objective": "Add --currency flag", "context": "receipt.py prints totals.",
    "instructions": ["add flag", "thread it to format"], "files": ["receipt.py"], "writes": ["receipt.py"], "constraints": ["no new deps"],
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


def verdict(attempt, v, corrections=None, nonce=None, **extra):
    res = "pass" if v == "PASS" else "fail"
    return {"task_id": "T1", "attempt": attempt, "verdict": v, "corrections": corrections or [],
            "criteria": [{"id": c["id"], "result": res, "basis": "observed", "evidence": "pytest exit 0"} for c in PACKET["criteria"]],
            **({"nonce": nonce} if nonce else {}), **extra}


def report(attempt, **extra):
    return {"task_id": "T1", "attempt": attempt, "status": "done", "changed_files": ["receipt.py"], "commands": [], **extra}


def pin(d, criteria=None, task="T1"):
    """Pin the run's baseline exactly as `cf.py start --criteria` does (the directory must be named after the task)."""
    base, _ = cf.write_baseline(Path(d), task, PACKET["criteria"] if criteria is None else criteria)
    cf._append_event(Path(d).parent / "runs.jsonl", {"task_id": task, "event": "start", "criteria_sha256": base["criteria_sha256"]})
    return base


def dispatch(d):
    """Record the Verifier dispatch through the real code path and return its nonce."""
    rec, errors = cf.issue_dispatch(d)
    assert not errors, errors
    return rec["nonce"]


def frontmatter(path):
    return cf.cfcaps.parse_frontmatter(path.read_text(encoding="utf-8"))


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

    def test_risk_floor_has_no_override(self):  # R-03
        p = copy.deepcopy(PACKET)
        p["route"] = {"tags": ["security sensitive change"], "worker_floor": {"model": "sonnet", "effort": "medium"}}
        p["worker"]["override_reason"] = "change is mechanical despite tag"
        self.assertTrue(any("below the risk floor opus/medium" in e for e in cf.check_packet(p)))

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
                "criteria": [{"id": i, "result": r, "basis": "observed", "evidence": "pytest exit 0"} for i, r in results], **extra}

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
    def test_route_tiers_and_off_vocabulary(self):
        self.assertEqual(cf.route("small bug fix")["worker_floor"], {"model": "sonnet", "effort": "medium"})
        self.assertEqual(cf.route("security sensitive change")["worker_floor"], {"model": "opus", "effort": "medium"})
        with self.assertRaisesRegex(ValueError, "not in the vocabulary"):
            cf.route("make tea for the team")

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
                self.assertTrue(cf._append_event(log, dict(e)))
            m = cf.metrics(log)
        self.assertEqual((m["completion_rate"], m["first_pass_rate"], m["retries_per_task"]), (1.0, 0.5, 0.5))
        self.assertEqual((m["seconds_per_verified_result"], m["tokens_per_verified_result"]), (200.0, 8000.0))


class TmpDirCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.d = self.root


class RunDirCase(TmpDirCase):
    """self.d is a run directory named after its task, with the baseline pinned from PACKET's criteria. self.root is a
    clean git repository (the run directory ignored) and the cwd, with the start snapshot the write-scope gate needs."""
    def setUp(self):
        super().setUp()
        self.d = self.root / "T1"
        self.d.mkdir()
        pin(self.d)
        if not shutil.which("git"):
            self.skipTest("git not installed")
        (self.root / ".gitignore").write_text("T1/\nruns.jsonl\n", encoding="utf-8")
        (self.root / "receipt.py").write_text("TOTAL = 1\n", encoding="utf-8")
        for a in (("init", "-q"), ("add", "."), ("commit", "-q", "-m", "base")):
            subprocess.run(["git", "-C", str(self.root), "-c", "user.name=t", "-c", "user.email=t@example.invalid",
                            "-c", "commit.gpgsign=false", *a], check=True, capture_output=True)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.root)
        write(self.d / "start-snapshot.json", cf.start_snapshot(self.root))
        (self.root / "receipt.py").write_text("TOTAL = 2\n", encoding="utf-8")  # the Worker's change, inside `writes`

    def fail_attempt(self, n, packet=None):
        """Drive attempt n to a recorded FAIL through the real dispatch path (report, dispatch record, nonce)."""
        write(self.d / f"report-a{n}.json", report(n))
        nonce = dispatch(self.d)
        write(self.d / f"verdict-a{n}.json", verdict(n, "FAIL", FIX, nonce=nonce))


class PacketRetryTests(RunDirCase):
    def build(self, draft=DRAFT):
        return run("packet", write(self.root / "draft.json", draft), "--task-id", "T1", "--dir", self.d)

    def test_packet_builds_valid_a1(self):
        code, out, _ = self.build()
        info = json.loads(out)
        packet = json.loads((self.d / "packet-a1.json").read_text(encoding="utf-8"))
        self.assertEqual(code, 0)
        self.assertEqual((packet["task_id"], packet["attempt"], packet["route"]["route"]), ("T1", 1, "simple_change"))
        for dropped in ("risks", "route_tags", "questions"):
            self.assertNotIn(dropped, packet)
        self.assertEqual(json.loads((self.d / "risks.json").read_text(encoding="utf-8")), DRAFT["risks"])
        self.assertEqual(run("check-packet", self.d / "packet-a1.json")[0], 0)
        self.assertEqual((info["worker"], info["verifier"]), ({"model": "sonnet", "effort": "medium"}, {"model": "opus", "effort": "high"}))  # Verifier tier is fixed (2026-12-12)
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
        self.assertFalse((self.d / "packet-a1.json").exists())
        self.assertFalse((self.d / "risks.json").exists())

    def test_retry_writes_next_packet(self):
        pf = write(self.d / "packet-a1.json", PACKET)
        self.fail_attempt(1)
        code, out, _ = run("retry", pf, self.d / "verdict-a1.json")
        new = json.loads((self.d / "packet-a2.json").read_text(encoding="utf-8"))
        self.assertEqual((code, json.loads(out)["attempt"]), (0, 2))
        self.assertEqual((new["attempt"], new["prior_failure"], new["criteria"]), (2, FIX, PACKET["criteria"]))
        self.assertEqual(cf.check_packet(new, PACKET), [])

    def test_retry_refuses_pass_and_escalates_at_max(self):
        pf = write(self.d / "packet-a1.json", PACKET)
        write(self.d / "report-a1.json", report(1))
        write(self.d / "verdict-a1.json", verdict(1, "PASS", nonce=dispatch(self.d)))
        self.assertEqual(run("retry", pf, self.d / "verdict-a1.json")[0], 2)
        (self.d / "verdict-a1.json").unlink()
        write(self.d / "verdict-a1.json", verdict(1, "FAIL", FIX, nonce=json.loads((self.d / "dispatch-a1.json").read_text())["nonce"]))
        self.assertEqual(run("retry", pf, self.d / "verdict-a1.json")[0], 0)
        self.fail_attempt(2)
        self.assertEqual(run("retry", self.d / "packet-a2.json", self.d / "verdict-a2.json")[0], 0)
        self.fail_attempt(3)
        code, out, _ = run("retry", self.d / "packet-a3.json", self.d / "verdict-a3.json")
        self.assertEqual((code, json.loads(out)["next"]), (2, "escalate"))
        self.assertFalse((self.d / "packet-a4.json").exists())

    def test_retry_from_blocked_report(self):
        pf = write(self.d / "packet-a1.json", PACKET)
        rp = write(self.d / "report-a1.json", report(1, status="blocked", blocker="symbol table missing"))
        self.assertEqual(run("retry", pf, rp, "--note", "use ISO symbols")[0], 2)  # no cause: ask the owner, never guess
        self.assertEqual(run("retry", pf, rp, "--cause", "environment", "--note", "use ISO symbols")[0], 0)
        new = json.loads((self.d / "packet-a2.json").read_text(encoding="utf-8"))
        self.assertEqual((new["prior_failure"], new["decisions"], new["retry"]["note"]),
                         ([{"blocker": "symbol table missing", "blocker_kind": None}], PACKET["decisions"], "use ISO symbols"))
        write(self.d / "report-a1.json", report(1))
        self.assertEqual(run("retry", pf, rp)[0], 2)  # a done report is not a retry reason


class NextTests(RunDirCase):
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
        self.assertIn("cf.py dispatch", a["prepare"])
        nonce = dispatch(self.d)
        write(self.d / "verdict-a1.json", dict(verdict(1, "PASS", nonce=nonce), verdict="MAYBE"))
        self.assertEqual(self.nxt()["action"], "fix_invalid")
        write(self.d / "verdict-a1.json", verdict(1, "PASS", nonce=nonce))
        self.assertEqual(self.nxt(), {"action": "done", "attempt": 1})
        write(self.d / "verdict-a1.json", verdict(1, "FAIL", FIX, nonce=nonce))
        a = self.nxt()
        self.assertEqual((a["action"], a["verdict"]), ("retry", str(self.d / "verdict-a1.json")))
        write(self.d / "packet-a2.json", dict(PACKET, attempt=2, prior_failure=FIX))
        a = self.nxt()
        self.assertEqual((a["action"], a["attempt"]), ("dispatch_worker", 2))
        self.fail_attempt(2)
        write(self.d / "packet-a3.json", dict(PACKET, attempt=3, prior_failure=FIX))
        self.fail_attempt(3)
        self.assertEqual(self.nxt()["action"], "escalate")

    def test_verifier_tier_is_fixed_and_missing_risks_is_null(self):
        write(self.d / "packet-a1.json", dict(PACKET))
        write(self.d / "report-a1.json", report(1))
        a = self.nxt()
        self.assertEqual((a["model"], a["effort"], a["risks"]), ("opus", "high", None))

    def test_unreadable_packet_and_missing_dir(self):
        (self.d / "packet-a1.json").write_text("{not json", encoding="utf-8")
        a = self.nxt()
        self.assertEqual((a["action"], a["file"]), ("fix_invalid", str(self.d / "packet-a1.json")))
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
        self.assertEqual(run("log", self.log, '{"task_id":"A","event":"usage","role":"worker","attempt":1,"tokens":5}')[0], 0)
        code, out, _ = run("log", self.log, '{"task_id":"A","event":"usage","role":"worker","attempt":1,"tokens":5,"ts":5}')
        self.assertEqual((code, len(self.lines()), "duplicate" in out), (0, 1, True))
        run("log", self.log, '{"task_id":"A","event":"usage","role":"worker","attempt":2,"tokens":5}')
        self.assertEqual(len(self.lines()), 2)

    def test_start_and_end_compute_seconds(self):
        crit = write(self.d / "criteria.json", PACKET["criteria"])
        code, out, _ = run("start", "A", "--runs", self.log, "--criteria", crit)
        self.assertEqual(code, 0)
        self.assertTrue(Path(json.loads(out)["dir"]).is_dir())
        run("start", "A", "--runs", self.log, "--criteria", crit)
        self.assertEqual(len(self.lines()), 1)
        start = json.loads(self.lines()[0])
        start["ts"] = round(time.time() - 100, 3)
        self.log.write_text(json.dumps(start) + "\n", encoding="utf-8")
        self.assertEqual(run("end", "A", "bogus", "--runs", self.log)[0], 2)
        self.assertEqual(run("end", "A", "abandoned", "--runs", self.log)[0], 0)
        end = json.loads(self.lines()[-1])
        self.assertEqual((end["event"], end["outcome"], end["regressions"]), ("end", "abandoned", []))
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


class CheckTests(RunDirCase):
    """`check` is Result A, a command check. It is never a verdict and never completes a task by itself."""
    OK = f'"{sys.executable}" -c "import sys; sys.exit(0)"'
    BAD = f'"{sys.executable}" -c "import sys; sys.exit(3)"'

    def repin(self, crit):
        (self.d / "baseline.json").unlink()
        (self.root / "runs.jsonl").unlink()
        pin(self.d, crit)

    def setup_run(self, cmds, attempt=1, rep=None, base=True):
        crit = [{"id": f"C{i}", "text": "t", **({"command": c} if c else {})} for i, c in enumerate(cmds, 1)]
        if base:
            self.repin(crit)
        packet = dict(PACKET, attempt=attempt, criteria=crit, **({"prior_failure": FIX} if attempt > 1 else {}))
        write(self.d / f"packet-a{attempt}.json", packet)
        write(self.d / f"report-a{attempt}.json", rep or report(attempt))
        return packet

    def check_file(self, n=1):
        return json.loads((self.d / f"check-a{n}.json").read_text(encoding="utf-8"))

    def mutate(self):
        """The mutation check runs before the Verifier (here on the fixture repo's receipt.py change)."""
        self.assertEqual(cf.next_action(self.d)["action"], "run_mutation")
        self.assertEqual(run("mutate", self.d, "--repo", self.root)[0], 0)

    def test_check_all_pass_writes_a_check_result_not_a_verdict(self):
        packet = self.setup_run([self.OK, self.OK])
        code, out, _ = run("check", self.d)
        c = self.check_file()
        self.assertEqual((code, c["result"], c["verified_by"], c["independent"]), (0, "PASS", "cf.py check", False))
        self.assertFalse(json.loads(out)["independent"])
        self.assertFalse((self.d / "verdict-a1.json").exists())
        self.assertIn("not a Verifier verdict", " ".join(cf.check_verdict(packet, c)[0]))
        self.mutate()
        self.assertEqual(cf.next_action(self.d)["action"], "dispatch_verifier")

    def fail_verdict(self, n, ids):
        nonce = dispatch(self.d)
        write(self.d / f"verdict-a{n}.json", {"task_id": "T1", "attempt": n, "verdict": "FAIL", "nonce": nonce, "corrections": FIX,
                                             "criteria": [{"id": i, "result": "fail", "basis": "observed", "evidence": "check exit 3, confirmed"} for i in ids]})

    def test_check_failure_still_goes_to_the_verifier_then_retries(self):
        self.setup_run([self.OK, self.BAD])
        self.assertEqual(run("check", self.d)[0], 0)
        c = self.check_file()
        self.assertEqual(c["result"], "FAIL")
        self.assertEqual([(x["criterion"], x["command"]) for x in c["corrections"]], [("C2", self.BAD)])
        self.assertTrue(c["criteria"][1]["evidence"].startswith("exit 3"))
        self.mutate()
        self.assertEqual(cf.next_action(self.d)["action"], "dispatch_verifier")  # was a direct retry before
        nonce = dispatch(self.d)
        crit = [{"id": i, "result": "pass", "basis": "observed", "evidence": "x"} for i in ("C1", "C2")]
        write(self.d / "verdict-a1.json", {"task_id": "T1", "attempt": 1, "verdict": "PASS", "nonce": nonce, "criteria": crit,
                                           "command_assessments": [{"id": i, "meaningful": True, "reason": "r"} for i in ("C1", "C2")]})
        a = cf.next_action(self.d)
        self.assertEqual(a["action"], "fix_invalid")
        self.assertIn("cannot stand against a failing command check", " ".join(a["errors"]))
        self.assertEqual(run("dispatch", self.d)[0], 0)  # the contradicting verdict is set aside and the Verifier re-dispatched
        self.fail_verdict_with_current_nonce(["C1", "C2"])
        a = cf.next_action(self.d)
        self.assertEqual((a["action"], a["verdict"]), ("retry", str(self.d / "verdict-a1.json")))
        self.assertEqual(run("retry", self.d / "packet-a1.json", self.d / "verdict-a1.json")[0], 0)

    def fail_verdict_with_current_nonce(self, ids, n=1):
        nonce = json.loads((self.d / f"dispatch-a{n}.json").read_text(encoding="utf-8"))["nonce"]
        write(self.d / f"verdict-a{n}.json", {"task_id": "T1", "attempt": n, "verdict": "FAIL", "nonce": nonce, "corrections": FIX,
                                             "criteria": [{"id": i, "result": "fail", "basis": "observed", "evidence": "check exit 3, confirmed"} for i in ids]})

    def test_check_is_not_rerunnable_so_a_failure_cannot_be_laundered(self):
        self.setup_run([self.BAD])
        self.assertEqual(run("check", self.d)[0], 0)
        before = (self.d / "check-a1.json").read_bytes()
        self.assertEqual(run("check", self.d)[0], 2)
        self.assertEqual((self.d / "check-a1.json").read_bytes(), before)

    def test_check_invalid_report_exits_2(self):
        self.repin([{"id": "C1", "text": "t", "command": self.OK}])
        write(self.d / "packet-a1.json", dict(PACKET, criteria=[{"id": "C1", "text": "t", "command": self.OK}]))
        self.assertEqual(run("check", self.d)[0], 2)
        write(self.d / "report-a1.json", report(1, status="blocked", blocker="stuck"))
        self.assertEqual(run("check", self.d)[0], 2)
        self.assertFalse((self.d / "check-a1.json").exists())

    def test_check_uses_latest_attempt(self):
        marker = self.d / "marker"  # ignored run dir: an undeclared repo file would be a scope violation
        cmd = f'"{sys.executable}" -c "import sys, pathlib; sys.exit(0 if pathlib.Path(r\'{marker}\').exists() else 3)"'
        self.setup_run([cmd])
        self.assertEqual(run("check", self.d)[0], 0)
        self.assertEqual(self.check_file()["result"], "FAIL")
        self.mutate()
        self.fail_verdict(1, ["C1"])
        self.assertEqual(run("retry", self.d / "packet-a1.json", self.d / "verdict-a1.json")[0], 0)
        marker.write_text("fixed", encoding="utf-8")
        write(self.d / "report-a2.json", report(2))
        self.assertEqual(run("check", self.d)[0], 0)
        self.assertEqual(self.check_file(2)["result"], "PASS")
        self.assertEqual(self.check_file(1)["result"], "FAIL")

    def test_check_runs_only_the_command_criteria_of_a_mixed_packet(self):
        self.setup_run([self.OK, None])
        code, out, _ = run("check", self.d)
        self.assertEqual(code, 0)
        self.assertEqual([r["id"] for r in json.loads(out)["criteria"]], ["C1"])
        self.assertEqual([r["id"] for r in json.loads((self.d / "check-a1.json").read_text())["criteria"]], ["C1"])
        self.assertEqual(cf.next_action(self.d)["action"], "run_mutation")

    def test_prose_packet_goes_straight_to_the_verifier(self):
        write(self.d / "packet-a1.json", PACKET)
        write(self.d / "report-a1.json", report(1))
        self.assertEqual(cf.next_action(self.d)["action"], "dispatch_verifier")

    def test_all_command_packet_runs_check_then_still_needs_the_verifier(self):
        self.setup_run([self.OK])
        snap = lambda: {p.name: p.read_bytes() for p in self.d.iterdir()}
        before = snap()
        a = cf.next_action(self.d)
        self.assertEqual((a["action"], before), ("run_check", snap()))
        self.assertIn("cf.py check", a["command"])
        run("check", self.d)
        self.mutate()
        a = cf.next_action(self.d)
        self.assertEqual(a["action"], "dispatch_verifier")  # was `done` before 2.x verification integrity
        self.assertEqual(a["check"], str(self.d / "check-a1.json"))

    def test_check_packet_rejects_non_string_command(self):
        for bad in (5, "", "  "):
            crit = [{"id": "C1", "text": "t", "command": bad}]
            self.assertIn("criterion C1 command must be a non-empty string", cf.check_packet(dict(PACKET, criteria=crit)))


class CostTests(TmpDirCase):
    def setUp(self):
        super().setUp()
        self.log = self.d / "runs.jsonl"

    def end(self, events):
        # the recorded run already ended; a task ends once, so the fixture's own end event is left out here
        self.log.write_text("".join(json.dumps(e) + "\n" for e in events if e.get("event") != "end"), encoding="utf-8")
        code, out, _ = run("end", "cfdash-tui", "abandoned", "--runs", self.log)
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
        for f in AGENTS.glob("flow-*.md"):
            (self.agents / f.name).write_text(f.read_text(encoding="utf-8"), encoding="utf-8")

    def doctor(self, config=FLOW / "routes.json"):  # the plugin files only; this machine is test_flow_install's
        return run("doctor", "--static", "--agents", self.agents, "--config", config)[0]

    def inject(self, role, new):
        f = self.agents / f"flow-{role}.md"
        f.write_text(re.sub(r"^tools: ", new, f.read_text(encoding="utf-8"), count=1, flags=re.M), encoding="utf-8")

    def test_real_repo_passes(self):
        self.assertTrue(all(r["ok"] for r in cf.doctor(machine=False)))
        self.assertEqual(run("doctor", "--static")[0], 0)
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

    def test_every_category_agent_keeps_the_role_boundaries(self):
        for f in sorted(AGENTS.glob("flow-*.md")):
            ts = {t.strip() for t in frontmatter(f)["tools"].split(",")}
            role = f.stem.split("-")[1]
            self.assertEqual("Edit" in ts or "Write" in ts, role == "worker", f.name)
            self.assertEqual("Agent" in ts, f.stem == "flow-planner-adhd", f.name)  # only ADHD's Planner spawns branches


if __name__ == "__main__":
    unittest.main()
