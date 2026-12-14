"""M4: cf init (interactive and non-interactive), cf doctor, cf skills, adapter composition, and FINALIZE (OD-1)."""
from __future__ import annotations

import io
import json
from pathlib import Path
import time
from unittest import mock

from helpers import CRITERIA, FIXED, RepoCase

from councilflow import skills as sk
from councilflow.adapters.claude_code import ClaudeCode


class InstallerCase(RepoCase):
    def skill(self, sid, desc="a skill", base=None, sidecar=None):
        d = (base or self.home / ".claude" / "skills") / sid
        d.mkdir(parents=True, exist_ok=True)
        (d / "SKILL.md").write_text(f"---\nname: {sid}\ndescription: {desc}\n---\n# {sid}\n", encoding="utf-8")
        if sidecar:
            (d / "councilflow.json").write_text(json.dumps({"schema": sk.SIDECAR_SCHEMA, **sidecar}), encoding="utf-8")
        return d

    def profile_json(self, scope="global") -> dict:
        p = sk.global_profile_path() if scope == "global" else sk.repo_profile_path(self.repo)
        return json.loads(p.read_text(encoding="utf-8"))


class InitTests(InstallerCase):
    def test_non_interactive_recommended_profile_and_brief(self):
        self.skill("codebase-design")
        self.skill("karpathy-guidelines")
        with mock.patch.object(ClaudeCode, "detect", return_value=True):  # CI runners have no `claude` on PATH
            out = self.ok("init", "--non-interactive", "--yes", "--host", "claude-code", "--work", "backend")
        prof = self.profile_json()
        self.assertEqual([s["id"] for s in prof["roles"]["lead"]["skills"]], ["codebase-design"])
        self.assertEqual([s["id"] for s in prof["roles"]["worker"]["skills"]], ["karpathy-guidelines"])
        skipped = {s["id"] for s in prof["skipped_recommendations"]}
        self.assertEqual(skipped, {"improve-codebase-architecture", "codebase-memory"})
        self.assertIn("not installed", " ".join(out["missing_on_this_host"]))
        self.assertTrue((self.home / ".claude/agents/cf-worker.md").is_file())
        worker = (self.home / ".claude/agents/cf-worker.md").read_text(encoding="utf-8")
        self.assertIn("  - karpathy-guidelines", worker)  # preloaded by the host
        self.assertTrue(out["doctor"]["healthy"], out["doctor"])

    def test_fresh_install_then_run_delivers_skills_with_no_manual_naming(self):
        self.skill("karpathy-guidelines")
        self.ok("init", "--non-interactive", "--yes", "--host", "claude-code", "--work", "backend")
        self.start()
        self.packet()
        p = json.loads((self.d / "lead/PACKET-1.json").read_text(encoding="utf-8"))
        self.assertEqual([s["id"] for s in p["required_skills"]], ["karpathy-guidelines"])

    def test_init_stack_is_opt_in_and_pauses_start_when_missing(self):
        self.ok("init", "--non-interactive", "--yes", "--host", "claude-code", "--stack", "--stack-launcher", "x.cmd")
        self.assertEqual(self.profile_json()["stack"]["require"], ["headroom", "kompress", "serena", "ponytail"])
        missing = [{"item": "serena", "ok": False, "why": "serena CLI not on PATH", "fix": "offer", "offer": "x"}]
        with mock.patch("councilflow.stack.check", return_value=missing):
            code, out = self.cf("start", "--task", "t", "--criteria", self.jfile("c.json", CRITERIA))
        self.assertEqual(code, 3, out)
        self.assertEqual(out["preflight"]["required_missing"][0]["kind"], "stack")

    def test_interactive_interview(self):
        self.skill("karpathy-guidelines")
        answers = "repo\nbackend\nrecommended\nminimal\nrequired\n"
        with mock.patch("sys.stdin", io.StringIO(answers)):
            out = self.ok("init", "--host", "claude-code")
        prof = self.profile_json("repo")
        self.assertEqual(prof["profile"], "minimal")
        self.assertEqual(prof["roles"]["worker"]["skills"], [{"id": "karpathy-guidelines", "required": True}])
        self.assertTrue(out["profile"].endswith("skills-profile.json"))

    def test_existing_profile_needs_yes_and_keeps_a_backup(self):
        self.ok("init", "--non-interactive", "--yes", "--host", "claude-code")
        self.refused("init", "--non-interactive", "--host", "claude-code", contains="--yes")
        self.ok("init", "--non-interactive", "--yes", "--host", "claude-code")
        self.assertTrue(sk.global_profile_path().with_name("skills-profile.json.bak").is_file())

    def test_unknown_host_refused_before_anything_is_written(self):
        self.refused("init", "--non-interactive", "--yes", "--host", "claude-code", "--host", "nope",
                     contains="unknown host 'nope'")
        self.assertFalse(sk.global_profile_path().exists())
        self.assertFalse((sk.home() / ".councilflow/cmd/cf").exists())

    def test_conflict_refused_unless_allowed(self):
        self.skill("karpathy-guidelines", sidecar={"conflicts": ["tdd"]})
        self.skill("tdd")
        self.refused("init", "--non-interactive", "--yes", "--host", "claude-code", "--work", "backend",
                     contains="conflicting")
        out = self.ok("init", "--non-interactive", "--yes", "--host", "claude-code", "--work", "backend",
                      "--allow-conflicts")
        self.assertTrue(out["conflicts_allowed"])

    def test_two_x_preset(self):
        self.ok("init", "--non-interactive", "--yes", "--host", "claude-code", "--preset", "2x")
        prof = self.profile_json()
        self.assertIn("karpathy-guidelines", [s["id"] for s in prof["roles"]["worker"]["skills"]])
        self.assertTrue(all(not s["required"] for r in prof["roles"].values() for s in r.get("skills", [])))
        self.assertTrue(any(c.get("when_category") == "frontend" for c in prof["roles"]["worker"]["conditional"]))


