"""The medium and small faults from the council review of Dec 30 2026: each test failed before its fix."""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import unittest
from unittest import mock

from helpers import ADD, CRITERIA, FIXED, PY, SRC, WRONG, RepoCase

from councilflow import cache, cli, installer, skills as sk
from councilflow.adapters.claude_code import ClaudeCode
from councilflow.adapters.codex import Codex
from councilflow.state import dumps

ROOT = SRC.parent
PLAN = {"schema": "cf3-plan-1", "attempt": 1, "summary": "s", "risks": [], "issues": [], "findings": []}


def t(name: str) -> str:
    return (SRC / "councilflow/templates" / name).read_text(encoding="utf-8")


def criteria_skill() -> str:
    return (SRC / "councilflow/builtin_skills/cf-criteria-discipline/SKILL.md").read_text(encoding="utf-8")


class RequiredToolsStayRequired(RepoCase):
    def profile(self, worker: dict):
        p = sk.repo_profile_path(self.repo)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(dumps({"schema": sk.PROFILE_SCHEMA, "roles": {"worker": worker}}))

    def paused_start(self):
        code, out = self.cf("start", "--task", "t", "--criteria", self.jfile("c.json", CRITERIA))
        self.assertEqual(code, 3, out)
        self.d = Path(out["run"])

    def test_retry_without_installing_the_tool_stays_paused(self):
        self.profile({"tools": [{"id": "no-such-cli-xyz", "required": True}]})
        self.paused_start()
        self.refused("resume", self.d, "--decision", "retry", contains="no-such-cli-xyz")
        self.assertEqual(self.run_json()["status"], "PAUSED")
        self.ok("resume", self.d, "--decision", "skip", "--override")
        self.assertEqual(self.run_json()["overrides"][0]["item"], "no-such-cli-xyz")

    def test_a_skill_installed_while_paused_is_found_and_delivered(self):
        self.profile({"skills": [{"id": "careful", "required": True}]})
        self.paused_start()
        self.refused("resume", self.d, "--decision", "retry", contains="careful")
        md = self.home / ".claude/skills/careful/SKILL.md"
        md.parent.mkdir(parents=True)
        md.write_text("---\nname: careful\ndescription: c\n---\nx\n", encoding="utf-8")
        self.ok("resume", self.d, "--decision", "retry")
        self.packet()
        p = json.loads((self.d / "lead/PACKET-1.json").read_text(encoding="utf-8"))
        self.assertEqual([(s["id"], s["path"]) for s in p["required_skills"]], [("careful", str(md))])


class CommandsAndShells(RepoCase):
    def test_the_lead_is_told_the_folder_and_the_shell(self):
        for text in (t("lead.SKILL.md"), criteria_skill()):
            self.assertIn("repository root", text)
            self.assertIn("cmd.exe", text)
            self.assertIn("/bin/sh", text)

    def test_a_pipe_that_hides_the_exit_code_is_pointed_out(self):
        for cmd, hides in (("npm test | tail", True), ("npm test || exit 1", False), ("grep 'a|b' x", False), ('grep "a|b" x', False),
                           ("a && b | c", True)):
            with self.subTest(cmd):
                out = self.ok("start", "--task", "t", "--criteria", self.jfile("c.json", [dict(ADD, command=cmd)]))
                self.assertEqual("AC1" in " ".join(out.get("warnings", [])), hides, out)
        self.assertIn("pipe", criteria_skill())
        self.assertIn("pipe", t("verifier.md"))


