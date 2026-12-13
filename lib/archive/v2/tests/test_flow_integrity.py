"""CouncilFlow 2.x verification-integrity regression tests (offline, adversarial).

Set CF_UNDER_TEST=<path to cf.py> to run the same tests against another implementation, e.g. the
pre-fix cf.py, to show that each regression test fails against the vulnerable code.
"""
import contextlib
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import shutil
import sys
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
# the tests never read this machine's skill pins (task 3.1: they live in the Claude config directory)
os.environ["CF_CAPABILITIES_LOCK"] = str(Path(tempfile.gettempdir()) / "cf-tests-no-capabilities-lock.json")
CF_PATH = os.environ.get("CF_UNDER_TEST") or str(ROOT / "plugins/councilflow/skills/flow/scripts/cf.py")
spec = importlib.util.spec_from_file_location("cf_under_test", CF_PATH)
cf = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cf)

# The running interpreter by bare name, its folder first on PATH: bare `python` is not on PATH everywhere (Linux with
# only python3), and a full path would leak words like `Library` (macOS) into 2.x keyword classification.
os.environ["PATH"] = os.path.dirname(sys.executable) + os.pathsep + os.environ.get("PATH", "")
PY = Path(sys.executable).stem if os.name == "nt" else Path(sys.executable).name
CRITERIA = [{"id": "AC1", "text": "script prints OK", "command": PY + " -c \"print('OK')\""},
            {"id": "AC2", "text": "script exits cleanly", "command": PY + " -c \"pass\""}]
PROSE = [{"id": "AC1", "text": "script prints OK"}, {"id": "AC2", "text": "docs mention the flag"}]


def run(*args):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = cf.main([str(a) for a in args])
    return code, out.getvalue(), err.getvalue()


def jdump(path, data):
    Path(path).write_text(json.dumps(data, indent=2), encoding="utf-8")


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def pin_sha(path):
    """A skill pin as cf.py computes it (line-ending-insensitive)."""
    return cf.cfcaps.skill_sha(Path(path).read_bytes())


def make_env(tmp, extra_caps=(), skip=()):
    """A throwaway registry, skills and agent files that exercise the real resolver (no hard-coded success)."""
    tmp = Path(tmp)
    (tmp / "agents").mkdir(exist_ok=True)

    def skill(name, body="body", fm=None):
        d = tmp / "skills" / name
        d.mkdir(parents=True, exist_ok=True)
        text = fm if fm is not None else f"---\nname: {name}\ndescription: test\n---\n{body}\n"
        (d / "SKILL.md").write_text(text, encoding="utf-8")
        return d / "SKILL.md"

    def cap(cid, roles, cats, **kw):
        path = skill(cid)
        c = {"id": cid, "name": cid, "type": "methodology", "kind": "skill", "mandatory": True, "status": "resolved", "roles": roles,
             "categories": cats, "location": {"kind": "file", "path": str(path), "name": cid}, "preload_name": cid,
             "pinned_sha256": pin_sha(path), "limitations": "test",
             "observation": "unknown: test fixture", "application": "unknown: test fixture"}
        c.update(kw)
        return c
    caps = [
        {"id": "infra", "name": "infra", "type": "infrastructure", "mandatory": True, "status": "resolved",
         "categories": ["backend", "frontend", "fullstack", "infrastructure", "documentation"], "roles": ["planner", "worker", "verifier"],
         "probes": [{"name": "up", "kind": "command", "argv": [__import__("sys").executable, "-c", "print('up')"], "expect": "^up"}], "limitations": "test",
         "observation": "unknown: test fixture", "application": "unknown: test fixture"},
        cap("m-base", ["worker", "verifier"], ["backend", "frontend", "infrastructure"]),
        cap("m-front", ["worker"], ["frontend"]),
        cap("m-adhd", ["planner"], "*", trigger={"fact": "adhd_trigger"}),
        {"id": "m-missing", "name": "m-missing", "type": "methodology", "kind": "skill", "mandatory": True, "status": "unresolved",
         "unresolved_reason": "test: no source", "roles": ["worker"], "categories": ["documentation"], "limitations": "test",
         "observation": "unknown: test fixture", "application": "unknown: test fixture"},
        *extra_caps,
    ]
    reg = tmp / "registry.json"
    reg.write_text(json.dumps({"schema": "cf-capabilities-1", "capabilities": caps}), encoding="utf-8")

    def agent(name, skills):
        lines = ["---", f"name: {name}", "description: test", "tools: Read, Agent" if "adhd" in name else "tools: Read"]
        if skills:
            lines += ["skills:"] + [f"  - {x}" for x in skills]
        (tmp / "agents" / f"{name}.md").write_text("\n".join(lines + ["---", "body", ""]), encoding="utf-8")
    agent("flow-planner", [])
    agent("flow-planner-adhd", ["m-adhd"])
    agent("flow-worker", ["m-base"])
    agent("flow-verifier", ["m-base"])
    agent("flow-worker-frontend", ["m-base", "m-front"])
    agent("flow-verifier-frontend", ["m-base"])
    agent("flow-worker-documentation", [])
    agent("flow-verifier-documentation", [])
    return reg


def host_model(rundir, role, n, model="claude-opus-5-5", effort="high", agent_id=None):
    """Record model evidence from a host-style subagent transcript (agent-<id>.jsonl + .meta.json), as Claude Code writes it."""
    rundir = Path(rundir)
    agent = json.loads((rundir / f"bundle-{role}-a{n}.json").read_text(encoding="utf-8"))["agent"]
    agent_id = agent_id or f"a{role}{n}{rundir.name.lower()}0000"
    tdir = rundir.parent / "transcripts"
    tdir.mkdir(exist_ok=True)
    line = {"type": "assistant", "agentId": agent_id, "effort": effort, "requestId": "req1", "timestamp": "2026-12-12T10:00:00.000Z",
            "message": {"model": model, "usage": {"input_tokens": 10, "output_tokens": 5}}}
    (tdir / f"agent-{agent_id}.jsonl").write_text(json.dumps(line) + "\n", encoding="utf-8")
    (tdir / f"agent-{agent_id}.meta.json").write_text(json.dumps({"agentType": f"councilflow:{agent}"}), encoding="utf-8")
    return run("model-evidence", rundir, "--role", role, "--attempt", n, "--transcript", tdir / f"agent-{agent_id}.jsonl")


