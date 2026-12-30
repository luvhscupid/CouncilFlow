"""The other serious faults from the council review of Dec 30 2026 (4, 6, 7, 8, 9): each test failed before its fix."""
from __future__ import annotations

import json
from pathlib import Path
import re
import unittest
from unittest import mock

from helpers import CRITERIA, FIXED, SRC, WRONG, RepoCase

from councilflow import installer, skills as sk
from councilflow.adapters.claude_code import ClaudeCode
from councilflow.state import dumps

TEMPLATES = SRC / "councilflow/templates"


def text_of(name: str) -> str:
    return (TEMPLATES / name).read_text(encoding="utf-8")


class IgnoredFiles(RepoCase):
    def setUp(self):
        super().setUp()
        self.write(".gitignore", "node_modules/\n.env*\nlib/\n")
        self.git("commit", "-qam", "ignore lib")

    def packet_refused(self, writes, contains):
        self.refused("packet", self.d, "--from", self.jfile("p.json", self.packet_obj(writes=writes)), contains=contains)

    def test_a_listed_file_that_git_ignores_is_refused(self):
        self.write("lib/calc.py", "x = 1\n")
        self.start()
        self.packet_refused(["calc.py", "lib/calc.py"], "lib/calc.py")
        self.packet_refused(["lib/not-there-yet.py"], "git ignores")

    def test_a_tracked_file_in_an_ignored_folder_is_fine(self):
        self.write("lib/kept.py", "x = 1\n")
        self.git("add", "-f", "lib/kept.py")
        self.git("commit", "-q", "-m", "kept")
        self.start()
        self.packet(writes=("calc.py", "lib/kept.py"))

    def test_a_worker_that_ignores_its_own_file_cannot_hide_it(self):
        self.start()
        self.packet(writes=("calc.py", "extra.py", ".gitignore"))
        self.write("calc.py", FIXED)
        self.write("extra.py", "x = 1\n")
        self.write(".gitignore", "node_modules/\n.env*\nlib/\nextra.py\n")
        self.report()
        self.assertIn("extra.py", " ".join(self.ok("check", self.d)["scope_problems"]))
        self.ok("dispatch", self.d)
        self.assertEqual(self.save_verdict(self.verdict_obj())[0], 0)
        self.refused("end", self.d, "--outcome", "verified", contains="git ignores")

    def test_a_packet_that_also_changes_gitignore_may_list_the_file(self):
        self.start()
        self.packet(writes=("calc.py", "lib/new.py", ".gitignore"))
        self.write("calc.py", FIXED)
        self.write("lib/new.py", "x = 1\n")
        self.write(".gitignore", "node_modules/\n.env*\n")
        self.report()
        self.assertEqual(self.ok("check", self.d)["scope_problems"], [])