class WhatTheRolesAreTold(RepoCase):
    def test_the_verifier_gets_the_criteria_of_its_slice(self):
        self.start()
        self.ok("save-json", self.d, "--kind", "slices", "--from", self.jfile("s.json", {
            "schema": "cf3-slices-1", "attempt": 1, "slices": [
                {"slice_id": "s1", "goal": "sum", "writes": ["calc.py"], "criteria": ["AC1"]},
                {"slice_id": "s2", "goal": "rest", "writes": ["more.py"], "criteria": ["AC2"]}]}))
        self.packet(planner="used")
        self.write("calc.py", FIXED)
        self.report()
        self.ok("check", self.d)
        out = self.ok("dispatch", self.d)
        disp = json.loads((self.d / "cf/DISPATCH-1.json").read_text(encoding="utf-8"))
        self.assertEqual((disp["judge"], disp["slice"]), (["AC1"], "s1"))
        self.assertEqual(out["judge"], ["AC1"])
        self.assertIn("`judge`", t("verifier.md"))

    def test_the_worker_is_told_where_things_are_and_the_blocker_shape(self):
        w = t("worker.md")
        self.assertIn("baseline.json", w)
        self.assertIn("prior_failure", w)
        self.assertIn('{"kind": "tool_unavailable|wrong_criteria|scope|other", "detail": "..."}', w)

    def test_a_refused_judgement_is_not_passed_on(self):
        self.assertIn("judgement", t("lead.SKILL.md"))

    def test_helper_files_stay_out_of_the_repository(self):
        files, _ = ClaudeCode().files(self.home, "user", {}, self.repo)
        for name in ("councilflow", "cf-exec"):
            self.assertIn("Never create helper files inside the repository",
                          files[self.home / ".claude/skills" / name / "SKILL.md"])

    def test_exec_mode_asks_about_files_it_does_not_recognise(self):
        e = t("exec.SKILL.md")
        self.assertIn("a changed file that no packet lists", e)
        self.assertNotIn("The only exceptions are a tool pause (exit 3) and the attempt limit", e)

    def test_a_scope_problem_does_not_tell_the_lead_to_delete_the_persons_file(self):
        self.start()
        self.packet()
        self.write("calc.py", FIXED)
        self.write("ideas.txt", "mine\n")
        self.report()
        self.assertIn("ask the Owner", self.ok("check", self.d)["next_action"])

    def test_the_planner_returns_slices_on_their_own(self):
        self.assertIn("two JSON objects", t("planner.md"))

    def test_the_way_back_to_a_lost_nonce_is_named(self):
        self.start()
        self.to_dispatch()
        text = self.ok("next", self.d)["next_action"]
        self.assertIn("nonce is lost", text)
        self.ok("check", self.d)
        self.ok("dispatch", self.d)
        self.assertEqual(self.save_verdict(self.verdict_obj())[0], 0)


class NothingIsDroppedSilently(RepoCase):
    def test_slices_inside_a_plan_are_refused(self):
        self.start()
        inner = [{"slice_id": "s1", "goal": "g", "writes": ["calc.py"], "criteria": ["AC1"]}]
        for bad in (dict(PLAN, slices=inner), dict(PLAN, packet_draft={"slices": inner})):
            self.refused("save-json", self.d, "--kind", "plan", "--from", self.jfile("p.json", bad), contains="--kind slices")
        self.ok("save-json", self.d, "--kind", "plan", "--from", self.jfile("p.json", PLAN))

    def test_an_open_run_is_mentioned_at_the_next_start(self):
        self.start()
        first = self.d.name
        self.packet()
        self.write("calc.py", "half")
        out = self.ok("start", "--task", "another", "--criteria", self.jfile("c.json", CRITERIA))
        self.assertIn(first[:3], " ".join(out["warnings"]))
        self.ok("end", self.d, "--outcome", "abandoned")
        self.ok("end", out["run"], "--outcome", "abandoned")
        self.assertNotIn("warnings", self.ok("start", "--task", "third", "--criteria", self.jfile("c.json", CRITERIA)))

    def test_a_second_packet_cannot_forget_what_the_first_attempt_changed(self):
        self.start()
        self.packet(writes=("calc.py", "extra.py"))
        self.write("calc.py", WRONG)
        self.write("extra.py", "x = 1\n")
        self.report()
        self.ok("check", self.d)
        self.ok("dispatch", self.d)
        self.save_verdict(self.verdict_obj(outcome="FAIL"))
        self.assertIn("extra.py", self.ok("retry", self.d)["next_action"])
        self.refused("packet", self.d, "--from", self.jfile("p.json", self.packet_obj(2)), contains="extra.py")
        self.packet(2, writes=("calc.py", "extra.py"))

    def test_a_reset_retry_has_nothing_to_carry_over(self):
        self.start()
        self.packet(writes=("calc.py", "extra.py"))
        self.write("extra.py", "x = 1\n")
        self.report()
        self.ok("check", self.d)
        self.ok("dispatch", self.d)
        self.save_verdict(self.verdict_obj(outcome="FAIL"))
        self.ok("retry", self.d, "--reset")
        self.packet(2)


