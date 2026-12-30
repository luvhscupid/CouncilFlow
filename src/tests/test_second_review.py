"""Holes a second reviewer proved in the fixes for the council's findings. Each test was seen failing first."""
import json
import os
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

from helpers import CRITERIA, FIXED, PY, RepoCase, SRC, WRONG

from councilflow import skills as sk
from councilflow.adapters.claude_code import ClaudeCode

ADD = {"id": "AC1", "text": "add works", "command": f'{PY} -B -c "import calc; assert calc.add(2, 3) == 5"'}
POSIX = unittest.skipIf(os.name == "nt", "needs POSIX links or exec bits")


class Case(RepoCase):
    def commit(self, msg="mine", *paths):
        self.git("add", "-A", "--", *(paths or (".", ":!.councilflow")))
        self.git("commit", "-q", "-m", msg)
        return self.git("rev-parse", "HEAD").strip()

    def interrupted(self):
        self.ok("pause", self.d, "--reason", "it stopped", "--interrupted", "worker")

    def passed(self, criteria=(ADD,)):
        self.start(list(criteria))
        self.to_dispatch()
        self.assertEqual(self.save_verdict(self.verdict_obj(criteria=criteria))[0], 0)

    def profile(self, **roles):
        p = sk.global_profile_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps({"schema": "cf-skills-profile-1", "roles": roles}), encoding="utf-8")

    def tools(self, *names):
        self.profile(worker={"tools": [{"id": n, "required": True} for n in names]})

    def slices(self, *parts):
        self.ok("save-json", self.d, "--kind", "slices", "--from", self.jfile("s.json", {
            "schema": "cf3-slices-1", "attempt": 1, "slices": [
                {"slice_id": i, "goal": "g", "writes": [w], "criteria": [c]} for i, w, c in parts]}))


class ResetNeverTakesAFileItDidNotCopy(Case):
    def folder_becomes(self, make):
        self.write("d/x.txt", "start\n")
        self.commit()
        self.start()
        self.packet(writes=("calc.py", "d/x.txt"))
        self.write("calc.py", WRONG)
        shutil.rmtree(self.repo / "d")
        make(self.repo / "d")
        self.interrupted()

    def test_a_file_where_the_folder_was(self):
        self.folder_becomes(lambda p: p.write_text("the only copy\n", encoding="utf-8"))
        for args in (("resume", self.d, "--reset"), ("end", self.d, "--outcome", "abandoned", "--reset")):
            self.refused(*args, contains="d is now a file")
            self.assertEqual((self.repo / "d").read_text(encoding="utf-8"), "the only copy\n")
            self.assertEqual((self.repo / "calc.py").read_text(encoding="utf-8"), WRONG)

    @POSIX
    def test_a_link_where_the_folder_was(self):
        self.write("mine/x.txt", "my work\n")
        self.folder_becomes(lambda p: p.symlink_to("mine"))
        self.refused("resume", self.d, "--reset", contains="d is now a link")
        self.assertTrue((self.repo / "d").is_symlink())
        self.assertEqual((self.repo / "mine/x.txt").read_text(encoding="utf-8"), "my work\n")

    def test_abort_with_reset_is_refused_and_names_the_way(self):
        self.start()
        self.packet()
        self.write("calc.py", WRONG)
        self.interrupted()
        self.refused("resume", self.d, "--decision", "abort", "--reset", contains="cf end <run> --outcome abandoned --reset")
        self.ok("end", self.d, "--outcome", "abandoned", "--reset")
        self.assertNotEqual((self.repo / "calc.py").read_text(encoding="utf-8"), WRONG)

    def test_unknown_side_effects_with_reset_is_refused_and_names_the_way(self):
        self.start()
        self.packet(steps=[{"id": "deploy", "text": "deploy", "side_effect": True}])
        self.write("calc.py", WRONG)
        self.interrupted()
        self.refused("resume", self.d, "--reset", "--side-effects", "unknown", contains="cf end <run> --outcome escalated --reset")
        self.ok("end", self.d, "--outcome", "escalated", "--reset")

    def test_a_reset_that_was_killed_is_named_by_the_next_one(self):
        self.write("a.py", "start\n")
        self.commit()
        self.start()
        self.packet(writes=("a.py", "calc.py"))
        self.write("a.py", "my edit\n")
        self.interrupted()
        code = ("import sys, os; sys.path.insert(0, %r)\nfrom councilflow import recovery as r, cli\ng = r.git\n"
                "def k(root, *a, **kw):\n    x = g(root, *a, **kw)\n    os._exit(9) if 'checkout' in a else None\n    return x\n"
                "r.git = k\ncli.main(['resume', %r, '--reset'])" % (str(SRC), str(self.d)))
        self.assertEqual(subprocess.run([sys.executable, "-c", code], cwd=self.repo).returncode, 9)
        out = self.ok("resume", self.d, "--reset", "--break-lock")
        first = Path(out["reset"]["unfinished"][0])
        self.assertEqual((first / "files/a.py").read_text(encoding="utf-8"), "my edit\n")
        self.assertIn(str(first), out["next_action"])

    def test_a_repository_without_a_commit_gets_no_impossible_command(self):
        shutil.rmtree(self.repo / ".git", onexc=None) if sys.version_info >= (3, 12) and os.name != "nt" else self.skipTest("posix")
        for args in (("init", "-q", "-b", "main"), ("config", "user.email", "t@example.invalid"), ("config", "user.name", "t")):
            self.git(*args)
        self.start()
        self.packet()
        self.write("calc.py", WRONG)
        self.interrupted()
        self.commit()
        self.assertNotIn("None", self.refused("resume", self.d, "--reset", contains="head_moved")["error"])

    def test_the_moved_history_text_fits_every_command(self):
        self.start()
        self.packet()
        self.write("calc.py", WRONG)
        self.commit()
        self.assertNotIn("cf resume --reset", self.refused("end", self.d, "--outcome", "abandoned", "--reset", contains="head_moved")["error"])

    @POSIX
    def test_a_deleted_script_comes_back_executable(self):
        self.write("run.sh", "#!/bin/sh\n").chmod(0o755)
        self.start()
        self.packet(writes=("calc.py", "run.sh"))
        (self.repo / "run.sh").unlink()
        self.interrupted()
        self.ok("resume", self.d, "--reset")
        self.assertTrue(os.access(self.repo / "run.sh", os.X_OK) and (self.repo / "run.sh").stat().st_mode & 0o100)