def clean_snapshot(repo):
    """A start snapshot of a tree that matched HEAD when `cf.py start` ran."""
    head = subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"], check=True, capture_output=True, text=True).stdout.strip()
    return {"head": head, "files": {}, "ignored": []}


def put(path, data):
    path.unlink(missing_ok=True) if data is None else path.write_bytes(data)


class RunCase(unittest.TestCase):
    """One task in a temp dir, driven only through cf.py commands (no hand-written task state)."""

    pre_worker = ()  # (path, bytes before the Worker or None), set by the git fixtures
    writes = ("a.py",)  # the packet's declared write scope; git fixtures widen it to the files their Worker changes

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)
        self.log = self.tmp / "runs.jsonl"
        self.dir = self.tmp / "T1"
        self.reg = make_env(self.tmp)
        # the cwd is a clean, committed repository of its own: the start snapshot and the write-scope gate must never
        # depend on the developer's working tree (git fixtures below chdir into their own repository instead)
        wt = self.tmp / "wt"
        wt.mkdir()
        (wt / "README").write_text("x\n", encoding="utf-8")
        for a in (("init", "-q"), ("add", "."), ("commit", "-q", "-m", "base")):
            subprocess.run(["git", "-C", str(wt), "-c", "user.name=t", "-c", "user.email=t@example.invalid",
                            "-c", "commit.gpgsign=false", *a], check=True, capture_output=True)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(wt)

    def start(self, criteria=CRITERIA, task="T1"):
        cfile = self.tmp / "criteria.json"
        jdump(cfile, criteria)
        after = [(p, p.read_bytes() if p.is_file() else None) for p, _ in self.pre_worker]
        for p, before in self.pre_worker:  # `start` runs before the Worker, so it sees the tree without the Worker's change
            put(p, before)
        try:
            return run("start", task, "--runs", self.log, "--criteria", cfile)
        finally:
            for p, data in after:
                put(p, data)

    def draft(self, criteria=CRITERIA):
        return {"objective": "o", "context": "c", "instructions": ["do it"], "files": ["a.py"], "writes": list(self.writes),
                "constraints": ["none"], "criteria": [dict(c) for c in criteria], "expected_output": "report",
                "tests": ["python -m pytest -q"], "decisions": [], "risks": ["edge"], "route_tags": "small bug fix",
                "worker": {"model": "sonnet", "effort": "medium", "reason": "small"}, "questions": []}

    def packet(self, criteria=CRITERIA, planner="ran"):
        self.start(criteria)
        jdump(self.dir / "draft.json", self.draft(criteria))
        return run("packet", self.dir / "draft.json", "--task-id", "T1", "--dir", self.dir, "--planner", planner)

    def s3(self, *args):
        """A Stage 3 command against the throwaway registry, skills and agents."""
        return run(*args, "--registry", self.reg, *(["--home", self.tmp] if args[0] == "resolve" else []),
                   *(["--agents", self.tmp / "agents"] if args[0] == "resolve" else []))

    def adhd_facts(self, **facts):
        jdump(self.tmp / "facts.json", facts)
        return run("adhd", self.dir, "--facts", self.tmp / "facts.json")

    def report(self, n, worker=True, **extra):
        """The Worker's answer; `worker=False` leaves out `cf.py dispatch --role worker`, as a Lead writing it would."""
        if worker:
            run("dispatch", self.dir, "--role", "worker")
        jdump(self.dir / f"report-a{n}.json", {"task_id": "T1", "attempt": n, "status": "done",
                                               "changed_files": ["a.py"], "commands": [], **extra})

    def hand_verdict(self, n, v="PASS", criteria=CRITERIA, basis="observed", **extra):
        data = {"task_id": "T1", "attempt": n, "verdict": v, "commands": [], "regressions": [],
                "criteria": [{"id": c["id"], "result": "pass" if v == "PASS" else "fail", "evidence": "looked fine",
                              **({"basis": basis} if basis else {})} for c in criteria],
                "corrections": [] if v == "PASS" else [{"criterion": "AC1", "fix": "x", "location": "a.py:1", "repro": "y"}],
                **extra}
        jdump(self.dir / f"verdict-a{n}.json", data)
        return data

    def next(self):
        return cf.next_action(self.dir)


class ReproductionTests(RunCase):
    """The four bypasses reproduced at the starting state. Each must FAIL on the old cf.py."""

    def test_v1_hand_written_pass_verdict_is_not_accepted(self):
        self.packet(PROSE)
        self.report(1)
        self.hand_verdict(1, "PASS", PROSE)
        self.assertNotEqual(self.next()["action"], "done")
        self.assertNotEqual(run("end", "T1", "verified", "--runs", self.log)[0], 0)

    def test_v2_command_that_exits_zero_cannot_complete_the_task(self):
        self.packet()
        self.report(1)
        run("check", self.dir)
        self.assertNotEqual(self.next()["action"], "done")
        self.assertNotEqual(run("end", "T1", "verified", "--runs", self.log)[0], 0)

    def test_v3_end_verified_without_packet_or_verdict_is_rejected(self):
        self.start()
        self.assertNotEqual(run("end", "T1", "verified", "--runs", self.log)[0], 0)
        self.assertNotIn('"outcome": "verified"', self.log.read_text(encoding="utf-8"))

    def test_v3b_log_cannot_forge_a_verified_end_event(self):
        self.start()
        code, _, _ = run("log", self.log, json.dumps({"task_id": "T1", "event": "end", "outcome": "verified"}))
        self.assertNotEqual(code, 0)
        self.assertNotIn("verified", self.log.read_text(encoding="utf-8"))

    def test_v4_retry_packet_that_drops_a_criterion_is_not_dispatched(self):
        self.packet(PROSE)
        self.report(1)
        p2 = json.loads((self.dir / "packet-a1.json").read_text(encoding="utf-8"))
        p2.update(attempt=2, prior_failure=[{"criterion": "AC1", "fix": "x"}])
        p2["criteria"] = p2["criteria"][:1]  # AC2 silently dropped
        jdump(self.dir / "packet-a2.json", p2)
        self.assertEqual(self.next()["action"], "fix_invalid")