class FindingsCache(RepoCase):
    def cache_file(self, name) -> Path:
        p = self.repo / ".councilflow/cache" / name
        p.parent.mkdir(parents=True, exist_ok=True)
        return p

    def test_a_note_from_the_lead_survives(self):
        self.start()
        self.cache_file("lead-notes.md").write_text("- run the tests with -B\n", encoding="utf-8")
        self.packet()
        self.write("calc.py", FIXED)
        self.report(findings=[{"path": "calc.py", "note": "the sum"}])
        text = self.cache_file("findings.md").read_text(encoding="utf-8")
        self.assertIn("run the tests with -B", text)
        self.assertIn("the sum", text)
        for name in ("lead.SKILL.md", "exec.SKILL.md", "think.SKILL.md"):
            self.assertIn("lead-notes.md", t(name))

    def test_a_broken_cache_file_never_stops_a_run(self):
        for bad in ({"entries": ["a note"]}, {"entries": [{"note": "no path"}]}, {"entries": {"a": 1}}, [], {"entries": [
                {"path": "calc.py", "note": "ok"}]}):
            with self.subTest(str(bad)):
                self.cache_file("findings.json").write_text(json.dumps(bad), encoding="utf-8")
                self.start()
                self.packet()
                self.report(findings=[{"path": "calc.py", "note": "new"}])
                self.ok("end", self.d, "--outcome", "abandoned")
                self.assertIn("new", self.cache_file("findings.md").read_text(encoding="utf-8"))

    def test_the_text_the_roles_read_stays_short(self):
        cache.record(self.repo, "worker", "001_x", [{"path": f"f{i}.py", "note": f"n{i} " + "x" * 200} for i in range(400)])
        cache.render(self.repo)
        text = self.cache_file("findings.md").read_text(encoding="utf-8")
        self.assertLess(len(text), 21_000)
        self.assertIn("n399", text)  # the newest are the ones kept
        self.assertIn("older notes", text)


class NestedRepositories(RepoCase):
    def nested(self, name="vendor/tool") -> Path:
        p = self.repo / name
        p.mkdir(parents=True)
        run = lambda *a: subprocess.run(["git", "-C", str(p), *a], check=True, capture_output=True)  # noqa: E731
        run("init", "-q")
        run("config", "user.email", "t@example.invalid")
        run("config", "user.name", "t")
        (p / "lib.py").write_text("x = 1\n", encoding="utf-8")
        run("add", "-A")
        run("commit", "-q", "-m", "tool")
        return p

    def test_a_change_inside_one_is_seen(self):
        p = self.nested()
        self.start()
        self.packet()
        self.write("calc.py", FIXED)
        (p / "lib.py").write_text("x = 2\n", encoding="utf-8")
        (p / "new.py").write_text("y = 1\n", encoding="utf-8")
        self.report()
        found = " ".join(self.ok("check", self.d)["scope_problems"])
        self.assertIn("vendor/tool/lib.py", found)
        self.assertIn("vendor/tool/new.py", found)

    def test_one_that_does_not_change_is_no_problem(self):
        p = self.nested()
        (p / "lib.py").write_text("x = 5  # the person's own edit\n", encoding="utf-8")
        self.start()
        self.packet()
        self.write("calc.py", FIXED)
        self.report()
        self.assertEqual(self.ok("check", self.d)["scope_problems"], [])

    def test_a_packet_cannot_list_a_file_inside_one(self):
        self.nested()
        self.start()
        self.refused("packet", self.d, "--from", self.jfile("p.json", self.packet_obj(writes=["vendor/tool/lib.py"])),
                     contains="own git repository")

    def test_a_commit_inside_one_is_seen(self):
        p = self.nested()
        self.start()
        self.packet()
        self.write("calc.py", FIXED)
        (p / "lib.py").write_text("x = 2\n", encoding="utf-8")
        subprocess.run(["git", "-C", str(p), "commit", "-qam", "hidden"], check=True, capture_output=True)
        self.report()
        self.assertIn("vendor/tool", " ".join(self.ok("check", self.d)["scope_problems"]))

    def test_a_reset_and_a_probe_never_touch_one(self):
        p = self.nested()
        self.start([ADD], "--mutation-probe", "on")
        self.packet()
        self.write("calc.py", FIXED)
        (p / "lib.py").write_text("x = 2\n", encoding="utf-8")
        self.report()
        self.ok("check", self.d)
        self.ok("mutate", self.d)
        out = self.ok("end", self.d, "--outcome", "escalated", "--reset")
        self.assertIn("vendor/tool/lib.py", out["reset"]["left_alone"])
        self.assertEqual((p / "lib.py").read_text(encoding="utf-8"), "x = 2\n")

    def test_another_working_copy_of_the_same_repository_is_left_out(self):
        self.git("worktree", "add", "-q", "-b", "side", ".claude/worktrees/side")
        self.start()
        self.packet()
        self.write("calc.py", FIXED)
        (self.repo / ".claude/worktrees/side/calc.py").write_text("other work\n", encoding="utf-8")
        self.report()
        self.assertEqual(self.ok("check", self.d)["scope_problems"], [])