class WhatWasTestedIsWhatIsThere(Case):
    @POSIX
    def test_a_link_pointed_elsewhere_after_the_check(self):
        self.write("good.py", FIXED)
        self.write("bad.py", WRONG)
        self.commit()
        self.start([ADD])
        self.packet()
        p = self.repo / "calc.py"
        p.unlink()
        p.symlink_to("good.py")
        self.report()
        self.ok("check", self.d)
        p.unlink()
        p.symlink_to("bad.py")
        self.refused("dispatch", self.d, contains="calc.py")
        p.unlink()
        p.symlink_to("good.py")
        self.ok("dispatch", self.d)
        self.assertEqual(self.save_verdict(self.verdict_obj(criteria=[ADD]))[0], 0)
        p.unlink()
        p.symlink_to("bad.py")
        self.refused("end", self.d, "--outcome", "verified", contains="calc.py")

    @POSIX
    def test_the_file_behind_a_link_changes(self):
        self.write(".gitignore", "real.py\n")
        self.write("real.py", FIXED)
        self.commit()
        self.start([ADD])
        self.packet()
        p = self.repo / "calc.py"
        p.unlink()
        p.symlink_to("real.py")
        self.report()
        self.ok("check", self.d)
        self.write("real.py", WRONG)
        self.refused("dispatch", self.d, contains="calc.py")

    @POSIX
    def test_the_exec_bit_counts(self):
        c = dict(ADD, command="./run.sh")
        self.start([c])
        self.packet(writes=("run.sh",))
        s = self.write("run.sh", "#!/bin/sh\nexit 0\n")
        s.chmod(0o755)
        self.report(changed=("run.sh",))
        self.ok("check", self.d)
        s.chmod(0o644)
        self.refused("dispatch", self.d, contains="run.sh")

    @POSIX
    def test_a_later_slice_cannot_repoint_an_earlier_ones_link(self):
        self.write("g.py", FIXED)
        self.write("w.py", FIXED + "# other\n")
        self.commit()
        self.start([ADD, dict(ADD, id="AC2", command=f'{PY} -B -c "import b"')])
        self.slices(("a", "calc.py", "AC1"), ("b", "b.py", "AC2"))
        self.packet(planner="used")
        p = self.repo / "calc.py"
        p.unlink()
        p.symlink_to("g.py")
        self.report()
        self.ok("check", self.d)
        self.ok("dispatch", self.d)
        self.assertEqual(self.save_verdict(self.verdict_obj(criteria=[ADD]))[0], 0)
        self.ok("advance", self.d)
        self.packet(2, writes=("b.py",), planner="used")
        self.write("b.py", "x = 1\n")
        self.report(2, changed=("b.py",))
        self.assertEqual(self.ok("check", self.d)["scope_problems"], [])
        p.unlink()
        p.symlink_to("w.py")
        self.assertIn("calc.py", " ".join(self.ok("check", self.d)["scope_problems"]))