class DoctorSkillsTests(InstallerCase):
    def test_doctor_is_fast_and_reports_missing_required(self):
        p = sk.global_profile_path()
        p.parent.mkdir(parents=True)
        p.write_text(json.dumps({"schema": sk.PROFILE_SCHEMA, "roles": {"worker": {"skills": [
            {"id": "gone", "required": True}]}}}), encoding="utf-8")
        t0 = time.monotonic()
        code, out = self.cf("doctor")
        self.assertLess(time.monotonic() - t0, 2)
        self.assertEqual(code, 2, out)
        self.assertIn("worker: skill gone not found", out["problems"])

    def test_skills_list_and_explain(self):
        self.skill("tdd")
        self.skill("tdd", base=self.repo / ".claude" / "skills")
        p = sk.repo_profile_path(self.repo)
        p.parent.mkdir(parents=True)
        p.write_text(json.dumps({"schema": sk.PROFILE_SCHEMA, "roles": {"worker": {"skills": ["tdd"]}}}), encoding="utf-8")
        out = self.ok("skills", "list")
        self.assertEqual(out["roles"]["worker"][0]["from"], "repo")
        ex = self.ok("skills", "explain", "tdd")
        self.assertEqual(len(ex["locations"]), 2)
        self.assertIn(".claude", ex["loaded_by_host"])
        self.assertEqual(ex["roles"][0]["from"], "repo")


