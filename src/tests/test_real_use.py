"""Faults found by using CouncilFlow like a new user (Dec 26 2026): each test failed before its fix."""
from __future__ import annotations

import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time
import unittest

from helpers import ADD, CRITERIA, FIXED, PY, SRC, RepoCase

from councilflow import skills as sk
from councilflow.adapters.claude_code import ClaudeCode
from councilflow.state import dumps

PROSE = {"id": "AC9", "text": "the wording is friendly"}


class ShimCase(RepoCase):
    def shim(self, *args, **env) -> subprocess.CompletedProcess:
        """cf the way a host runs it: through the installed command, in a fresh process."""
        cmd = self.home / ".councilflow/cmd"
        if not cmd.is_dir():
            ClaudeCode().install(self.home)
        argv = ["cmd", "/c", str(cmd / "cf.cmd")] if os.name == "nt" else ["sh", str(cmd / "cf")]
        base = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "PYTHONUTF8", "PYTHONIOENCODING")}
        return subprocess.run(argv + [str(a) for a in args], capture_output=True, env={**base, **env})

    def out(self, r: subprocess.CompletedProcess) -> dict:
        self.assertTrue(r.stdout, r.stderr.decode("utf-8", "replace"))
        return json.loads(r.stdout.decode("utf-8"))


class InstalledCommandTests(ShimCase):
    def test_a_check_sees_the_users_own_pythonpath(self):
        self.write("lib/shopkit/__init__.py", "")
        self.start([dict(ADD, command=PY + ' -c "import shopkit"')])
        self.packet()
        self.report()
        r = self.shim("check", self.d, PYTHONPATH=str(self.repo / "lib"))
        self.assertEqual(self.out(r)["failed"], [])

    def test_a_check_does_not_see_councilflows_own_modules(self):
        self.start([dict(ADD, command=PY + ' -c "import councilflow"')])
        self.packet()
        self.report()
        self.assertEqual(self.out(self.shim("check", self.d))["failed"], ["AC1"])

    def test_a_repo_file_named_like_a_python_module_does_not_break_cf(self):
        self.write("uuid.py", "raise RuntimeError('ran inside cf')\n")
        self.assertEqual(self.out(self.shim("runs")), {"ok": True, "runs": []})

    def test_output_is_utf8_whatever_the_console_encoding(self):
        self.start()
        run = self.ok("start", "--task", "keranjang \U0001f6d2 \u2192 diskon", "--criteria", self.jfile("c.json", CRITERIA))["run"]
        r = subprocess.run([sys.executable, "-m", "councilflow", "status", run], capture_output=True,
                           env={**os.environ, "PYTHONPATH": str(SRC), "PYTHONIOENCODING": "cp1252"})
        self.assertIn("\U0001f6d2", self.out(r)["summary"])

    @unittest.skipIf(os.name == "nt", "a quote in the home folder only matters to the sh command")
    def test_a_quote_in_the_install_path(self):
        home = self.tmp / "o'brien"
        ClaudeCode().install(home)
        r = subprocess.run(["sh", str(home / ".councilflow/cmd/cf"), "runs"], capture_output=True)
        self.assertEqual(self.out(r)["runs"], [])


class KilledCheckTests(ShimCase):
    @unittest.skipIf(os.name == "nt", "Windows has no SIGTERM to catch; the lock message covers it")
    def test_a_check_stopped_by_the_host_leaves_no_lock_and_no_running_command(self):
        pidfile = self.tmp / "pid"
        self.start([dict(ADD, command=f"echo $$ > '{pidfile}'; sleep 60; true")])
        self.packet()
        self.report()
        p = subprocess.Popen([sys.executable, "-m", "councilflow", "check", str(self.d)], stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, env={**os.environ, "PYTHONPATH": str(SRC)})
        for _ in range(200):
            if pidfile.is_file() and pidfile.read_text().strip():
                break
            time.sleep(0.05)
        child = int(pidfile.read_text())
        self.addCleanup(lambda: _alive(child) and os.kill(child, signal.SIGKILL))
        p.send_signal(signal.SIGHUP)
        p.send_signal(signal.SIGTERM)  # hosts often send more than one
        self.assertNotEqual(p.wait(20), 0)
        self.assertFalse((self.d / ".lock").exists())
        for _ in range(100):
            if not _alive(child):
                break
            time.sleep(0.05)
        self.assertFalse(_alive(child))
        self.assertEqual(self.run_json()["state"], "CHECK")

    def test_the_lock_message_says_how_to_clear_it(self):
        self.start()
        (self.d / ".lock").write_text('{"pid": 1}', encoding="utf-8")
        code, out = self.cf("check", self.d)
        self.assertEqual(code, 2)
        self.assertIn("--break-lock", out["error"])


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False