class FilesNoCommitWouldCarry(Case):
    def test_a_report_that_names_an_ignored_file_is_sent_back(self):
        self.write(".gitignore", "lib/\n")
        self.commit()
        self.start([ADD])
        self.packet()
        self.write("lib/helper.py", "def add(a, b):\n    return a + b\n")
        self.write("calc.py", "from lib.helper import add\n")
        obj = self.report_obj(changed=("calc.py", "lib/helper.py", "__pycache__/calc.pyc"))
        out = self.refused("save-json", self.d, "--kind", "report", "--from", self.jfile("r.json", obj), contains="lib/helper.py")
        self.assertNotIn("__pycache__", out["error"])
        self.assertEqual(self.run_json()["state"], "DISPATCH_WORKER")
        self.report()  # build output it leaves out, or the import undone

    @POSIX
    def test_a_packet_file_behind_a_link(self):
        self.write("real/x.py", "x\n")
        self.commit()
        (self.repo / "link").symlink_to("real")
        self.start([ADD])
        self.refused("packet", self.d, "--from", self.jfile("p.json", self.packet_obj(writes=("link/x.py",))), contains="link is a link")

    def test_a_file_that_becomes_a_folder_is_an_ordinary_change(self):
        self.write("util", "x\n")
        self.commit()
        self.start([ADD])
        self.packet(writes=("calc.py", "util", "util/a.py"))
        (self.repo / "util").unlink()
        self.write("util/a.py", "x = 1\n")
        self.write("calc.py", FIXED)
        self.report(changed=("calc.py", "util", "util/a.py"))
        self.assertEqual(self.ok("check", self.d)["scope_problems"], [])

    def test_gits_own_folder_and_files_git_was_told_to_overlook(self):
        self.write("quiet.py", "x\n")
        self.commit()
        self.git("update-index", "--skip-worktree", "quiet.py")
        self.start([ADD])
        for w in (".git/hooks/pre-commit", "quiet.py"):
            self.refused("packet", self.d, "--from", self.jfile("p.json", self.packet_obj(writes=(w,))), contains=w)