class Flow(RunCase):
    """Drive a real run through the cf.py commands only; hand-written files appear only where a test attacks them."""

    def verdict_file(self, n, v="PASS", nonce=None, criteria=CRITERIA, meaningful=True, assess=True, edit=None, **extra):
        """Save a Verifier answer through `cf.py save-json`; `edit(data)` changes it first (a FAIL is never rewritten later)."""
        data = self.hand_verdict(n, v, criteria, **extra)
        data["nonce"] = nonce
        if assess:
            data["command_assessments"] = [{"id": c["id"], "meaningful": meaningful, "reason": "exercises the criterion"}
                                           for c in criteria if "command" in c]
            mut = self.dir / f"mutation-a{n}.json"
            if mut.is_file() and json.loads(mut.read_text(encoding="utf-8")).get("status") == "unavailable":
                # no git here, so nothing shows the command fails without the change: a PASS must say it is a guard
                for a in data["command_assessments"]:
                    a.update(regression_guard=True, reason="no git repository, so the mutation check could not run; "
                                                           "the command guards the criterion")
        if edit:
            edit(data)
        dest = self.dir / f"verdict-a{n}.json"
        if dest.exists():  # hand_verdict wrote it; the Lead's real path is save-json, which records it in the ledger
            dest.unlink()
        src = self.tmp / f"verifier-answer-a{n}.txt"
        jdump(src, data)
        code, _, err = run("save-json", src, dest)
        self.assertEqual(code, 0, err)
        return data

    def to_verifier(self, criteria=CRITERIA, planner="ran", stage3=True, changed=("a.py",), repo=None, worker=True):
        """start -> classify -> adhd -> preflight -> (planner bundle) -> packet -> worker bundle -> report ->
        (check) -> (mutate) -> verifier bundle -> dispatch, all through the real commands; returns the nonce."""
        self.start(criteria)
        if stage3:
            self.assertEqual(run("classify", self.dir, "--files", "a.py")[0], 0)
            self.assertEqual(self.adhd_facts(known_root_cause=True)[0], 0)
            self.assertEqual(self.s3("preflight", self.dir)[0], 0)
            if planner == "ran":
                self.assertEqual(self.s3("resolve", self.dir, "--role", "planner")[0], 0)
        self.assertEqual(self.packet(criteria, planner)[0], 0)
        if stage3:
            self.assertEqual(self.s3("resolve", self.dir, "--role", "worker")[0], 0)
        self.report(1, worker=worker, changed_files=list(changed))
        if stage3:
            self.assertEqual(run("model-evidence", self.dir, "--role", "worker", "--attempt", 1, "--effective", "unverified")[0], 0)
        if any("command" in c for c in criteria):
            self.assertEqual(run("check", self.dir)[0], 0)
        if any("command" in c for c in criteria):
            self.mutate(repo)
        if stage3:
            self.assertEqual(self.s3("resolve", self.dir, "--role", "verifier")[0], 0)
            self.assertEqual(host_model(self.dir, "verifier", 1)[0], 0)
        code, out, err = run("dispatch", self.dir)
        self.assertEqual(code, 0, err)
        return json.loads(out)["nonce"]

    def mutate(self, repo=None):
        """The mutation check; in the non-git temp dir it is `unavailable`, and a PASS then needs regression_guard."""
        code, out, err = run("mutate", self.dir, "--repo", repo or self.tmp)
        self.assertEqual(code, 0, err)
        return json.loads(out)

    def end_verified(self):
        return run("end", "T1", "verified", "--runs", self.log, "--registry", self.reg)


class HappyPathTests(Flow):
    def test_command_only_task_completes_only_with_check_and_independent_verdict(self):
        nonce = self.to_verifier()
        self.assertEqual(self.next()["action"], "dispatch_verifier")
        self.verdict_file(1, nonce=nonce)
        self.assertEqual(self.next(), {"action": "done", "attempt": 1})
        code, out, err = self.end_verified()
        self.assertEqual(code, 0, err)
        ev = [json.loads(line) for line in self.log.read_text(encoding="utf-8").splitlines()][-1]
        self.assertEqual((ev["event"], ev["outcome"]), ("end", "verified"))
        self.assertEqual(ev["evidence"]["check_sha256"], sha(self.dir / "check-a1.json"))
        self.assertEqual(ev["evidence"]["verdict_sha256"], sha(self.dir / "verdict-a1.json"))

    def test_prose_task_completes_with_verifier_only(self):
        nonce = self.to_verifier(PROSE)
        self.verdict_file(1, nonce=nonce, criteria=PROSE)
        self.assertEqual(self.end_verified()[0], 0)
        self.assertFalse((self.dir / "check-a1.json").exists())