class CriterionThatPassesAnyway(RepoCase):
    def judged_no(self, outcome="FAIL", attempt=1) -> dict:
        v = self.verdict_obj(attempt, outcome=outcome)
        v["command_meaningfulness"][1].update(would_fail_without_change="no")
        return v

    def test_after_such_a_fail_the_lead_is_told_not_to_retry(self):
        self.start()
        self.to_dispatch()
        self.assertEqual(self.save_verdict(self.judged_no())[0], 0)
        text = self.ok("next", self.d)["next_action"]
        self.assertIn("AC2", text)
        self.assertIn("&&", text)
        self.assertRegex(text, "[Dd]on't retry")
        self.assertNotIn("run `cf retry <run>`,", text)

    def test_an_ordinary_fail_still_goes_to_a_retry(self):
        self.start()
        self.to_dispatch(code=WRONG)
        self.assertEqual(self.save_verdict(self.verdict_obj(outcome="FAIL"))[0], 0)
        self.assertIn("cf retry", self.ok("next", self.d)["next_action"])

    def test_a_refused_pass_cannot_be_turned_into_verified_by_changing_a_word(self):
        self.start()
        self.to_dispatch()
        code, out = self.save_verdict(self.judged_no("PASS"))
        self.assertEqual(code, 1)
        code, out = self.save_verdict(self.verdict_obj(), "again.json")
        self.assertEqual(code, 1, out)
        self.assertEqual(self.run_json()["attempts"], [{"n": 1, "result": "FAIL"}])
        text = self.ok("next", self.d)["next_action"]
        self.assertIn("AC2", text)
        self.assertNotIn("dispatch a fresh Verifier", text)
        self.assertEqual(self.ok("end", self.d, "--outcome", "escalated")["status"], "ESCALATED")

    def test_that_judgement_is_kept_when_the_check_is_run_again(self):
        self.start()
        self.to_dispatch()
        self.save_verdict(self.judged_no("PASS"))
        self.refused("check", self.d, contains="FAILED")
        self.refused("dispatch", self.d, contains="FAILED")

    def test_a_weak_test_can_be_fixed_in_a_new_attempt(self):
        self.start()
        self.to_dispatch()
        v = self.verdict_obj()
        v["command_meaningfulness"][0]["meaningful"] = False
        self.assertEqual(self.save_verdict(v)[0], 1)
        self.assertIn("cf retry", self.ok("next", self.d)["next_action"])
        prior = self.ok("retry", self.d)["prior_failure"]
        self.assertTrue((self.d / prior).is_file())
        self.packet(2)
        self.assertEqual(json.loads((self.d / "lead/PACKET-2.json").read_text(encoding="utf-8"))["prior_failure"], prior)

    def test_a_pass_refused_only_for_its_shape_can_be_sent_again(self):
        self.start()
        self.to_dispatch()
        v = self.verdict_obj()
        v["command_meaningfulness"][0]["evidence_refs"] = ["nope.py"]
        self.assertEqual(self.save_verdict(v)[0], 1)
        self.assertEqual(self.save_verdict(self.verdict_obj(), "again.json")[0], 0)

    def test_unclear_is_answered_with_work_not_with_a_word(self):
        self.start()
        self.to_dispatch()
        v = self.verdict_obj()
        v["command_meaningfulness"][0]["would_fail_without_change"] = "unclear"
        code, out = self.save_verdict(v)
        self.assertEqual(code, 1)
        self.assertIn("copy", out["error"])
        self.assertNotIn("allowed only with", out["error"])

    def test_the_joined_form_is_taught_before_the_run(self):
        crit = (SRC / "councilflow/builtin_skills/cf-criteria-discipline/SKILL.md").read_text(encoding="utf-8")
        for t in (text_of("lead.SKILL.md"), crit, text_of("think.SKILL.md")):
            self.assertIn("<new test> && <old tests>", t)

    def test_the_workers_warning_reaches_the_lead(self):
        self.start()
        self.packet()
        self.write("calc.py", FIXED)
        out = self.report(issues=[{"what": "AC2 already passes", "why": "it only imports calc", "kind": "spec"}])
        self.assertIn("AC2 already passes", out["next_action"])
        self.assertIn("AC2 already passes", self.ok("next", self.d)["next_action"])

    def test_a_blocked_worker_is_reported_before_a_verifier_is_paid(self):
        self.start()
        self.packet()
        out = self.report(changed=[], blocker={"kind": "wrong_criteria", "detail": "AC1 contradicts AC2"})
        self.assertIn("AC1 contradicts AC2", out["next_action"])
        self.assertIn("Owner", out["next_action"])


