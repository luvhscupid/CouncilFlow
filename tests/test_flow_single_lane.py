"""Single-Lane Trust Upgrade (2026-12-12): fixed Verifier, MCP freshness, write scope, risk floor, cause-aware retry.

IDs in test names refer to reports/single-lane-trust-upgrade/bundle/docs/09-TEST-MATRIX.md.
"""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
import unittest

from test_flow_integrity import CRITERIA, Flow, cf, host_model, jdump, make_env, run

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "plugins/councilflow/skills/flow/SKILL.md"


def jload(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


class FixedVerifier(Flow):
    def test_v01_v02_v06_verifier_tier_ignores_route_and_planner(self):
        for route in ({"status": "NO_MATCH", "worker_floor": None, "verifier": None},
                      {"status": "MATCHED", "route": "simple_change", "verifier": {"model": "sonnet", "effort": "medium"}}):
            packet = {"worker": {"model": "sonnet", "effort": "medium", "reason": "r", "override_reason": "owner said so"},
                      "route": route}
            self.assertEqual(cf._tier(packet, "verifier"), {"model": "opus", "effort": "high"})

    def test_v01_next_dispatches_the_fixed_tier(self):
        self.to_verifier()
        (self.dir / "dispatch-a1.json").unlink()
        act = self.next()
        self.assertEqual(act["action"], "dispatch_verifier")
        self.assertEqual((act["model"], act["effort"]), ("opus", "high"))

    def test_v03_retry_keeps_the_fixed_tier(self):
        nonce = self.to_verifier()
        self.verdict_file(1, "FAIL", nonce=nonce)
        code, out, err = run("retry", self.dir / "packet-a1.json", self.dir / "verdict-a1.json")
        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads(out)["verifier"], {"model": "opus", "effort": "high"})

    def test_v05_lead_claims_unverified_and_wrong_effort_block_completion(self):
        nonce = self.to_verifier()
        self.verdict_file(1, nonce=nonce)
        cases = [
            (lambda: run("model-evidence", self.dir, "--role", "verifier", "--attempt", 1, "--effective", "unverified"), "status 'unverified'"),
            (lambda: run("model-evidence", self.dir, "--role", "verifier", "--attempt", 1, "--effective", "claude-opus-5-5"), "source 'lead_claim'"),
            (lambda: host_model(self.dir, "verifier", 1, effort="medium"), "different model than intended"),
            (lambda: host_model(self.dir, "verifier", 1, model="claude-sonnet-5-5"), "different model than intended"),
        ]
        for record, why in cases:
            with self.subTest(why=why):
                record()
                code, _, err = self.end_verified()
                self.assertEqual(code, 2)
                self.assertIn(why, err)
        (self.dir / "model-verifier-a1.json").unlink()
        self.assertIn("no model-verifier-a1.json", self.end_verified()[2])
        self.assertEqual(host_model(self.dir, "verifier", 1)[0], 0)
        code, _, err = self.end_verified()
        self.assertEqual(code, 0, err)

    def test_transcript_of_another_agent_or_reused_id_is_refused(self):
        self.to_verifier()
        tdir = self.tmp / "transcripts"
        tdir.mkdir(exist_ok=True)
        (tdir / "agent-zz11zz.jsonl").write_text(json.dumps({"type": "assistant", "message": {"model": "claude-opus-5-5"}}) + "\n",
                                               encoding="utf-8")
        jdump(tdir / "agent-zz11zz.meta.json", {"agentType": "general-purpose"})
        code, _, err = run("model-evidence", self.dir, "--role", "verifier", "--attempt", 1, "--transcript", tdir / "agent-zz11zz.jsonl")
        self.assertEqual(code, 2)
        self.assertIn("not 'councilflow:flow-verifier'", err)
        self.assertEqual(host_model(self.dir, "worker", 1, model="claude-sonnet-5-5", effort="medium", agent_id="same0001")[0], 0)
        jdump(self.dir / "model-worker-a2.json", jload(self.dir / "model-worker-a1.json"))
        (self.dir / "model-worker-a1.json").unlink()
        code, _, err = host_model(self.dir, "worker", 1, model="claude-sonnet-5-5", effort="medium", agent_id="same0001")
        self.assertEqual(code, 2)
        self.assertIn("already recorded in model-worker-a2.json", err)

    def test_transcript_tokens_and_effort_are_recorded(self):
        self.to_verifier()
        rec = jload(self.dir / "model-verifier-a1.json")
        self.assertEqual((rec["effective"], rec["effective_effort"], rec["source_kind"], rec["status"]),
                         ("claude-opus-5-5", "high", "host_transcript", "match"))
        self.assertEqual(rec["tokens"]["output_tokens"], 5)

    def test_v04_skill_has_no_model_less_fallback(self):
        text = SKILL.read_text(encoding="utf-8")
        self.assertNotIn("retry without `effort`, then without `model`", text)
        self.assertIn("never without `model`", text)

    def test_telemetry_keeps_unknown_distinct_from_zero(self):
        self.to_verifier()
        tel = jload_out(run("telemetry", self.dir))
        a1 = tel["attempts"][0]
        self.assertEqual(a1["worker"]["model"], "unverified")
        self.assertEqual(a1["worker"]["tokens"], "unknown")
        self.assertEqual(a1["verifier"]["tokens"]["output_tokens"], 5)
        self.assertEqual(a1["verdict"], "unknown")
        self.assertEqual(tel["final_outcome"], "open")
        self.assertIsNone(a1["retry_cause"])