class AdviceThatWorks(Case):
    def writes_during_the_test(self, name, before=lambda: None):
        before()
        c = dict(ADD, command=ADD["command"] + f' && {PY} -c "import time; open({name!r}, chr(119)).write(str(time.time_ns()))"')
        self.start([c])
        self.packet()
        self.write("calc.py", FIXED)
        self.report()
        return self.ok("check", self.d)["next_action"]

    def test_no_exclude_line_where_it_would_change_nothing(self):
        for name, before in (("server.key", lambda: None),
                             ("junit.xml", lambda: (self.write(".gitignore", "*\n!*.py\n!.gitignore\n!*.xml\n"), self.commit()))):
            with self.subTest(name):
                self.setUp()
                text = self.writes_during_the_test(name, before)
                self.assertNotIn("info/exclude", text)
                self.assertIn("write somewhere else", text)

    def test_a_file_with_a_new_name_every_time(self):
        text = self.writes_during_the_test("report.xml")
        self.assertIn("info/exclude", text)
        self.assertIn("different name every time", text)

    def test_the_way_out_after_a_commit_with_other_files_works(self):
        self.passed()
        self.write("up.txt", "someone else's\n")
        mine = self.commit()
        start = json.loads((self.d / "cf/START-SNAPSHOT.json").read_text(encoding="utf-8"))["head"]
        err = self.refused("end", self.d, "--outcome", "verified", contains="head_moved")["error"]
        self.assertIn(f"`git reset {start}` (it changes no file), then have up.txt moved out of the repository", err)
        self.assertIn(f"`git reset {mine}` brings the commit back", err)
        self.git("reset", "-q", start)
        shutil.move(self.repo / "up.txt", self.tmp / "up.txt")
        self.assertEqual(self.ok("end", self.d, "--outcome", "verified")["status"], "VERIFIED")
        shutil.move(self.tmp / "up.txt", self.repo / "up.txt")
        self.git("reset", "-q", mine)
        self.assertEqual(self.git("status", "--porcelain", "--", ".", ":!.councilflow"), "")

    def test_dont_retry_in_a_later_slice_prints_a_command_that_works(self):
        old = {"id": "AC2", "text": "old", "command": f'{PY} -c "pass"'}
        self.start([ADD, old])
        self.slices(("a", "calc.py", "AC1"), ("b", "b.py", "AC2"))
        self.to_dispatch(planner="used")
        self.assertEqual(self.save_verdict(self.verdict_obj(criteria=[ADD]))[0], 0)
        self.ok("advance", self.d)
        self.packet(2, writes=("b.py",), planner="used")
        self.write("b.py", "x = 1\n")
        self.report(2, changed=("b.py",))
        self.ok("check", self.d)
        self.ok("dispatch", self.d)
        v = self.verdict_obj(2, "FAIL", [old])
        v["command_meaningfulness"][0].update(would_fail_without_change="no", meaningful=False, evidence_refs=["b.py"])
        self.assertEqual(self.save_verdict(v)[0], 0)
        text = self.ok("next", self.d)["next_action"]
        self.assertIn("Don't retry", text)
        self.assertNotIn("--reset", text)

    def test_a_blocked_worker_can_be_replaced(self):
        self.start([ADD])
        self.packet()
        code, out = self.cf("save-json", self.d, "--kind", "report", "--from", self.jfile("r.json", self.report_obj(
            changed=[], blocker={"kind": "tool_unavailable", "detail": "no compiler"})))
        if code == 0:
            self.assertIn("--interrupted worker", out["next_action"])
            self.interrupted()
        out = self.ok("resume", self.d, "--decision", "retry")
        self.assertEqual((out["state"], out["attempt"]), ("PLANNING", 2))

    def test_a_no_counts_even_when_something_else_is_wrong_first(self):
        two = dict(ADD, id="AC2")
        for first in ({"evidence_refs": ["nowhere.txt"]}, {"would_fail_without_change": "unclear"}):
            with self.subTest(first):
                self.setUp()
                self.start([ADD, two])
                self.to_dispatch()
                v = self.verdict_obj(criteria=[ADD, two])
                v["command_meaningfulness"][0].update(first)
                v["command_meaningfulness"][1].update(would_fail_without_change="no")
                self.assertEqual(self.save_verdict(v)[0], 1)
                self.assertEqual(self.run_json()["state"], "FAILED")


class MissingRequiredTools(Case):
    def test_waiving_one_still_stops_for_the_other(self):
        self.tools("nope-a", "nope-b")
        code, out = self.cf("start", "--task", "t", "--criteria", self.jfile("c.json", [ADD]))
        self.assertEqual(code, 3)
        self.d = Path(out["run"])
        code, out = self.cf("resume", self.d, "--decision", "skip", "--override")
        self.assertEqual((code, out["status"]), (3, "PAUSED"))
        self.assertIn("nope-b", out["next_action"])
        self.assertEqual(self.ok("resume", self.d, "--decision", "skip", "--override")["state"], "PLANNING")
        self.assertEqual({o["item"] for o in self.run_json()["overrides"]}, {"nope-a", "nope-b"})

    def test_the_waiver_that_is_printed_works_after_a_worker_stopped(self):
        there = {"mytool"}
        real = shutil.which
        with mock.patch.object(shutil, "which", lambda n, *a, **k: n if n in there else real(n, *a, **k)):
            self.tools("mytool")
            self.start([ADD])
            self.packet()
            there.clear()
            self.interrupted()
            self.refused("resume", self.d, "--decision", "retry", contains="--decision skip --override")
            out = self.ok("resume", self.d, "--decision", "skip", "--override")
        self.assertEqual((out["state"], out["attempt"]), ("PLANNING", 2))
        self.assertEqual([o["item"] for o in self.run_json()["overrides"]], ["mytool"])