class CommittingDuringARun(RepoCase):
    def passed(self, **kw):
        self.start(**kw)
        self.to_dispatch()
        self.assertEqual(self.save_verdict(self.verdict_obj())[0], 0)

    def commit(self, msg="mine") -> str:
        self.git("add", "-A")
        self.git("commit", "-q", "-m", msg)
        return self.git("rev-parse", "HEAD").strip()

    def test_the_way_out_that_is_printed_works(self):
        self.passed()
        mine = self.commit()
        err = self.refused("end", self.d, "--outcome", "verified", contains="head_moved")["error"]
        self.assertNotIn("cf retry", err)
        steps = re.findall(r"`(git reset [0-9a-f]+|cf end [^`]+)`", err)
        self.assertEqual(len(steps), 3, err)
        for s in steps:
            if s.startswith("git"):
                self.git(*s.split()[1:])
            else:
                self.assertEqual(self.ok("end", self.d, "--outcome", "verified")["status"], "VERIFIED")
        self.assertEqual(self.git("rev-parse", "HEAD").strip(), mine)
        self.assertEqual(self.git("status", "--porcelain"), "")

    def test_a_retry_that_cannot_help_is_refused(self):
        self.passed()
        self.commit()
        self.refused("retry", self.d, contains="git reset")
        self.assertEqual(self.run_json()["attempt"], 1)

    def test_no_reset_is_offered_where_it_would_lose_something(self):
        for name, before, during in (
                ("staged at the start", lambda: (self.write("s.txt", "s\n"), self.git("add", "s.txt")), lambda: self.commit()),
                ("another branch", lambda: None, lambda: (self.git("switch", "-q", "-c", "other"), self.commit()))):
            with self.subTest(name):
                self.setUp()
                before()
                self.passed()
                during()
                err = self.refused("end", self.d, "--outcome", "verified", contains="head_moved")["error"]
                self.assertNotIn("`git reset", err)
                self.assertNotIn("cf retry", err)

    def test_a_check_after_a_commit_gives_the_same_way_out(self):
        self.start()
        self.packet()
        self.write("calc.py", FIXED)
        self.report()
        start = self.git("rev-parse", "HEAD").strip()
        self.commit()
        self.assertIn(f"git reset {start}", self.ok("check", self.d)["next_action"])

    def test_a_packet_is_refused_before_a_worker_is_paid(self):
        self.start()
        self.write("other.txt", "x\n")
        self.commit()
        self.refused("packet", self.d, "--from", self.jfile("p.json", self.packet_obj()), contains="start a new run")

    def test_a_later_packet_says_how_to_go_on(self):
        self.start()
        self.to_dispatch(code=WRONG)
        self.assertEqual(self.save_verdict(self.verdict_obj(outcome="FAIL"))[0], 0)
        self.ok("retry", self.d)
        start = self.git("rev-parse", "HEAD").strip()
        self.commit()
        self.refused("packet", self.d, "--from", self.jfile("p.json", self.packet_obj(2)), contains=f"git reset {start}")
        self.git("reset", "-q", start)
        self.packet(2)

    def test_the_person_is_told_up_front(self):
        out = self.ok("start", "--task", "t", "--criteria", self.jfile("c.json", CRITERIA))
        self.assertIn("commit", out["tell_owner"])
        self.assertIn("branch", out["tell_owner"])
        self.assertIn("commit or switch branch", (SRC.parent / "README.md").read_text(encoding="utf-8"))


class InstallerWithNoHost(RepoCase):
    def test_nothing_installed_is_an_error_that_names_the_flag(self):
        with mock.patch.object(ClaudeCode, "detect", return_value=False), \
                mock.patch("councilflow.adapters.codex.Codex.detect", return_value=False):
            code, out = self.cf("init", "--non-interactive")
        self.assertEqual(code, 1, out)
        self.assertIn("--host claude-code", out["error"])
        self.assertFalse(sk.global_profile_path().exists())

    def test_doctor_is_not_healthy_when_no_host_has_cf(self):
        d = installer.doctor(self.repo)
        self.assertFalse(d["healthy"])
        self.assertIn("cf init", " ".join(d["problems"]))


class AdaptedSkills(RepoCase):
    def setUp(self):
        super().setUp()
        self.original = self.home / ".claude/skills/shipper/SKILL.md"
        self.original.parent.mkdir(parents=True)
        self.original.write_text("---\nname: shipper\ndescription: ships\n---\n\n## Build\nBuild it.\n\n## Ship\n"
                                 "git push, then ask the user.\n", encoding="utf-8")
        self.added = self.ok("skills", "add", str(self.original.parent), "--take", "auto")

    def test_the_library_copy_is_the_one_delivered(self):
        snap, problems = sk.snapshot(self.repo, "t", spec_skills=["shipper"])
        got = Path(next(s for s in snap["roles"]["worker"] if s["id"] == "shipper")["path"])
        self.assertEqual(got.resolve(), Path(self.added["path"]).resolve())
        self.assertNotIn("git push", got.read_text(encoding="utf-8"))

    def test_the_library_list_shows_the_copy(self):
        self.assertTrue(Path(self.ok("skills", "library")["library"][0]["path"]).samefile(self.added["path"]))

    def test_the_original_is_not_preloaded_beside_it(self):
        gp = sk.global_profile_path()
        prof = json.loads(gp.read_text(encoding="utf-8"))
        prof["roles"] = {"worker": {"skills": ["shipper"]}}
        gp.write_bytes(dumps(prof))
        self.assertNotIn("shipper", ClaudeCode().preloads(self.repo).get("worker", []))

    def test_a_skill_that_was_not_adapted_keeps_its_first_location(self):
        other = self.home / ".claude/skills/plain/SKILL.md"
        other.parent.mkdir(parents=True)
        other.write_text("---\nname: plain\ndescription: p\n---\nx\n", encoding="utf-8")
        snap, _ = sk.snapshot(self.repo, "t", spec_skills=["plain"])
        self.assertEqual(Path(next(s for s in snap["roles"]["worker"] if s["id"] == "plain")["path"]), other)


if __name__ == "__main__":
    unittest.main()