def git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, text=True).stdout


def new_repo(path):
    path.mkdir(parents=True, exist_ok=True)
    git(path, "init", "-q")
    git(path, "config", "user.email", "t@example.invalid")
    git(path, "config", "user.name", "t")
    (path / "main.go").write_text("package main\n", encoding="utf-8")
    (path / "a.py").write_text("A = 1\n", encoding="utf-8")
    (path / ".gitignore").write_text("*.log\n", encoding="utf-8")
    git(path, "add", "-A")
    git(path, "commit", "-qm", "init")
    return path


def status_for(root, **over):
    return {"status": "ready", "root_path": str(root), "last_scan_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), **over}


class RepoState(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.repo = new_repo(self.tmp / "repo")

    def sid(self):
        return cf.state_id(cf.repo_state(self.repo))

    def test_m01_to_m06_every_kind_of_change_moves_the_state(self):
        changes = {
            "M-01 edited .go": lambda: (self.repo / "main.go").write_text("package main\n// x\n", encoding="utf-8"),
            "M-02 deleted .py": lambda: (self.repo / "a.py").unlink(),
            "M-03 new file in new dir": lambda: ((self.repo / "pkg").mkdir(), (self.repo / "pkg" / "b.py").write_text("B = 2\n", encoding="utf-8")),
            "M-04 staged rename": lambda: git(self.repo, "mv", "a.py", "c.py"),
            "M-05 unstaged rename": lambda: os.replace(self.repo / "a.py", self.repo / "d.py"),
            "M-06 untracked file": lambda: (self.repo / "notes.txt").write_text("n\n", encoding="utf-8"),
        }
        for name, change in changes.items():
            with self.subTest(name):
                before = self.sid()
                change()
                self.assertNotEqual(self.sid(), before)
                git(self.repo, "reset", "-q", "--hard")
                git(self.repo, "clean", "-qfd")
                self.assertEqual(self.sid(), before)

    def test_ignored_file_does_not_move_the_state_and_no_extension_list(self):
        before = self.sid()
        (self.repo / "debug.log").write_text("x\n", encoding="utf-8")
        self.assertEqual(self.sid(), before)
        (self.repo / "data.weird-ext").write_text("x\n", encoding="utf-8")
        self.assertNotEqual(self.sid(), before)

    def test_no_repository_means_no_state(self):
        self.assertIsNone(cf.repo_state(self.tmp))


class IndexProtocol(RepoState):
    def setUp(self):
        super().setUp()
        self.d = self.tmp / "run"
        self.d.mkdir()

    def end(self, point="lead", **over):
        f = self.tmp / "status.json"
        jdump(f, status_for(cf.repo_state(self.repo)["root"], **over))
        return cf.index_end(self.d, point, f, cwd=self.repo)

    def test_m07_dirty_tree_indexed_as_is_is_fresh(self):
        (self.repo / "main.go").write_text("package main // dirty\n", encoding="utf-8")
        cf.index_begin(self.d, "worker-a1", cwd=self.repo)
        self.assertEqual(self.end("worker-a1")["mode"], "mcp")
        dec, problem = cf.retrieval_status(self.d, "worker-a1", cwd=self.repo)
        self.assertIsNone(problem)
        self.assertEqual(dec["mode"], "mcp")
        (self.repo / "a.py").write_text("A = 2\n", encoding="utf-8")
        dec, problem = cf.retrieval_status(self.d, "worker-a1", cwd=self.repo)
        self.assertIn("changed since the index", problem)

    def test_m08_m11_m12_change_during_indexing_retries_once_then_falls_back(self):
        cf.index_begin(self.d, "verifier-a1", cwd=self.repo)
        (self.repo / "a.py").write_text("A = 3\n", encoding="utf-8")
        res = self.end("verifier-a1")
        self.assertEqual((res["ok"], res["mode"]), (False, None))
        self.assertIn("S1 != S2", res["errors"][0])
        cf.index_begin(self.d, "verifier-a1", cwd=self.repo)
        res = cf.index_end(self.d, "verifier-a1", unavailable="server not connected", cwd=self.repo)
        self.assertEqual(res["mode"], "fallback")
        self.assertIn("never claim graph results", res["next"])
        dec, problem = cf.retrieval_status(self.d, "verifier-a1", cwd=self.repo)
        self.assertEqual((dec["mode"], problem), ("fallback", None))
        self.assertIn("server not connected", dec["reason"])
        with self.assertRaises(ValueError):
            cf.index_begin(self.d, "verifier-a1", cwd=self.repo)

    def test_m09_wrong_root_and_old_scan_are_rejected(self):
        cf.index_begin(self.d, "lead", cwd=self.repo)
        self.assertIn("!= worktree root", " ".join(self.end(root_path=str(self.tmp))["errors"]))
        cf.index_begin(self.d, "lead", cwd=self.repo)
        res = self.end(last_scan_at="2020-01-01T00:00:00Z")
        self.assertEqual(res["mode"], "fallback")
        self.assertIn("predates the state", res["errors"][0])

    def test_m10_main_index_is_not_accepted_for_another_worktree(self):
        wt = self.tmp / "wt"
        git(self.repo, "worktree", "add", "-q", str(wt))
        cf.index_begin(self.d, "lead", cwd=wt)
        f = self.tmp / "status.json"
        jdump(f, status_for(cf.repo_state(self.repo)["root"]))  # the main repository's index
        res = cf.index_end(self.d, "lead", f, cwd=wt)
        self.assertFalse(res["ok"])
        self.assertIn("!= worktree root", res["errors"][0])

    def test_undeterminable_state_stops(self):
        with self.assertRaisesRegex(ValueError, "cannot be determined"):
            cf.index_begin(self.d, "lead", cwd=self.tmp)


INDEX_CAP = {"id": "codebase-memory", "name": "cm", "type": "infrastructure", "mandatory": True, "status": "resolved",
             "categories": ["backend", "frontend", "fullstack", "infrastructure", "documentation"], "roles": ["planner", "worker", "verifier"],
             "probes": [{"name": "index", "kind": "index_state", "point": "lead"}], "limitations": "test",
             "observation": "unknown: test fixture", "application": "unknown: test fixture"}


class FreshnessGate(Flow):
    """M-07..M-12 through the real commands: preflight needs the lead decision, every Worker/Verifier resolve its own."""

    def setUp(self):
        super().setUp()
        self.reg = make_env(self.tmp, extra_caps=[INDEX_CAP])

    def index(self, point, ok=True):
        run("index", self.dir, "begin", "--point", point)
        if ok:
            f = self.tmp / f"status-{point}.json"
            jdump(f, status_for(cf.repo_state(Path.cwd())["root"]))
            return run("index", self.dir, "end", "--point", point, "--memory-status", f)
        return run("index", self.dir, "end", "--point", point, "--unavailable", "test outage")

    def test_preflight_and_each_dispatch_need_their_own_decision(self):
        self.start()
        run("classify", self.dir, "--files", "a.py")
        self.adhd_facts(known_root_cause=True)
        code, out, _ = self.s3("preflight", self.dir)
        self.assertEqual(code, 2)
        self.assertIn("no `cf.py index` decision", out)
        self.assertEqual(self.index("lead")[0], 0)
        self.assertEqual(self.s3("preflight", self.dir)[0], 0)
        self.assertEqual(self.packet(planner="skipped")[0], 0)
        code, out, _ = self.s3("resolve", self.dir, "--role", "worker")
        self.assertEqual(code, 2)
        self.assertIn("no Codebase Memory decision for worker-a1", out)
        self.assertEqual(self.index("worker-a1", ok=False)[0], 2)  # first failure: retry once
        self.assertEqual(self.index("worker-a1", ok=False)[0], 0)  # second failure: recorded fallback
        self.assertEqual(self.s3("resolve", self.dir, "--role", "worker")[0], 0)
        b = jload(self.dir / "bundle-worker-a1.json")
        self.assertEqual(b["retrieval"]["mode"], "fallback")
        code, out, _ = self.s3("resolve", self.dir, "--role", "verifier")
        self.assertIn("no Codebase Memory decision for verifier-a1", out)
        self.assertEqual(self.index("verifier-a1")[0], 0)
        self.assertEqual(self.s3("resolve", self.dir, "--role", "verifier")[0], 0)
        self.assertEqual(jload(self.dir / "bundle-verifier-a1.json")["retrieval"]["mode"], "mcp")
        rows = cf.capability_report(self.dir, 1)["roles"]["worker"]["rows"]
        cm = next(r for r in rows if r["capability"] == "codebase-memory")
        self.assertEqual(cm["observed"]["state"], "fallback")


class WriteScope(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.repo = new_repo(self.tmp / "repo")
        (self.repo / "owner.txt").write_text("owner edit in progress\n", encoding="utf-8")  # dirty before the run
        self.d = self.tmp / "run"
        self.d.mkdir()
        jdump(self.d / "start-snapshot.json", cf.start_snapshot(self.repo))

    def scope(self, *writes):
        return cf.scope_errors(self.d, {"writes": list(writes)}, cwd=self.repo)

    def test_w01_to_w04_out_of_scope_add_edit_delete_rename_are_rejected(self):
        cases = {
            "W-01 add": (lambda: (self.repo / "new.rs").write_text("x\n", encoding="utf-8"), ["new.rs"]),
            "W-02 edit": (lambda: (self.repo / "main.go").write_text("package x\n", encoding="utf-8"), ["main.go"]),
            "W-03 delete": (lambda: (self.repo / "a.py").unlink(), ["a.py"]),
            "W-04 rename": (lambda: git(self.repo, "mv", "a.py", "b.py"), ["a.py", "b.py"]),
        }
        for name, (change, paths) in cases.items():
            with self.subTest(name):
                change()
                errors, outside = self.scope("other.py")
                self.assertEqual(outside, paths)
                self.assertTrue(errors)
                self.assertEqual(self.scope(*paths, "other.py"), ([], []))  # in scope: passes
                if name == "W-04 rename":
                    self.assertEqual(self.scope("b.py")[1], ["a.py"])  # both sides of a rename must be declared
                git(self.repo, "reset", "-q", "--hard")
                git(self.repo, "clean", "-qfd", "-e", "owner.txt")

    def test_w05_owner_dirty_file_is_not_blamed_but_a_new_edit_to_it_is(self):
        self.assertEqual(self.scope(), ([], []))
        (self.repo / "owner.txt").write_text("worker touched it\n", encoding="utf-8")
        self.assertEqual(self.scope()[1], ["owner.txt"])

    def test_w07_missing_or_malformed_snapshot_blocks(self):
        for bad in (None, {"schema": "cf-start-snapshot-2", "root": str(self.tmp), "files": {}, "ignored": []}, {"x": 1}):
            with self.subTest(bad=bad):
                f = self.d / "start-snapshot.json"
                f.unlink(missing_ok=True)
                if bad is not None:
                    jdump(f, bad)
                errors, _ = self.scope("a.py")
                self.assertIn("start-snapshot.json is missing, malformed or for another repository root", errors[0])

    def test_w08_traversal_and_absolute_writes_are_rejected(self):
        packet = {**{f: [] for f in ("instructions", "files", "constraints", "tests", "decisions")}, "task_id": "T", "attempt": 1,
                  "objective": "o", "context": "c", "criteria": [{"id": "AC1", "text": "t"}], "expected_output": "e",
                  "worker": {"model": "sonnet", "effort": "medium", "reason": "r"}}
        for w in ("../x.py", "/etc/passwd", "C:/x.py", "a/./b.py", "dir/"):
            with self.subTest(w=w):
                errors = cf.check_packet({**packet, "writes": [w]})
                self.assertTrue(any(e.startswith("writes:") for e in errors), errors)
        self.assertIn("missing field: writes", cf.check_packet(packet))

    def test_w09_declared_write_through_a_symlink_out_of_the_repo_is_rejected(self):
        outside = self.tmp / "outside"
        outside.mkdir()
        try:
            os.symlink(outside, self.repo / "link", target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("symlinks not available")
        errors, _ = self.scope("link/x.py", "link")
        self.assertIn("resolves outside the repository", " ".join(errors))

    def test_rejection_reverts_nothing(self):
        (self.repo / "main.go").write_text("package worker\n", encoding="utf-8")
        self.scope()
        self.assertEqual((self.repo / "main.go").read_text(encoding="utf-8"), "package worker\n")
        self.assertEqual((self.repo / "owner.txt").read_text(encoding="utf-8"), "owner edit in progress\n")


class WriteScopeGate(Flow):
    """W-06 through `cf.py next`: the actual diff wins over the Worker's changed_files."""

    def test_w06_lying_changed_files_cannot_hide_an_edit(self):
        repo = new_repo(self.tmp / "repo")
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(repo)
        self.start()
        jdump(self.dir / "draft.json", self.draft())
        self.assertEqual(run("packet", self.dir / "draft.json", "--task-id", "T1", "--dir", self.dir, "--planner", "skipped")[0], 0)
        (repo / "a.py").write_text("A = 2\n", encoding="utf-8")
        (repo / "main.go").write_text("package sneaky\n", encoding="utf-8")
        self.report(1, changed_files=["a.py"])
        act = self.next()
        self.assertEqual(act["action"], "scope_violation")
        self.assertEqual(act["paths"], ["main.go"])
        self.assertNotEqual(run("check", self.dir)[0], 0)
        git(repo, "checkout", "--", "main.go")  # the owner restores it; nothing was reverted for them
        self.assertEqual(self.next()["action"], "run_check")


def jload_out(res):
    code, out, err = res
    assert code == 0, err
    return json.loads(out)


if __name__ == "__main__":
    unittest.main()


class PonytailPin(unittest.TestCase):
    """Step 4: the skill pin ignores CRLF vs LF only; any other change is still drift."""
    BODY = "---\nname: ponytail\ndescription: lazy senior dev\n---\nWork at level ultra.\n"

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "SKILL.md"
        self.cap = dict(cf.cfcaps.by_id(cf.cfcaps.load_registry(), "ponytail-ultra"),
                        location={"kind": "file", "path": str(self.path), "name": "ponytail"},
                        pinned_sha256=cf.cfcaps.skill_sha(self.BODY.encode("utf-8")))

    def state(self, data: bytes):
        self.path.write_bytes(data)
        return cf.cfcaps.check_skill(self.cap, Path(self.path.parent))["state"]

    def test_r07_lf_and_crlf_copies_have_the_same_pin_result(self):
        self.assertEqual(self.state(self.BODY.encode("utf-8")), "resolved")
        self.assertEqual(self.state(self.BODY.replace("\n", "\r\n").encode("utf-8")), "resolved")

    def test_r08_real_content_drift_still_blocks(self):
        for changed in (self.BODY.replace("ultra", "lite"), self.BODY + "\n", self.BODY.replace("\n", "\r"),
                        self.BODY.replace("\n", "\r\n").replace("ultra", "full")):
            self.assertIn(self.state(changed.encode("utf-8")), ("drifted", "malformed"), repr(changed))  # both block

    def test_r09_ponytail_is_mandatory_for_every_coding_worker(self):
        cap = cf.cfcaps.by_id(cf.cfcaps.load_registry(), "ponytail-ultra")
        self.assertTrue(cap["mandatory"])
        self.assertEqual((cap["roles"], set(cap["categories"])), (["worker"], {"backend", "frontend", "fullstack", "infrastructure"}))
        self.path.unlink(missing_ok=True)
        self.assertEqual(cf.cfcaps.check_skill(self.cap, Path(self.path.parent))["state"], "missing")
        # a missing mandatory skill blocks `resolve` for the Worker: test_flow_capabilities BundleTests.test_missing_skill_file