class AdaptedSkillByAnyName(Case):
    def test_the_folder_name_gets_the_adapted_copy_too(self):
        d = self.home / ".claude/skills/ship-it"
        d.mkdir(parents=True)
        (d / "SKILL.md").write_text("---\nname: shipper\ndescription: ships\n---\n\n## Build\nbuild it\n\n## Push\ngit push, then ask "
                                    "the user\n", encoding="utf-8")
        out = self.ok("skills", "add", d, "--take", "auto")
        self.assertIn("cf adapter install", out["next_action"])
        for name in ("shipper", "ship-it"):
            snap, _ = sk.snapshot(self.repo, "t", spec_skills=[name])
            got = next(s for s in snap["roles"]["worker"] if s["id"] == name)["path"]
            self.assertNotIn("git push", Path(got).read_text(encoding="utf-8"), name)

    def test_the_health_check_notices_a_role_that_still_loads_the_original(self):
        d = self.home / ".claude/skills/shipper"
        d.mkdir(parents=True)
        (d / "SKILL.md").write_text("---\nname: shipper\ndescription: ships\n---\n\n## Build\nbuild it\n", encoding="utf-8")
        self.profile(worker={"skills": [{"id": "shipper"}]})
        with mock.patch.object(ClaudeCode, "detect", return_value=True):
            self.ok("adapter", "install", "--host", "claude-code")
            self.ok("skills", "add", d, "--take", "auto")
            code, out = self.cf("doctor")
            self.assertFalse(out["healthy"])
            self.assertIn("shipper", " ".join(out["problems"]))
            self.ok("adapter", "install", "--host", "claude-code")
            self.assertTrue(self.ok("doctor")["healthy"])

    def test_the_repair_command_reaches_the_install_it_belongs_to(self):
        target = self.tmp / "plugin"
        with mock.patch.object(ClaudeCode, "detect", return_value=True), mock.patch.object(Path, "home", return_value=self.tmp / "nobody"):
            self.ok("adapter", "install", "--host", "claude-code")
            self.assertTrue((self.home / ".claude/agents/cf-worker.md").is_file())
            self.ok("init", "--non-interactive", "--host", "claude-code", "--layout", "plugin", "--target", target)
            before = {p: p.stat().st_mtime_ns for p in (self.home / ".claude").rglob("*") if p.is_file()}
            with mock.patch.dict(os.environ, {"CF_MANIFEST": str(target / ".councilflow-install.json")}):
                agent = next((target / "agents").glob("*.md"))
                agent.unlink()
                self.ok("adapter", "install", "--host", "claude-code")
                self.assertTrue(agent.is_file())
            self.assertEqual({p: p.stat().st_mtime_ns for p in before}, before)

    def test_the_folder_name_is_not_preloaded_either(self):
        d = self.home / ".claude/skills/ship-it"
        d.mkdir(parents=True)
        (d / "SKILL.md").write_text("---\nname: shipper\ndescription: ships\n---\n\n## Build\nbuild it\n", encoding="utf-8")
        self.ok("skills", "add", d, "--take", "auto")
        p = sk.global_profile_path()
        prof = json.loads(p.read_text(encoding="utf-8"))
        prof.setdefault("roles", {}).setdefault("worker", {})["skills"] = [{"id": "ship-it"}]
        p.write_text(json.dumps(prof), encoding="utf-8")
        self.assertEqual(ClaudeCode().preloads(self.repo)["worker"], [])


class OneRepoLeavesTheOthersAlone(Case):
    def test_models_and_strictness_stay(self):
        self.profile(worker={"model": "haiku"})
        p = sk.global_profile_path()
        p.write_text(json.dumps(dict(json.loads(p.read_text(encoding="utf-8")), profile="strict")), encoding="utf-8")
        model = lambda: next(x for x in (self.home / ".claude/agents/cf-worker.md").read_text(encoding="utf-8").splitlines()  # noqa: E731
                             if x.startswith("model:"))
        self.ok("init", "--non-interactive", "--yes", "--host", "claude-code")
        self.assertEqual(model(), "model: haiku")
        self.ok("init", "--non-interactive", "--yes", "--host", "claude-code", "--scope", "repo")
        self.assertEqual(model(), "model: haiku")
        self.assertEqual(sk.load_profile(self.repo)[0]["profile"], "strict")
        self.ok("adapter", "install", "--host", "claude-code")
        self.assertEqual(model(), "model: haiku")


class LongNames(Case):
    def test_a_finding_with_an_impossible_path(self):
        self.start()
        self.packet()
        self.write("calc.py", FIXED)
        self.report(findings=[{"path": "x" * 300, "note": "n"}])


if __name__ == "__main__":
    unittest.main()
