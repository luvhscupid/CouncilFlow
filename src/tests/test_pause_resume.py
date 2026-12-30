"""M3 acceptance: PAUSED, cf pause/resume/preflight, the recovery contract and checkpoint.md (invariants 7–9, 11, 11d)."""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import time
from unittest import mock

from helpers import BUGGY, CRITERIA, FIXED, SRC, WRONG, RepoCase

from councilflow import cli
from councilflow.snapshot import _entries_bytes, index_entries
from councilflow.state import sha

FROZEN = ("run.json", "ledger.jsonl", "checkpoint.md")


class PauseResumeTests(RepoCase):
    def evidence(self) -> dict:
        """Every run file except the ones a transition rewrites, by hash."""
        return {str(p.relative_to(self.d)): sha(p.read_bytes()) for p in sorted(self.d.rglob("*"))
                if p.is_file() and p.name not in FROZEN and p.name != ".lock"}

    def index_sha(self) -> str:
        return sha(_entries_bytes(index_entries(self.repo)))

    def snapshot(self) -> dict:
        return json.loads((self.d / "cf/START-SNAPSHOT.json").read_text(encoding="utf-8"))

    # ---- invariant 7 ----
    def test_pause_preserves_attempt_packet_and_evidence(self):
        self.start()
        self.packet()
        self.write("calc.py", FIXED)
        self.report()
        before = self.evidence()
        out = self.ok("pause", self.d, "--reason", "codanna MCP stopped", "--item", "codanna",
                      "--offer", "restart the MCP server")
        self.assertEqual(out["status"], "PAUSED")
        self.assertEqual(self.evidence(), before)
        code, out = self.cf("check", self.d)
        self.assertEqual((code, out.get("paused")), (3, True))
        nxt = self.ok("next", self.d)
        self.assertIn("cf resume", nxt["next_action"])
        self.assertIn("cf resume", (self.d / "checkpoint.md").read_text(encoding="utf-8"))
        out = self.ok("resume", self.d, "--decision", "retry")
        self.assertEqual((out["state"], out["attempt"]), ("CHECK", 1))  # a completed report is never re-run
        self.assertEqual(self.evidence(), before)
        self.ok("check", self.d)
        self.ok("dispatch", self.d)
        self.assertEqual(self.save_verdict(self.verdict_obj())[0], 0)
        self.ok("end", self.d, "--outcome", "verified")

    def test_interrupted_flag_needs_the_role_in_flight(self):
        self.start()
        self.packet()
        self.write("calc.py", FIXED)
        self.report()
        self.refused("pause", self.d, "--reason", "x", "--interrupted", "worker", contains="needs the run in DISPATCH_WORKER")

    # ---- invariant 7b ----
    def test_skip_required_needs_override_and_waives_only_that_item(self):
        self.start()
        skills_before = (self.d / "cf/SKILLS-SNAPSHOT.json").read_bytes()
        with mock.patch.object(cli, "item_required", return_value=True):
            self.ok("pause", self.d, "--reason", "browser MCP missing", "--item", "browser")
        self.refused("resume", self.d, "--decision", "skip", contains="--override")
        self.refused("resume", self.d, "--decision", "retry", "--override", contains="only with --decision skip")
        self.ok("resume", self.d, "--decision", "skip", "--override")
        run = self.run_json()
        self.assertEqual([(o["item"], o["status"]) for o in run["overrides"]], [("browser", "skipped_with_owner_override")])
        self.assertEqual((self.d / "cf/SKILLS-SNAPSHOT.json").read_bytes(), skills_before)
        self.to_dispatch()
        # core integrity is never waived: a FAIL verdict still blocks verified
        self.assertEqual(self.save_verdict(self.verdict_obj(outcome="FAIL"))[0], 0)
        self.refused("end", self.d, "--outcome", "verified", contains="needs a PASS verdict")
        self.assertIn("Degraded guarantees: browser", self.ok("status", self.d)["summary"])

    def test_skip_optional_item_is_a_gap(self):
        self.start()
        self.ok("pause", self.d, "--reason", "headroom down", "--item", "headroom")
        self.ok("resume", self.d, "--decision", "skip")
        self.assertEqual([g["item"] for g in self.run_json()["gaps"]], ["headroom"])
        self.assertEqual(self.run_json()["overrides"], [])

    # ---- invariant 8 + M3 acceptance: interrupted Worker with 3 half-edited files ----
    def _three_half_edits(self):
        self.write("a.py", "A = 1\n")
        self.write("notes.txt", "committed\n")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "more")
        self.write("notes.txt", "owner's own uncommitted work\n")  # already dirty at start
        self.start()
        plan = {"schema": "cf3-plan-1", "attempt": 1, "summary": "edit three files", "risks": [], "issues": [], "findings": []}
        self.ok("save-json", self.d, "--kind", "plan", "--from", self.jfile("plan.json", plan))
        self.packet(writes=("calc.py", "a.py", "new.py", "notes.txt"), planner="used")
        self.write("calc.py", "def add(a, b):\n    return a +")  # half-written
        self.write("a.py", "A = 2\n")
        self.git("add", "a.py")  # and staged
        self.write("new.py", "x = 1\n")
        self.write("notes.txt", "owner's own uncommitted work\nplus a Worker line\n")
        self.ok("pause", self.d, "--reason", "Worker session died mid-edit", "--interrupted", "worker")

    def test_interrupted_worker_gets_fresh_attempt_with_partial_state(self):
        self._three_half_edits()
        out = self.ok("resume", self.d)
        self.assertEqual((out["attempt"], out["state"]), (2, "PLANNING"))
        self.assertEqual(sorted(out["partial_state"]["changed"]), ["a.py", "calc.py", "new.py", "notes.txt"])
        self.assertEqual(self.run_json()["attempts"], [{"n": 1, "result": "interrupted"}])
        p2 = self.jfile("p2.json", self.packet_obj(2, writes=("calc.py", "a.py", "new.py", "notes.txt"), planner="used"))
        # the dead Worker staged a.py, which would block `verified`: said now, before a second Worker is paid
        self.refused("packet", self.d, "--from", p2, contains="git reset")
        self.git("reset", "-q", self.git("rev-parse", "HEAD").strip())
        self.ok("packet", self.d, "--from", p2)
        packet = json.loads((self.d / "lead/PACKET-2.json").read_text(encoding="utf-8"))
        self.assertEqual(packet["partial_state"]["from_attempt"], 1)
        self.assertIsNone(packet["prior_failure"])  # attempt 1 has no verdict, so no failure pointer

    def test_reset_restores_exactly_the_start_content(self):
        self._three_half_edits()
        snap = self.snapshot()
        self.ok("resume", self.d, "--reset")
        self.assertEqual((self.repo / "calc.py").read_text(encoding="utf-8"), BUGGY)
        self.assertEqual((self.repo / "a.py").read_text(encoding="utf-8"), "A = 1\n")
        self.assertFalse((self.repo / "new.py").exists())
        self.assertEqual((self.repo / "notes.txt").read_text(encoding="utf-8"), "owner's own uncommitted work\n")
        self.assertEqual(self.index_sha(), snap["index_entries_sha256"])
        self.assertIsNone(self.run_json()["partial_state"])

    def test_reset_refuses_on_moved_head_and_changes_nothing(self):
        self._three_half_edits()
        self.git("commit", "-q", "-m", "worker committed")
        before = (self.repo / "calc.py").read_bytes()
        self.refused("resume", self.d, "--reset", contains="head_moved")
        self.assertEqual((self.repo / "calc.py").read_bytes(), before)
        self.assertEqual(self.run_json()["status"], "PAUSED")

    def test_interrupted_last_attempt_needs_extra_attempt(self):
        self.start(CRITERIA, "--max-attempts", "1")
        self.packet()
        self.ok("pause", self.d, "--reason", "died", "--interrupted", "worker")
        self.refused("resume", self.d, contains="--extra-attempt")
        out = self.ok("resume", self.d, "--extra-attempt")
        self.assertEqual(out["attempt"], 2)
        self.assertEqual(self.run_json()["max_attempts"], 2)

    # ---- invariant 9 ----
    def test_side_effects_must_be_declared_and_unknown_escalates(self):
        self.start()
        self.packet(steps=[{"id": "S1", "text": "run the migration", "side_effect": True}])
        self.ok("pause", self.d, "--reason", "died during migration", "--interrupted", "worker")
        self.refused("resume", self.d, contains="--side-effects")
        out = self.ok("resume", self.d, "--side-effects", "unknown")
        self.assertEqual(out["status"], "ESCALATED")

    def test_side_effects_not_done_continues(self):
        self.start()
        self.packet(steps=[{"id": "S1", "text": "send email", "side_effect": True}])
        self.ok("pause", self.d, "--reason", "died", "--interrupted", "worker")
        self.assertEqual(self.ok("resume", self.d, "--side-effects", "not-done")["attempt"], 2)

    def test_interrupted_verifier_voids_the_nonce(self):
        self.start()
        self.to_dispatch()
        old = self.verdict_obj()
        self.ok("pause", self.d, "--reason", "Verifier crashed", "--interrupted", "verifier")
        self.assertEqual(self.ok("resume", self.d)["state"], "DISPATCH_VERIFIER")
        self.ok("dispatch", self.d)
        self.assertNotEqual(self.nonce(), old["nonce"])
        self.refused("save-json", self.d, "--kind", "verdict", "--from", self.jfile("old.json", old), contains="nonce")
        self.assertEqual(self.save_verdict(self.verdict_obj(), "new.json")[0], 0)
        self.ok("end", self.d, "--outcome", "verified")
        self.assertTrue(list((self.d / "rejected").glob("DISPATCH-1-voided-*.json")))

    def test_abort_abandons(self):
        self.start()
        self.ok("pause", self.d, "--reason", "x")
        self.assertEqual(self.ok("resume", self.d, "--decision", "abort")["status"], "ABANDONED")

    def test_paused_run_cannot_end_verified(self):
        self.start()
        self.ok("pause", self.d, "--reason", "x")
        self.refused("end", self.d, "--outcome", "verified", contains="PAUSED")
        self.assertEqual(self.ok("end", self.d, "--outcome", "escalated")["status"], "ESCALATED")

    # ---- invariant 11d ----
    def test_stage_only_change_detected_and_retry_reset_restores_index(self):
        self.start()
        snap = self.snapshot()
        self.packet()
        self.write("calc.py", WRONG)
        self.git("update-index", "--chmod=+x", "calc.py")  # index-only change
        self.report()
        out = self.ok("check", self.d)
        self.assertTrue(any(p.startswith("index_changed") for p in out["scope_problems"]), out)
        self.ok("dispatch", self.d)
        self.assertEqual(self.save_verdict(self.verdict_obj(outcome="FAIL"))[0], 0)
        self.ok("retry", self.d, "--reset")
        self.assertEqual(self.index_sha(), snap["index_entries_sha256"])
        self.assertEqual((self.repo / "calc.py").read_text(encoding="utf-8"), BUGGY)

    # ---- preflight ----
    def test_start_pauses_when_a_required_item_is_missing(self):
        missing = ([{"item": "rg", "kind": "tool", "why": "CLI not on PATH: rg"}], [])
        with mock.patch.object(cli, "preflight_findings", return_value=missing):
            code, out = self.cf("start", "--task", "t", "--criteria", self.jfile("c.json", CRITERIA))
        self.assertEqual(code, 3, out)
        self.d = Path(out["run"])
        run = self.run_json()
        self.assertEqual((run["status"], run["pause"]["item"], run["pause"]["required"]), ("PAUSED", "rg", True))
        self.assertEqual(self.ok("resume", self.d)["state"], "PLANNING")

    def test_preflight_records_optional_gaps_and_pauses_on_required(self):
        self.start()
        with mock.patch.object(cli, "preflight_findings", return_value=([], [{"item": "h", "kind": "skill", "why": "w"}])):
            self.assertEqual(self.cf("preflight", str(self.d))[0], 0)
        self.assertEqual([g["item"] for g in self.run_json()["gaps"]], ["h"])
        with mock.patch.object(cli, "preflight_findings", return_value=([{"item": "x", "kind": "tool", "why": "w"}], [])):
            self.assertEqual(self.cf("preflight", str(self.d))[0], 3)
        self.assertEqual(self.run_json()["status"], "PAUSED")

    def test_preflight_findings_checks_files_and_path(self):
        skills = {"roles": {"worker": [{"id": "k", "path": str(self.repo / "nope.md"), "required": True}]},
                  "tools": [{"id": "git", "required": True}, {"id": "no-such-cli-xyz", "required": False}]}
        t0 = time.monotonic()
        required, optional = cli.preflight_findings(skills)
        self.assertLess(time.monotonic() - t0, 2)
        self.assertEqual([r["item"] for r in required], ["k"])
        self.assertEqual([o["item"] for o in optional], ["no-such-cli-xyz"])

    # ---- invariant 11 ----
    def test_checkpoint_stays_under_2kb(self):
        self.start()
        for i in range(30):
            self.ok("pause", self.d, "--reason", f"failure {i} " + "x" * 3000, "--offer", "y" * 3000)
            self.ok("resume", self.d)
        self.ok("pause", self.d, "--reason", "z" * 5000)
        self.assertLessEqual(len((self.d / "checkpoint.md").read_bytes()), 2048)
        self.assertLessEqual(len(json.dumps(self.ok("next", self.d)).encode()), 1100)