class RecoverableRunTests(RepoCase):
    def pass_with_stray_file(self):
        self.start()
        self.packet()
        self.write("calc.py", FIXED)
        self.write("stray.log", "left over\n")
        self.report()
        self.check = self.ok("check", self.d)
        self.ok("dispatch", self.d)
        self.assertEqual(self.save_verdict(self.verdict_obj())[0], 0)

    def test_check_says_what_to_do_about_a_file_outside_the_packet(self):
        self.pass_with_stray_file()
        self.assertIn("stray.log", self.check["scope_problems"][0])
        self.assertIn("cf check", self.check["next_action"])
        self.assertIn("cf retry", self.check["next_action"])

    def test_check_offers_a_wider_packet_only_where_one_can_help(self):
        self.start(CRITERIA, "--mutation-probe", "on")
        self.packet()
        self.write("calc.py", FIXED)
        for i in range(12):
            self.write(f"\u5728\u5eab{i}.txt", "x")
        self.report()
        self.assertIn("cf mutate", self.ok("check", self.d)["next_action"])
        nxt = self.ok("next", self.d)
        self.assertLessEqual(len(json.dumps(nxt)), 1100)
        self.assertIn("lead/PACKET-1.json", nxt["paths"])
        self.git("add", "calc.py")
        self.git("commit", "-q", "-m", "a role must not commit")
        self.assertNotIn("cf retry", self.ok("check", self.d)["next_action"])

    def test_a_pass_that_cannot_end_verified_can_be_retried(self):
        self.pass_with_stray_file()
        self.refused("end", self.d, "--outcome", "verified", contains="cf retry")
        out = self.ok("retry", self.d)
        self.assertIn("stray.log", " ".join(out["reasons"]))
        (self.repo / "stray.log").unlink()
        self.to_dispatch(attempt=2)
        packet = json.loads((self.d / "lead/PACKET-2.json").read_text(encoding="utf-8"))
        self.assertIsNone(packet["prior_failure"])  # attempt 1 has a PASS verdict, not a failure to fix
        self.assertEqual(self.save_verdict(self.verdict_obj(2))[0], 0)
        self.assertEqual(self.ok("end", self.d, "--outcome", "verified")["status"], "VERIFIED")

    def test_a_pass_that_can_end_verified_is_not_retried(self):
        self.verified_run()
        self.refused("retry", self.d, contains="cf end")


class LeadGuidanceTests(RepoCase):
    def test_next_step_moves_on_once_the_plan_is_saved(self):
        self.start([ADD, PROSE])
        self.assertNotIn("optionally", self.ok("next", self.d)["next_action"])  # AC9 has no command: required
        plan = {"schema": "cf3-plan-1", "attempt": 1, "summary": "s", "risks": [], "issues": [], "findings": []}
        after = self.ok("save-json", self.d, "--kind", "plan", "--from", self.jfile("plan.json", plan))["next_action"]
        self.assertNotIn("dispatch the Planner", after)
        self.assertIn("cf packet", after)

    def test_the_planner_is_told_the_step_shape_cf_accepts(self):
        t = (SRC / "councilflow/templates/planner.md").read_text(encoding="utf-8")
        self.assertIn('"steps": [{"id": "s1", "text": "...", "side_effect": false}]', t)

    def test_a_user_install_names_the_commands_it_installed(self):
        files, _ = ClaudeCode().files(self.home, "user", {}, self.repo)
        self.assertEqual([str(p) for p, t in files.items() if "/cf:" in t], [])
        plugin, _ = ClaudeCode().files(self.home, "plugin", {}, self.repo)
        self.assertTrue(any("/cf:exec" in t for t in plugin.values()))


class InputTests(RepoCase):
    def test_criteria_saved_by_powershell_with_a_bom(self):
        f = self.tmp / "bom.json"
        f.write_bytes(b"\xef\xbb\xbf" + json.dumps(CRITERIA).encode())
        self.ok("start", "--task", "t", "--criteria", f)

    def test_bad_arguments_give_an_error_not_a_traceback(self):
        self.verified_run()
        self.ok("end", self.d, "--outcome", "verified")
        for args in (("finalize", self.d, "--review", "nope.md"), ("think", "save", "--from", "nope.md", "--to", "d.md"),
                     ("adapter", "install", "--host", "claude-code", "--target", self.home, "--model", "worker"),
                     ("adapter", "install", "--host", "codex", "--layout", "plugin", "--target", self.home)):
            code, out = self.cf(*args)
            self.assertIn(code, (1, 2), args)
            self.assertTrue(out["error"], args)


class HousekeepingTests(RepoCase):
    def test_run_records_stay_out_of_the_users_commits(self):
        self.start()
        self.assertEqual(self.git("status", "--porcelain"), "")
        self.write(".councilflow/skills-profile.json", "{}")  # a repo profile is the user's to commit
        self.assertIn("skills-profile.json", self.git("status", "--porcelain", "-uall"))

    def test_a_broken_profile_does_not_stop_an_update(self):
        gp = sk.global_profile_path()
        gp.parent.mkdir(parents=True)
        gp.write_text("{oops", encoding="utf-8")
        self.ok("adapter", "install", "--host", "claude-code", "--target", self.home)

    def test_updating_keeps_added_skills_and_chosen_models(self):
        gp = sk.global_profile_path()
        gp.parent.mkdir(parents=True)
        gp.write_bytes(dumps({"schema": sk.PROFILE_SCHEMA, "library": ["mine"], "roles": {"worker": {"model": "opus"}}}))
        agent = self.home / ".claude/agents/cf-worker.md"
        self.ok("adapter", "install", "--host", "claude-code", "--target", self.home)
        self.assertIn("model: opus", agent.read_text(encoding="utf-8"))
        self.ok("init", "--non-interactive", "--yes", "--host", "claude-code")
        self.assertIn("model: opus", agent.read_text(encoding="utf-8"))
        self.assertEqual(json.loads(gp.read_text(encoding="utf-8"))["library"], ["mine"])

    def test_skills_list_outside_a_repository_shows_the_global_profile(self):
        gp = sk.global_profile_path()
        gp.parent.mkdir(parents=True)
        gp.write_bytes(dumps({"schema": sk.PROFILE_SCHEMA, "roles": {"worker": {"skills": ["tdd"]}}}))
        os.chdir(self.tmp)
        self.assertEqual([s["id"] for s in self.ok("skills", "list")["roles"]["worker"]], ["tdd"])


if __name__ == "__main__":
    unittest.main()