class CompletionGateTests(Flow):
    def refused(self, *needles):
        code, _, err = self.end_verified()
        self.assertEqual(code, 2, err)
        for n in needles:
            self.assertIn(n, err)
        self.assertNotIn('"outcome": "verified"', self.log.read_text(encoding="utf-8"))

    def test_missing_verdict(self):
        self.to_verifier()
        self.refused("next action is dispatch_verifier")

    def test_missing_packet(self):
        self.start()
        self.refused("next action is plan")

    def test_missing_baseline(self):
        self.to_verifier()
        (self.dir / "baseline.json").unlink()
        self.refused("no baseline.json")

    def test_malformed_verdict(self):
        nonce = self.to_verifier()
        v = self.verdict_file(1, nonce=nonce)
        v["verdict"] = "MAYBE"
        jdump(self.dir / "verdict-a1.json", v)
        self.refused("verdict must be PASS or FAIL")

    def test_verdict_for_another_task_or_attempt(self):
        nonce = self.to_verifier()
        for field, value in (("task_id", "OTHER"), ("attempt", 2)):
            v = self.verdict_file(1, nonce=nonce)
            v[field] = value
            jdump(self.dir / "verdict-a1.json", v)
            self.refused("task_id/attempt must match the packet")

    def test_fail_verdict(self):
        nonce = self.to_verifier()
        self.verdict_file(1, "FAIL", nonce=nonce)
        self.assertEqual(self.next()["action"], "retry")
        self.refused("next action is retry")

    def test_missing_criterion_result_and_missing_evidence(self):
        nonce = self.to_verifier()
        v = self.verdict_file(1, nonce=nonce)
        v["criteria"] = v["criteria"][:1]
        jdump(self.dir / "verdict-a1.json", v)
        self.refused("criterion AC2 has no result")
        v = self.verdict_file(1, nonce=nonce)
        v["criteria"][0]["evidence"] = "  "
        jdump(self.dir / "verdict-a1.json", v)
        self.refused("criterion AC1 has no evidence")

    def test_extra_and_duplicate_criterion_results(self):
        nonce = self.to_verifier()
        v = self.verdict_file(1, nonce=nonce)
        v["criteria"].append({"id": "AC9", "result": "pass", "evidence": "invented"})
        jdump(self.dir / "verdict-a1.json", v)
        self.refused("result for unknown criterion AC9")
        v = self.verdict_file(1, nonce=nonce)
        v["criteria"].append(dict(v["criteria"][0]))
        jdump(self.dir / "verdict-a1.json", v)
        self.refused("duplicate result for criterion AC1")

    def test_pass_with_regression(self):
        nonce = self.to_verifier()
        self.verdict_file(1, nonce=nonce, regressions=["old behaviour broke"])
        self.refused("PASS requires every criterion pass")

    def test_wrong_stale_or_absent_nonce(self):
        nonce = self.to_verifier()
        for bad in ("0" * 32, None, ""):
            self.verdict_file(1, nonce=bad)
            self.refused("verdict nonce does not match")
        self.verdict_file(1, nonce=nonce)
        self.assertEqual(self.end_verified()[0], 0)

    def test_verdict_without_any_dispatch_record(self):
        self.packet()
        self.report(1)
        run("check", self.dir)
        self.mutate()
        self.verdict_file(1, nonce="a" * 32)
        self.refused("no recorded Verifier dispatch")

    def test_packet_or_report_edited_after_dispatch(self):
        nonce = self.to_verifier()
        self.verdict_file(1, nonce=nonce)
        r = json.loads((self.dir / "report-a1.json").read_text(encoding="utf-8"))
        r["notes"] = "edited after the Verifier looked"
        jdump(self.dir / "report-a1.json", r)
        self.refused("changed after")

    def test_check_result_edited_after_dispatch(self):
        nonce = self.to_verifier()
        self.verdict_file(1, nonce=nonce)
        c = json.loads((self.dir / "check-a1.json").read_text(encoding="utf-8"))
        c["criteria"][0]["evidence"] = "forged"
        jdump(self.dir / "check-a1.json", c)
        self.refused("check")

    def test_cf_check_output_is_not_accepted_as_a_verdict(self):
        self.to_verifier()
        (self.dir / "verdict-a1.json").write_text((self.dir / "check-a1.json").read_text(encoding="utf-8"), encoding="utf-8")
        self.refused("not a Verifier verdict")

    def test_stale_verdict_from_attempt_one_cannot_complete_attempt_two(self):
        nonce = self.to_verifier()
        self.verdict_file(1, "FAIL", nonce=nonce)
        self.assertEqual(run("retry", self.dir / "packet-a1.json", self.dir / "verdict-a1.json")[0], 0)
        self.s3("resolve", self.dir, "--role", "worker")
        self.report(2)
        run("model-evidence", self.dir, "--role", "worker", "--attempt", 2, "--effective", "unverified")
        run("check", self.dir)
        self.mutate()
        old = json.loads((self.dir / "verdict-a1.json").read_text(encoding="utf-8"))
        old.update(attempt=2, verdict="PASS", corrections=[])
        old["criteria"] = [dict(r, result="pass") for r in old["criteria"]]
        jdump(self.dir / "verdict-a2.json", old)
        self.refused("no recorded Verifier dispatch")
        code, out, _ = run("dispatch", self.dir)  # re-dispatch: the forged verdict is set aside as evidence
        self.assertEqual(code, 0)
        self.assertEqual(len(list((self.dir / "rejected").glob("verdict-a2-*.json"))), 1)
        jdump(self.dir / "verdict-a2.json", old)
        self.refused("verdict nonce does not match")

    def test_latest_packet_must_follow_a_recorded_failure(self):
        self.to_verifier()
        p = json.loads((self.dir / "packet-a1.json").read_text(encoding="utf-8"))
        p.update(attempt=2, prior_failure=[{"criterion": "AC1"}])
        jdump(self.dir / "packet-a2.json", p)
        a = self.next()
        self.assertEqual(a["action"], "fix_invalid")
        self.assertIn("attempt 1 was never failed", " ".join(a["errors"]))

    def test_attempts_must_be_contiguous(self):
        self.to_verifier()
        p = json.loads((self.dir / "packet-a1.json").read_text(encoding="utf-8"))
        p.update(attempt=3, prior_failure=[{"criterion": "AC1"}])
        jdump(self.dir / "packet-a3.json", p)
        self.assertIn("contiguous", " ".join(self.next()["errors"]))

    def test_log_cannot_forge_lifecycle_events(self):
        self.start()
        for ev in ("start", "end", "dispatch", "verdict"):
            code, _, err = run("log", self.log, json.dumps({"task_id": "T1", "event": ev, "outcome": "verified"}))
            self.assertEqual(code, 2)
            self.assertIn("written only by cf.py", err)
        code, _, err = run("log", self.log, json.dumps({"task_id": "T1", "event": "usage", "source": "cf"}))
        self.assertEqual(code, 2)

    def test_task_id_cannot_escape_the_runs_directory(self):
        for bad in ("../x", "a/b", "", ".hidden"):
            self.assertEqual(run("end", bad, "verified", "--runs", self.log)[0], 2)


class CompressionMarkerTests(unittest.TestCase):
    """Markers copied from a real headroom_compress result (headroom-ai 0.45.0) and the older format."""
    REAL = "<<ccr:ec25fb36eb22,string,520B>>"

    def packet(self, **over):
        p = {"task_id": "T1", "attempt": 1, "objective": "o", "context": "c", "instructions": ["i"], "files": ["a.py"], "writes": ["a.py"],
             "constraints": ["k"], "criteria": [{"id": "AC1", "text": "t"}], "expected_output": "r", "tests": ["t"],
             "decisions": [], "worker": {"model": "sonnet", "effort": "medium", "reason": "r"}, "route": {"tags": ["small bug fix"]}}
        p.update(over)
        return p

    def test_current_headroom_marker_is_rejected_outside_context(self):
        for field, value in (("criteria", [{"id": "AC1", "text": f"t {self.REAL}"}]), ("constraints", [self.REAL]),
                             ("files", [self.REAL]), ("objective", f"o {self.REAL}")):
            self.assertIn(f"{field} contains a compression marker", " ".join(cf.check_packet(self.packet(**{field: value}))))

    def test_marker_in_context_is_allowed(self):
        self.assertEqual(cf.check_packet(self.packet(context=f"background {self.REAL}")), [])

    def test_older_marker_still_rejected(self):
        self.assertIn("compression marker", " ".join(cf.check_packet(self.packet(constraints=["[12 items compressed to 3. hash=abcdef0123]"]))))