class ScriptedCrashTests(RepoCase):
    """M3 task 4: FAIL -> tool failure -> pause -> the Lead process dies -> resume in a fresh process -> verified."""

    def sub(self, *args) -> tuple[int, dict]:
        env = dict(os.environ, PYTHONPATH=str(SRC))
        r = subprocess.run([sys.executable, "-m", "councilflow", *map(str, args)], cwd=self.repo, env=env,
                           capture_output=True, text=True)
        return r.returncode, json.loads(r.stdout)

    def test_pause_kill_resume_in_fresh_process(self):
        self.start()
        self.to_dispatch(code=WRONG)
        self.assertEqual(self.save_verdict(self.verdict_obj(outcome="FAIL"))[0], 0)
        self.assertEqual(self.sub("pause", self.d, "--reason", "MCP stopped", "--item", "mcp")[0], 0)
        # a Lead process that dies while holding the run lock
        holder = subprocess.Popen([sys.executable, "-c", (
            "import sys, time; sys.path.insert(0, sys.argv[1]); from councilflow.state import run_lock\n"
            "with run_lock(sys.argv[2]):\n    print('held', flush=True); time.sleep(60)"), str(SRC), str(self.d)],
            stdout=subprocess.PIPE, text=True)
        self.assertEqual(holder.stdout.readline().strip(), "held")
        holder.kill()
        holder.wait()
        holder.stdout.close()
        code, out = self.sub("resume", self.d)
        self.assertEqual(code, 2, out)
        self.assertIn("locked", out["error"])
        code, out = self.sub("resume", self.d, "--break-lock", "--decision", "retry")
        self.assertEqual(code, 0, out)
        self.assertEqual(out["state"], "FAILED")
        self.assertEqual(self.sub("retry", self.d)[1]["attempt"], 2)
        self.to_dispatch(code=FIXED, attempt=2)
        self.assertEqual(self.save_verdict(self.verdict_obj(attempt=2), "v2.json")[0], 0)
        code, out = self.sub("end", self.d, "--outcome", "verified")
        self.assertEqual((code, out["status"]), (0, "VERIFIED"))
        self.assertEqual([a["result"] for a in self.run_json()["attempts"]], ["FAIL", "PASS"])