class ImplementationInstallTests(InstallerCase):
    def test_implementation_template_replaces_body_but_keeps_footer(self):
        pkg = self.home / "packs" / "tdd-worker"
        (pkg / "templates").mkdir(parents=True)
        (pkg / "templates/worker.md").write_text("# TDD Worker\nRed first.\n", encoding="utf-8")
        (pkg / "councilflow.json").write_text(json.dumps({"schema": sk.SIDECAR_SCHEMA, "implements": "worker",
                                                          "contract": ">=1,<2"}), encoding="utf-8")
        p = sk.global_profile_path()
        p.parent.mkdir(parents=True)
        p.write_text(json.dumps({"schema": sk.PROFILE_SCHEMA, "roles": {"worker": {
            "implementation": "tdd-worker", "implementation_path": str(pkg)}}}), encoding="utf-8")
        files, manifest = ClaudeCode().files(self.home, "user", {}, self.repo)
        body = files[self.home / ".claude/agents/cf-worker.md"]
        self.assertIn("Red first.", body)
        self.assertIn("Contract (appended by CouncilFlow, not negotiable)", body)

    def test_out_of_date_agent_file_pauses_start(self):
        pkg = self.home / "packs" / "tdd-worker"
        (pkg / "templates").mkdir(parents=True)
        (pkg / "templates/worker.md").write_text("# v1\n", encoding="utf-8")
        (pkg / "councilflow.json").write_text(json.dumps({"schema": sk.SIDECAR_SCHEMA, "implements": "worker",
                                                          "contract": ">=1"}), encoding="utf-8")
        p = sk.global_profile_path()
        p.parent.mkdir(parents=True)
        p.write_text(json.dumps({"schema": sk.PROFILE_SCHEMA, "roles": {"worker": {
            "implementation": "tdd-worker", "implementation_path": str(pkg)}}}), encoding="utf-8")
        ClaudeCode().install(self.home, "user", {}, self.repo)
        manifest = self.home / ".councilflow" / "installed-claude-code.json"
        (pkg / "templates/worker.md").write_text("# v2, changed after install\n", encoding="utf-8")
        with mock.patch.dict("os.environ", {"CF_MANIFEST": str(manifest)}):
            code, out = self.cf("start", "--task", "t", "--criteria", self.jfile("c.json", [
                {"id": "AC1", "text": "x", "command": "git --version"}]))
        self.assertEqual(code, 3, out)
        self.assertIn("out of date", out["preflight"]["required_missing"][0]["why"])


class FinalizeTests(InstallerCase):
    def verified(self):
        self.verified_run()
        self.ok("end", self.d, "--outcome", "verified")

    def test_finalize_saves_review_and_backlog_and_closes(self):
        self.verified()
        self.assertIn("FINALIZE", self.ok("next", self.d)["next_action"])
        self.ok("finalize", self.d, "--begin")
        review = self.tmp / "review.md"
        review.write_text("# Review\nOpen question: split calc?\n", encoding="utf-8")
        backlog = self.tmp / "backlog.md"
        backlog.write_text("- consider a Money type\n", encoding="utf-8")
        out = self.ok("finalize", self.d, "--review", review, "--backlog", backlog, "--reindexed", "done")
        self.assertEqual(out["state"], "CLOSED")
        self.assertTrue((self.d / "lead/ARCH-REVIEW-1.md").is_file())
        self.assertIn("Money type", (self.repo / ".councilflow/lib/backlog.md").read_text(encoding="utf-8"))
        self.assertEqual(self.run_json()["status"], "VERIFIED")

    def test_code_change_during_finalize_is_rejected_and_run_stays_verified(self):
        self.verified()
        self.ok("finalize", self.d, "--begin")
        self.write("calc.py", FIXED + "# tidied by the architecture skill\n")
        code, out = self.cf("finalize", self.d, "--reindexed", "done")
        self.assertEqual(code, 1, out)
        self.assertTrue(out["rejected"])
        run = self.run_json()
        self.assertEqual((run["status"], run["state"]), ("VERIFIED", "VERIFIED"))
        self.assertIn("calc.py", run["warnings"][0])

    def test_unavailable_tools_are_gaps_never_unverify(self):
        self.verified()
        out = self.ok("finalize", self.d, "--reindexed", "unavailable")
        self.assertEqual({g["item"] for g in out["gaps"]}, {"architecture-review", "re-index"})
        self.assertEqual(self.run_json()["status"], "VERIFIED")

    def test_skip_and_not_for_escalated(self):
        self.verified()
        self.assertEqual(self.ok("finalize", self.d, "--skip")["state"], "CLOSED")
        self.refused("finalize", self.d, "--skip", contains="not closed")