class BaselineTests(Flow):
    """Criteria are pinned at `start`; every packet, including retries, must equal the pin exactly."""

    def errors_for(self, mutate):
        self.packet()
        p = json.loads((self.dir / "packet-a1.json").read_text(encoding="utf-8"))
        mutate(p)
        base = cf.load_baseline(self.dir)
        return cf.check_packet(p, baseline=base)

    def test_identical_criteria_accepted(self):
        self.assertEqual(self.errors_for(lambda p: None), [])

    def test_advisory_check_field_is_not_pinned(self):
        self.assertEqual(self.errors_for(lambda p: p["criteria"][0].update(check="read the output")), [])

    def test_missing_criterion(self):
        self.assertIn("missing ['AC2']", " ".join(self.errors_for(lambda p: p["criteria"].pop())))

    def test_modified_text(self):
        self.assertIn("modified ['AC1']", " ".join(self.errors_for(lambda p: p["criteria"][0].update(text="script prints anything"))))

    def test_modified_command(self):
        self.assertIn("modified ['AC2']", " ".join(self.errors_for(lambda p: p["criteria"][1].update(command="true"))))

    def test_command_removed_from_a_command_criterion(self):
        self.assertIn("modified ['AC1']", " ".join(self.errors_for(lambda p: p["criteria"][0].pop("command"))))

    def test_reordered(self):
        self.assertIn("reordered", " ".join(self.errors_for(lambda p: p["criteria"].reverse())))

    def test_added_criterion(self):
        self.assertIn("added ['AC3']", " ".join(self.errors_for(lambda p: p["criteria"].append({"id": "AC3", "text": "extra"}))))

    def test_duplicate_criterion(self):
        out = " ".join(self.errors_for(lambda p: p["criteria"].append(dict(p["criteria"][0]))))
        self.assertIn("every criterion needs a unique id", out)
        self.assertIn("duplicate criterion id", out)

    def test_malformed_criteria(self):
        self.assertIn("cannot be compared", " ".join(self.errors_for(lambda p: p.update(criteria=["AC1"]))))
        self.assertIn("unsupported keys", " ".join(self.errors_for(lambda p: p["criteria"][0].update(waived=True))))

    def test_rejected_draft_is_set_aside_so_a_fresh_planner_draft_can_be_saved(self):
        bad = self.draft()
        bad["criteria"][0].pop("command")  # the live Planner moved the command into `check`
        self.start()
        jdump(self.dir / "draft.json", bad)
        code, _, err = run("packet", self.dir / "draft.json", "--task-id", "T1", "--dir", self.dir)
        self.assertEqual(code, 2)
        self.assertIn("moved to rejected/", err)
        self.assertFalse((self.dir / "draft.json").exists())
        self.assertEqual(len(list((self.dir / "rejected").glob("draft-*.json"))), 1)  # kept as evidence
        good = self.tmp / "planner2.txt"
        good.write_text("```json\n" + json.dumps(self.draft()) + "\n```", encoding="utf-8")
        self.assertEqual(run("save-json", good, self.dir / "draft.json")[0], 0)
        self.assertEqual(run("packet", self.dir / "draft.json", "--task-id", "T1", "--dir", self.dir)[0], 0)

    def test_rejection_never_moves_a_draft_outside_the_run_dir(self):
        self.start()
        other = self.tmp / "elsewhere.json"
        bad = self.draft()
        bad["criteria"].pop()
        jdump(other, bad)
        self.assertEqual(run("packet", other, "--task-id", "T1", "--dir", self.dir)[0], 2)
        self.assertTrue(other.exists())

    def test_wrong_task_reference(self):
        self.assertIn("task_id differs", " ".join(self.errors_for(lambda p: p.update(task_id="T2"))))

    def test_invalid_attempt_numbers(self):
        for bad in (0, -1, True, "2", 1.5):
            self.assertIn("attempt must be an integer >= 1", " ".join(self.errors_for(lambda p: p.update(attempt=bad))))

    def test_start_rejects_malformed_and_conflicting_criteria(self):
        for bad in ([], ["x"], [{"id": "A"}], [{"id": "A", "text": "t"}, {"id": "A", "text": "u"}], [{"id": "A", "text": "t", "command": ""}]):
            cfile = self.tmp / "bad.json"
            jdump(cfile, bad)
            self.assertEqual(run("start", "T9", "--runs", self.log, "--criteria", cfile)[0], 2)
        self.assertEqual(self.start()[0], 0)
        self.assertEqual(self.start()[0], 0)  # identical restart is idempotent
        self.assertEqual(self.start(PROSE)[0], 2)  # a different restart is refused

    def test_start_without_criteria_is_refused(self):
        self.assertEqual(run("start", "T1", "--runs", self.log)[0], 2)
        self.assertFalse((self.dir / "baseline.json").exists())

    def test_baseline_edit_is_detected_by_hash_and_by_the_log(self):
        self.packet()
        b = json.loads((self.dir / "baseline.json").read_text(encoding="utf-8"))
        b["criteria"][1]["command"] = "true"  # a lone edit breaks the file's own hash
        jdump(self.dir / "baseline.json", b)
        self.assertIn("inconsistent", " ".join(self.next()["errors"]))
        b["criteria_sha256"] = cf.criteria_sha256(b["criteria"])  # a consistent forgery is caught by the log's pin
        jdump(self.dir / "baseline.json", b)
        self.assertIn("runs log recorded at start", " ".join(self.next()["errors"]))

    def test_canonical_form_is_stable_and_order_sensitive(self):
        a = cf.criteria_sha256([{"id": "A", "text": "t", "command": "c"}, {"id": "B", "text": "u"}])
        self.assertEqual(a, cf.criteria_sha256([{"command": "c", "text": "t", "id": "A", "check": "ignored"}, {"text": "u", "id": "B"}]))
        self.assertNotEqual(a, cf.criteria_sha256([{"id": "B", "text": "u"}, {"id": "A", "text": "t", "command": "c"}]))
        self.assertNotEqual(a, cf.criteria_sha256([{"id": "A", "text": "t", "command": "c"}, {"id": "B", "text": "u "}]))

    def test_retry_that_drifts_is_refused_by_next_and_check(self):
        nonce = self.to_verifier()
        self.verdict_file(1, "FAIL", nonce=nonce)
        self.assertEqual(run("retry", self.dir / "packet-a1.json", self.dir / "verdict-a1.json")[0], 0)
        p2 = json.loads((self.dir / "packet-a2.json").read_text(encoding="utf-8"))
        self.assertEqual(p2["criteria"], json.loads((self.dir / "packet-a1.json").read_text(encoding="utf-8"))["criteria"])
        p2["criteria"][0]["text"] = "script prints something"
        jdump(self.dir / "packet-a2.json", p2)
        a = self.next()
        self.assertEqual(a["action"], "fix_invalid")
        self.assertIn("modified ['AC1']", " ".join(a["errors"]))
        self.assertEqual(run("check", self.dir)[0], 2)