class InstallingAgain(RepoCase):
    def init(self, *args, **kw):
        return self.ok("init", "--non-interactive", "--yes", "--host", "claude-code", *args)

    def prof(self) -> dict:
        return json.loads(sk.global_profile_path().read_text(encoding="utf-8"))

    def mine(self):
        self.init()
        p = self.prof()
        p.update(profile="strict", stack={"require": ["ponytail"], "launcher": "x.cmd"}, skill_verification="verifier")
        p["roles"]["worker"]["skills"] = [{"id": "mine", "required": True}, "also-mine"]
        p["roles"]["verifier"]["exclude"] = ["noisy"]
        sk.global_profile_path().write_bytes(dumps(p))
        return p

    def test_it_keeps_what_the_person_set(self):
        old = self.mine()
        self.init()
        new = self.prof()
        for k in ("profile", "stack", "skill_verification"):
            self.assertEqual(new[k], old[k], k)
        self.assertEqual([(s["id"], s["required"]) for s in new["roles"]["worker"]["skills"]], [("mine", True), ("also-mine", False)])
        self.assertEqual(new["roles"]["verifier"]["exclude"], ["noisy"])

    def test_a_flag_still_wins_and_what_goes_is_named(self):
        self.mine()
        out = self.init("--preset", "empty", "--strictness", "minimal")
        new = self.prof()
        self.assertEqual(new["profile"], "minimal")
        self.assertEqual([s["id"] for s in new["roles"]["worker"]["skills"]], ["mine"])  # required stays
        self.assertIn("also-mine", " ".join(n for n in out["added"] if n.startswith("dropped")))
        self.assertEqual(new["stack"]["require"], ["ponytail"])

    def test_every_run_keeps_its_own_backup(self):
        first = self.mine()
        self.init("--strictness", "minimal")
        self.init("--strictness", "standard")
        kept = [json.loads(p.read_text(encoding="utf-8"))["profile"]
                for p in sorted(sk.global_profile_path().parent.glob("skills-profile.json.bak*"))]
        self.assertIn(first["profile"], kept)
        self.assertIn("minimal", kept)

    def test_repo_scope_says_what_is_still_shared(self):
        out = self.init("--scope", "repo")
        self.assertIn("every repository", " ".join(out["added"]))


class PluginLayout(RepoCase):
    def test_init_and_doctor_work_and_find_their_own_folder(self):
        target = self.tmp / "plugin"
        with mock.patch.object(ClaudeCode, "detect", return_value=True):
            out = self.ok("init", "--non-interactive", "--host", "claude-code", "--layout", "plugin", "--target", target)
            self.assertTrue(out["doctor"]["healthy"], out["doctor"])
            self.ok("doctor", "--layout", "plugin", "--target", target)
            with mock.patch.dict(os.environ, {"CF_MANIFEST": str(target / ".councilflow-install.json")}):
                self.ok("doctor")

    def test_a_host_without_that_layout_is_refused_before_anything_is_written(self):
        self.refused("init", "--non-interactive", "--host", "codex", "--layout", "plugin", "--target", self.tmp / "x",
                     contains="codex")
        self.assertFalse(sk.global_profile_path().exists())

    def test_a_found_host_without_that_layout_is_left_out(self):
        with mock.patch.object(ClaudeCode, "detect", return_value=True), mock.patch.object(Codex, "detect", return_value=True):
            out = self.ok("init", "--non-interactive", "--layout", "plugin", "--target", self.tmp / "x")
        self.assertEqual(list(out["hosts"]), ["claude-code"])


class DoctorSeesOldPrompts(RepoCase):
    def test_prompts_from_an_older_version_are_reported(self):
        with mock.patch.object(ClaudeCode, "detect", return_value=True):
            self.ok("adapter", "install", "--host", "claude-code", "--target", self.home)
            self.assertTrue(installer.doctor(self.repo)["healthy"])
            m = self.home / ".councilflow/installed-claude-code.json"
            obj = json.loads(m.read_text(encoding="utf-8"))
            obj["source"] = "an older one"
            m.write_text(json.dumps(obj), encoding="utf-8")
            d = installer.doctor(self.repo)
        self.assertFalse(d["healthy"])
        self.assertIn("cf adapter install --host claude-code", " ".join(d["problems"]))