class CommandOnlyGateTests(Flow):
    """A command that exits 0 proves only that it ran. Completion needs the independent Verifier's judgement of it."""
    MEANINGLESS = [{"id": "AC1", "text": "the parser rejects malformed input", "command": PY + " -c \"pass\""},
                   {"id": "AC2", "text": "totals are correct", "command": PY + " -c \"import sys; sys.exit(0)\""}]

    def test_meaningless_commands_pass_the_check_but_not_the_task(self):
        self.to_verifier(self.MEANINGLESS)
        c = json.loads((self.dir / "check-a1.json").read_text(encoding="utf-8"))
        self.assertEqual((c["result"], c["independent"]), ("PASS", False))
        self.assertEqual(self.end_verified()[0], 2)
        self.assertEqual(self.next()["action"], "dispatch_verifier")

    def test_verifier_cannot_pass_a_criterion_whose_command_it_judged_meaningless(self):
        nonce = self.to_verifier(self.MEANINGLESS)
        self.verdict_file(1, nonce=nonce, criteria=self.MEANINGLESS, meaningful=False)
        code, _, err = self.end_verified()
        self.assertEqual(code, 2)
        self.assertIn("judged not meaningful cannot support a pass", err)

    def test_verifier_must_assess_every_command(self):
        nonce = self.to_verifier(self.MEANINGLESS)
        self.verdict_file(1, nonce=nonce, criteria=self.MEANINGLESS, assess=False)
        self.assertIn("must assess whether it tests the criterion", self.end_verified()[2])

    def test_verifier_rejecting_meaningless_evidence_yields_a_retry_not_completion(self):
        nonce = self.to_verifier(self.MEANINGLESS)
        def unverified(data):
            for r in data["criteria"]:
                r["result"] = "unverified"
        self.verdict_file(1, "FAIL", nonce=nonce, criteria=self.MEANINGLESS, meaningful=False, edit=unverified)
        self.assertEqual(self.next()["action"], "retry")
        self.assertEqual(self.end_verified()[0], 2)

    def test_legitimate_command_backed_criteria_complete_with_check_and_verifier(self):
        nonce = self.to_verifier()
        self.verdict_file(1, nonce=nonce)
        self.assertEqual(self.end_verified()[0], 0)

    def test_failing_command_check_gets_a_verifier_and_can_never_complete_the_attempt(self):
        bad = [{"id": "AC1", "text": "t", "command": PY + " -c \"import sys; sys.exit(3)\""}]
        self.packet(bad)
        self.report(1)
        self.assertEqual(run("check", self.dir)[0], 0)
        self.mutate()
        self.assertEqual(self.next()["action"], "dispatch_verifier")
        code, out, _ = run("dispatch", self.dir)
        self.assertIn("not a retry source", run("retry", self.dir / "packet-a1.json", self.dir / "check-a1.json")[2])
        self.verdict_file(1, nonce=json.loads(out)["nonce"], criteria=bad)  # a PASS against the failing check
        self.assertEqual(self.end_verified()[0], 2)
        self.assertIn("cannot stand against a failing command check", " ".join(self.next()["errors"]))
        code, out, _ = run("dispatch", self.dir)
        self.verdict_file(1, "FAIL", nonce=json.loads(out)["nonce"], criteria=bad)
        self.assertEqual(self.next()["action"], "retry")
        self.assertEqual(self.end_verified()[0], 2)

    def test_save_json_repairs_only_lone_backslashes_and_never_overwrites(self):
        src, dest = self.tmp / "raw.txt", self.tmp / "out.json"
        raw = 'Verifier says:\n{"note": "regex [^\\w\\s] and a real \\\\ backslash, a \\"quote\\" and \\u00e8", "n": 1}\nthanks'
        src.write_text(raw, encoding="utf-8")
        code, out, err = run("save-json", src, dest)
        self.assertEqual(code, 0, err)
        self.assertTrue(json.loads(out)["repaired_escapes"])
        self.assertEqual(json.loads(dest.read_text(encoding="utf-8"))["note"], 'regex [^\\w\\s] and a real \\ backslash, a "quote" and è')
        self.assertEqual(run("save-json", src, dest)[0], 2)
        src.write_text("no json here", encoding="utf-8")
        self.assertEqual(run("save-json", src, self.tmp / "x.json")[0], 2)

    def test_dispatch_is_refused_until_the_command_check_has_run(self):
        self.packet()
        self.report(1)
        self.assertEqual(run("dispatch", self.dir)[0], 2)
        self.assertEqual(self.next()["action"], "run_check")


class CriterionTimeoutTests(Flow):
    """A criterion may pin its own command timeout (integer seconds, 1..3600); the default stays EXEC_TIMEOUT."""
    SLEEP = PY + " -c \"import time; time.sleep(3)\""

    def crit(self, timeout):
        return [{"id": "AC1", "text": "slow command", "command": self.SLEEP, "timeout": timeout}]

    def test_a_pinned_timeout_is_written_to_the_baseline_and_honoured_by_check(self):
        crit = self.crit(1) + [{"id": "AC2", "text": "same command, longer limit", "command": self.SLEEP, "timeout": 30}]
        self.to_verifier(crit, stage3=False)
        base = json.loads((self.dir / "baseline.json").read_text(encoding="utf-8"))
        self.assertEqual({c["id"]: c["timeout"] for c in base["criteria"]}, {"AC1": 1, "AC2": 30})
        rows = {r["id"]: r for r in json.loads((self.dir / "check-a1.json").read_text(encoding="utf-8"))["criteria"]}
        self.assertEqual(rows["AC1"]["result"], "fail")
        self.assertIn("timeout after 1s", rows["AC1"]["evidence"])
        self.assertEqual(rows["AC2"]["result"], "pass", rows["AC2"]["evidence"])

    def test_invalid_timeouts_are_refused_at_start(self):
        for bad in (0, -5, 3601, "10", True, 1.5):
            with self.subTest(timeout=bad):
                code, _, err = self.start(self.crit(bad))
                self.assertEqual(code, 2, err)
                self.assertIn("timeout must be an integer from 1 to 3600", err)
        for ok in (1, 3600):
            with self.subTest(timeout=ok):
                self.assertEqual(self.start(self.crit(ok), task=f"T{ok}")[0], 0)

    def test_a_packet_that_drops_or_changes_a_timeout_differs_from_the_baseline(self):
        self.packet(self.crit(1))
        base = cf.load_baseline(self.dir)
        for edit in (lambda c: c.pop("timeout"), lambda c: c.update(timeout=3600)):
            p = json.loads((self.dir / "packet-a1.json").read_text(encoding="utf-8"))
            edit(p["criteria"][0])
            self.assertIn("modified ['AC1']", " ".join(cf.check_packet(p, baseline=base)))

    def test_the_default_timeout_is_unchanged(self):
        self.assertEqual(cf.EXEC_TIMEOUT, 120)
        self.assertNotIn("timeout", cf.pin_criteria(CRITERIA)[0])