@unittest.skipIf(os.name == "nt", "Windows has no executable bit")
class ScriptsInTheProbe(RepoCase):
    def test_a_script_keeps_its_executable_bit(self):
        self.write("test.sh", f"#!/bin/sh\nexec {PY} -c 'import calc, sys; sys.exit(0 if calc.add(2, 2) == 4 else 1)'\n")
        (self.repo / "test.sh").chmod(0o755)
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "script")
        crit = [dict(ADD, command="./test.sh")]
        self.start(crit, "--mutation-probe", "on")
        self.packet()
        self.write("calc.py", FIXED)
        self.report()
        self.ok("check", self.d)
        self.assertEqual(self.ok("mutate", self.d)["not_discriminating"], [])

    def test_a_deleted_script_comes_back_executable(self):
        self.write("test.sh", "#!/bin/sh\nexit 1\n")
        (self.repo / "test.sh").chmod(0o755)
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "script")
        self.start([dict(ADD, command="test ! -e test.sh || ./test.sh || exit 7")], "--mutation-probe", "on")
        self.packet(writes=("test.sh",))
        (self.repo / "test.sh").unlink()
        self.report(changed=["test.sh"])
        self.ok("check", self.d)
        self.ok("mutate", self.d)
        row = json.loads((self.d / "cf/MUTATION-1.json").read_text(encoding="utf-8"))["criteria"][0]
        self.assertNotIn("ermission denied", row["reverted_output_tail"])


class StepsThatWork(RepoCase):
    def test_skip_is_offered_only_when_there_is_something_to_skip(self):
        self.start()
        self.ok("pause", self.d, "--reason", "the MCP stopped")
        text = self.ok("next", self.d)["next_action"]
        self.assertNotIn("skip", text)
        self.ok("resume", self.d, "--decision", "retry")
        self.ok("pause", self.d, "--reason", "x", "--item", "headroom")
        self.assertIn("retry|skip|abort", self.ok("next", self.d)["next_action"])

    def test_the_flags_a_resume_needs_are_named(self):
        self.start(CRITERIA, "--max-attempts", "1")
        self.packet(steps=[{"id": "S1", "text": "send", "side_effect": True}])
        self.ok("pause", self.d, "--reason", "died", "--interrupted", "worker")
        text = self.ok("next", self.d)["next_action"]
        self.assertIn("--extra-attempt", text)
        self.assertIn("--side-effects", text)

    def test_reset_is_not_offered_after_a_slice_has_passed(self):
        run = {"status": "PAUSED", "state": "PAUSED", "active_slice": 1, "attempt": 2, "max_attempts": 3, "slice_base": 2,
               "pause": {"reason": "x", "interrupted": {"role": "worker"}}}
        self.assertNotIn("--reset", cli.next_action(run))


class EvidenceReferences(RepoCase):
    def test_a_line_number_after_an_existing_file_is_accepted(self):
        self.start()
        self.to_dispatch()
        v = self.verdict_obj()
        v["command_meaningfulness"][0]["evidence_refs"] = ["calc.py:2", "calc.py:1-2"]
        self.assertEqual(self.save_verdict(v)[0], 0)

    def test_a_line_number_after_a_missing_file_is_not(self):
        self.start()
        self.to_dispatch()
        v = self.verdict_obj()
        v["command_meaningfulness"][0]["evidence_refs"] = ["gone.py:2"]
        self.assertEqual(self.save_verdict(v)[0], 1)


class ToldEarly(RepoCase):
    def test_preflight_refuses_what_start_would_refuse(self):
        self.write(".gitmodules", "")
        code, out = self.cf("preflight")
        self.assertEqual(code, 2, out)
        self.assertIn("submodules", out["error"])
        self.assertIn("`cf preflight`", t("lead.SKILL.md"))
        self.assertIn("`cf preflight`", t("think.SKILL.md"))

    def test_the_readme_names_the_limits_and_the_cost(self):
        r = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn("submodules", r)
        self.assertIn("one-line fix", r)
        self.assertIn("one-line fix", t("lead.SKILL.md"))


if __name__ == "__main__":
    unittest.main()