class MutationGateTests(Flow):
    """`cf.py mutate` reverts the changed files to a base commit in a copy and reruns each command there.
    A command that still passes cannot show the change; PASS on it needs an explicit regression_guard."""
    ADD = {"id": "AC1", "text": "add returns the sum", "command": PY + " -c \"import calc, sys; sys.exit(0 if calc.add(2, 2) == 4 else 1)\""}
    IMPORTS = {"id": "AC2", "text": "calc still imports", "command": PY + " -c \"import calc\""}

    def git_repo(self, worker_files=None):
        """A real git repo with a buggy commit, then the Worker's uncommitted fix; the test runs from its root."""
        if not shutil.which("git"):
            self.skipTest("git not installed")
        repo = self.tmp / "repo"
        repo.mkdir()

        def git(*a):
            subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.invalid",
                            "-c", "commit.gpgsign=false", *a], check=True, capture_output=True)
        (repo / "calc.py").write_text("def add(a, b):\n    return a - b\n", encoding="utf-8")
        git("init", "-q")
        git("add", ".")
        git("commit", "-q", "-m", "base")
        worker = worker_files or {"calc.py": "def add(a, b):\n    return a + b\n"}
        self.pre_worker = [(repo / n, (repo / n).read_bytes() if (repo / n).is_file() else None) for n in worker]
        self.writes = tuple(sorted(set(worker) | {"a.py"}))
        for name, text in worker.items():
            (repo / name).write_text(text, encoding="utf-8")
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(repo)
        return repo

    def mutation(self):
        return json.loads((self.dir / "mutation-a1.json").read_text(encoding="utf-8"))

    def test_discriminating_command_passes(self):
        repo = self.git_repo()
        nonce = self.to_verifier([self.ADD], changed=["calc.py"], repo=repo)
        m = self.mutation()
        self.assertEqual((m["status"], m["reverted"], m["base"]), ("ran", ["calc.py"], "HEAD"))
        self.assertEqual([(r["id"], r["discriminates"]) for r in m["criteria"]], [("AC1", True)])
        self.assertNotEqual(m["criteria"][0]["baseline_exit"], 0)
        self.assertEqual((repo / "calc.py").read_text(encoding="utf-8"), "def add(a, b):\n    return a + b\n")  # real repo untouched
        self.verdict_file(1, nonce=nonce, criteria=[self.ADD])
        code, out, err = self.end_verified()
        self.assertEqual(code, 0, err)
        ev = json.loads(self.log.read_text(encoding="utf-8").splitlines()[-1])["evidence"]
        self.assertEqual((ev["mutation"]["status"], ev["mutation_sha256"]), ("ran", sha(self.dir / "mutation-a1.json")))

    def test_command_passing_on_the_unchanged_code_blocks_pass_unless_it_is_a_regression_guard(self):
        repo = self.git_repo()
        crit = [self.ADD, self.IMPORTS]
        nonce = self.to_verifier(crit, changed=["calc.py"], repo=repo)
        self.assertEqual([r["discriminates"] for r in self.mutation()["criteria"]], [True, False])
        self.verdict_file(1, nonce=nonce, criteria=crit)
        code, _, err = self.end_verified()
        self.assertEqual(code, 2)
        self.assertIn("criterion AC2: its command also passes with the change reverted", err)
        self.assertNotIn("criterion AC1: its command", err)
        v = self.verdict_file(1, nonce=nonce, criteria=crit)
        v["command_assessments"][1]["regression_guard"] = "yes"  # must be a real bool
        jdump(self.dir / "verdict-a1.json", v)
        self.assertIn("regression_guard, if given, is a bool", self.end_verified()[2])
        v["command_assessments"][1].update(regression_guard=True, reason="guards that calc keeps importing")
        jdump(self.dir / "verdict-a1.json", v)
        code, _, err = self.end_verified()
        self.assertEqual(code, 0, err)

    def test_a_file_new_in_the_change_is_removed_from_the_copy(self):
        repo = self.git_repo({"calc.py": "def add(a, b):\n    return a + b\n", "extra.py": "X = 1\n"})
        new = {"id": "AC3", "text": "extra exists", "command": PY + " -c \"import extra\""}
        res = cf.mutation_probe(repo, "HEAD", ["calc.py", "./extra.py"], [new, self.IMPORTS], clean_snapshot(repo))  # start saw a clean tree
        self.assertEqual((res["status"], res["reverted"]), ("ran", ["calc.py", "extra.py"]))
        self.assertEqual([(r["id"], r["discriminates"]) for r in res["criteria"]], [("AC3", True), ("AC2", False)])
        edited = {**clean_snapshot(repo), "files": {"extra.py": "0" * 64}}  # untracked at start, edited since
        for before in (None, edited):  # no snapshot, or extra.py was already there: its deletion proves nothing
            row = cf.mutation_probe(repo, "HEAD", ["calc.py", "extra.py"], [new], before)["criteria"][0]
            self.assertEqual((row["discriminates"], row["needs_guard"]), (None, True), before)
        untouched = {**clean_snapshot(repo), "files": {"extra.py": sha(repo / "extra.py")}}
        self.assertEqual(cf.mutation_probe(repo, "HEAD", ["calc.py", "extra.py"], [new], untouched)["status"], "invalid_report")
        self.assertTrue((repo / "extra.py").is_file())
        bad = cf.mutation_probe(repo, "HEAD", ["../outside.py"], [new])
        self.assertEqual(bad["status"], "invalid_report")  # never writes outside the copy, and never `unavailable` (F2)
        (repo / "pkg").mkdir()
        self.assertIn("directory", cf.mutation_probe(repo, "HEAD", ["pkg/"], [new])["reason"])  # a directory is not a file

    def test_a_symlinked_directory_cannot_lead_outside_the_copy(self):
        repo = self.git_repo()
        outside = self.tmp / "outside"
        outside.mkdir()
        (outside / "x.py").write_text("keep\n", encoding="utf-8")
        try:
            (repo / "link").symlink_to(outside, target_is_directory=True)
        except OSError:
            self.skipTest("no symlink privilege on this machine")
        res = cf.mutation_probe(repo, "HEAD", ["calc.py", "link/x.py"], [self.ADD])
        self.assertEqual(res["status"], "invalid_report")
        self.assertEqual((outside / "x.py").read_text(encoding="utf-8"), "keep\n")

    def test_an_unchanged_listed_file_is_an_invalid_report_with_a_base_hint(self):
        repo = self.git_repo()
        res = cf.mutation_probe(repo, "HEAD", ["README.md"], [self.ADD])  # absent in HEAD and on disk: no diff
        self.assertEqual(res["status"], "invalid_report")  # F2: the Worker's report cannot make the check `unavailable`
        self.assertIn("--base", res["reason"])  # the committed-change case still gets the hint
        bad = cf.mutation_probe(repo, "no-such-ref", ["calc.py"], [self.ADD])
        self.assertEqual(bad["status"], "invalid_base")
        self.assertIn("pass --base", bad["reason"])

    def test_no_git_is_unavailable_and_blocks_a_pass_without_regression_guards(self):
        nonce = self.to_verifier()  # the temp dir is not a git repository
        m = self.mutation()
        self.assertEqual((m["status"], m["criteria"]), ("unavailable", []))
        self.assertTrue(m["reason"].strip())
        # a Worker can cause `unavailable` (core.bare, a deleted .git), so it never counts as evidence (R3)
        v = self.verdict_file(1, nonce=nonce)
        for a in v["command_assessments"]:
            a.pop("regression_guard")
        jdump(self.dir / "verdict-a1.json", v)
        code, _, err = self.end_verified()
        self.assertEqual(code, 2)
        self.assertIn("the mutation check was unavailable", err)
        self.verdict_file(1, nonce=nonce)  # the helper guards each command criterion with a reason
        code, _, err = self.end_verified()
        self.assertEqual(code, 0, err)
        ev = json.loads(self.log.read_text(encoding="utf-8").splitlines()[-1])["evidence"]
        self.assertEqual(ev["mutation"]["status"], "unavailable")  # reported, never hidden

    def test_run_mutation_action_appears_and_the_file_is_written_once(self):
        mixed = [CRITERIA[0], PROSE[1]]  # a mixed packet: the command check runs first, then the mutation check
        self.packet(mixed)
        self.report(1)
        self.assertEqual(self.next()["action"], "run_check")
        self.assertEqual(run("check", self.dir)[0], 0)
        a = self.next()
        self.assertEqual((a["action"], a["attempt"]), ("run_mutation", 1))
        self.assertIn("cf.py mutate", a["command"])
        self.assertEqual(run("dispatch", self.dir)[0], 2)
        self.mutate()
        before = (self.dir / "mutation-a1.json").read_bytes()
        self.assertEqual(run("mutate", self.dir, "--repo", self.tmp)[0], 2)
        self.assertEqual((self.dir / "mutation-a1.json").read_bytes(), before)
        a = self.next()
        self.assertEqual((a["action"], a["mutation"], a["check"]), ("dispatch_verifier", str(self.dir / "mutation-a1.json"), str(self.dir / "check-a1.json")))

    def test_stale_mutation_after_a_packet_change_is_rejected(self):
        mixed = [CRITERIA[0], PROSE[1]]
        self.packet(mixed)
        self.report(1)
        run("check", self.dir)
        self.mutate()
        p = json.loads((self.dir / "packet-a1.json").read_text(encoding="utf-8"))
        p["context"] = "changed after the mutation check"
        jdump(self.dir / "packet-a1.json", p)
        self.assertEqual(self.next()["action"], "fix_invalid")  # the command check is stale first
        self.assertIn("mutation result is stale", " ".join(cf.validate_mutation(self.dir, 1, p)))

    def test_mutation_forged_after_dispatch_is_detected(self):
        repo = self.git_repo()
        crit = [self.ADD, self.IMPORTS]
        nonce = self.to_verifier(crit, changed=["calc.py"], repo=repo)
        m = self.mutation()
        m["criteria"][1].update(baseline_exit=1, discriminates=True)  # internally consistent forgery
        jdump(self.dir / "mutation-a1.json", m)
        self.verdict_file(1, nonce=nonce, criteria=crit)
        code, _, err = self.end_verified()
        self.assertEqual(code, 2)
        self.assertIn("the mutation check changed after the Verifier was dispatched", err)


if __name__ == "__main__":
    unittest.main()
