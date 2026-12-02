"""CouncilFlow 2.x criterion-command execution safety: process-tree timeouts, secret redaction, mutation probe states.

Commands are controlled `sys.executable -c` scripts in temp dirs and temp git repos; the real working tree is never used.
"""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import unittest
from unittest import mock

from test_flow_integrity import Flow, cf, jdump, run

PY = f'"{sys.executable}"'
# Spawns a grandchild that records its pid, waits until the pidfile exists, then hangs.
CONTROLLER = """import pathlib, subprocess, sys, time
pf = pathlib.Path(sys.argv[1])
subprocess.Popen([sys.executable, "-c", "import os, pathlib, sys, time; pathlib.Path(sys.argv[1]).write_text(str(os.getpid())); time.sleep(60)", str(pf)])
for _ in range(400):
    if pf.exists() and pf.read_text().strip():
        break
    time.sleep(0.05)
time.sleep(60)
"""
ADD = {"id": "AC1", "text": "add returns the sum", "command": f"{PY} -c \"import calc, sys; sys.exit(0 if calc.add(2, 2) == 4 else 1)\""}
IMPORTS = {"id": "AC2", "text": "calc still imports", "command": f"{PY} -c \"import calc\""}


def alive(pid: int) -> bool:
    if os.name == "nt":  # os.kill(pid, 0) sends CTRL_C_EVENT on Windows
        out = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"], capture_output=True, text=True).stdout
        return str(pid) in out.split()
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def force_kill(pid: int):
    if os.name == "nt":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(pid)], capture_output=True)
    else:
        try:
            os.kill(pid, 9)
        except OSError:
            pass


def tree_hash(root: Path) -> dict:
    return {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(root.rglob("*")) if p.is_file() and ".git" not in p.relative_to(root).parts}


class ExecCase(Flow):
    def git_repo(self, worker_files=None):
        """A temp git repo with a buggy commit and the Worker's uncommitted fix (same shape as test_flow_integrity)."""
        if not shutil.which("git"):
            self.skipTest("git not installed")
        repo = (self.tmp / "repo").resolve()
        repo.mkdir()

        def git(*a):
            subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.invalid",
                            "-c", "commit.gpgsign=false", *a], check=True, capture_output=True)
        (repo / "calc.py").write_text("def add(a, b):\n    return a - b\n", encoding="utf-8")
        git("init", "-q")
        git("add", ".")
        git("commit", "-q", "-m", "base")
        for name, text in (worker_files or {"calc.py": "def add(a, b):\n    return a + b\n"}).items():
            (repo / name).write_text(text, encoding="utf-8")
        return repo

    def chdir(self, path):
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(path)

    def controller(self):
        script, pidfile = self.tmp / "ctl.py", self.tmp / "grandchild.pid"
        script.write_text(CONTROLLER, encoding="utf-8")
        return f'{PY} "{script}" "{pidfile}"', pidfile

    def assert_dead(self, pidfile: Path):
        self.assertTrue(pidfile.is_file(), "the grandchild never started; raise the patched EXEC_TIMEOUT")
        pid = int(pidfile.read_text().strip())
        self.addCleanup(force_kill, pid)
        deadline = time.monotonic() + 5
        while alive(pid) and time.monotonic() < deadline:
            time.sleep(0.1)
        self.assertFalse(alive(pid), f"grandchild {pid} survived the timeout")

    def check_file(self):
        return json.loads((self.dir / "check-a1.json").read_text(encoding="utf-8"))


class LifecycleTests(ExecCase):
    def test_lifecycle_check_timeout_kills_the_process_tree(self):
        cmd, pidfile = self.controller()
        crit = [{"id": "AC1", "text": "hangs", "command": cmd}]
        self.assertEqual(self.packet(crit)[0], 0)
        self.report(1)
        start = time.monotonic()
        with mock.patch.object(cf, "EXEC_TIMEOUT", 5):
            code, out, err = run("check", self.dir)
        self.assertEqual(code, 0, err)
        self.assertLess(time.monotonic() - start, 40)
        c = self.check_file()
        row = c["criteria"][0]
        self.assertEqual((c["result"], row["exit"], row["result"]), ("FAIL", -1, "fail"))
        self.assertIn("timeout", row["evidence"])
        self.assert_dead(pidfile)

    def test_lifecycle_mutation_timeout_kills_the_process_tree_and_never_discriminates(self):
        repo = self.git_repo()
        cmd, pidfile = self.controller()
        with mock.patch.object(cf, "EXEC_TIMEOUT", 5):
            res = cf.mutation_probe(repo, "HEAD", ["calc.py"], [{"id": "AC9", "text": "hangs", "command": cmd}])
        self.assertEqual(res["status"], "ran")
        row = res["criteria"][0]
        self.assertIsNone(row["discriminates"])
        self.assertIsNone(row["control_exit"])
        self.assertIn("timed out", row["reason"])
        self.assert_dead(pidfile)

    def test_lifecycle_exit_codes_are_verbatim_and_cwd_is_recorded(self):
        crit = [{"id": "AC1", "text": "t", "command": f"{PY} -c \"import sys; sys.exit(3)\""},
                {"id": "AC2", "text": "t", "command": f"{PY} -c \"import sys; sys.exit(7)\""}]
        self.chdir(self.tmp)
        self.assertEqual(self.packet(crit)[0], 0)
        self.report(1)
        self.assertEqual(run("check", self.dir)[0], 0)
        c = self.check_file()
        self.assertEqual([r["exit"] for r in c["criteria"]], [3, 7])
        self.assertTrue(c["criteria"][0]["evidence"].startswith("exit 3"))
        self.assertTrue(Path(c["cwd"]).is_absolute())
        self.assertEqual(c["cwd"], str(Path.cwd().resolve()))
        repo = self.git_repo()
        seven = {"id": "AC3", "text": "t", "command": f"{PY} -c \"import calc, sys; sys.exit(0 if calc.add(2, 2) == 4 else 7)\""}
        row = cf.mutation_probe(repo, "HEAD", ["calc.py"], [seven])["criteria"][0]
        self.assertEqual((row["control_exit"], row["baseline_exit"], row["discriminates"]), (0, 7, True))


class RedactionTests(ExecCase):
    SECRET, PASSWORD = "S3cr3tValue-xyz123", "hunter2-is-long-enough"
    ENV = {"MY_API_TOKEN": SECRET, "DB_PASSWORD": PASSWORD, "SHORT_TOKEN": "abc", "EMPTY_SECRET": ""}

    def test_redaction_of_secret_env_values_in_check_output(self):
        show = "import os, sys; v = os.environ; print(v['MY_API_TOKEN'], v['DB_PASSWORD'], v['SHORT_TOKEN']); " \
               "print(v['MY_API_TOKEN'], file=sys.stderr); sys.exit({code})"
        cut = "import os, sys; print(os.environ['MY_API_TOKEN'] + 'Y' * 295); sys.exit(1)"  # tail cut would split the secret
        crit = [{"id": "AC1", "text": "t", "command": f"{PY} -c \"{show.format(code=0)}\""},
                {"id": "AC2", "text": "t", "command": f"{PY} -c \"{show.format(code=1)}\""},
                {"id": "AC3", "text": "t", "command": f"{PY} -c \"{cut}\""}]
        self.assertEqual(self.packet(crit)[0], 0)
        self.report(1)
        with mock.patch.dict(os.environ, self.ENV):
            code, out, err = run("check", self.dir)
        self.assertEqual(code, 0, err)
        text = (self.dir / "check-a1.json").read_text(encoding="utf-8")
        for value in (self.SECRET, self.PASSWORD, self.SECRET[-5:]):
            self.assertNotIn(value, text)
            self.assertNotIn(value, out)
        c = json.loads(text)
        self.assertIn("[REDACTED]", c["criteria"][0]["evidence"])  # pass row
        self.assertIn("[REDACTED]", c["criteria"][1]["evidence"])  # fail row
        self.assertIn("[REDACTED]", c["corrections"][0]["output"])
        self.assertIn(" abc", c["criteria"][0]["evidence"])  # a short value is not a redaction pattern
        self.assertNotIn("[REDACTED][REDACTED]", text)  # the empty value is not one either

    def test_redaction_helper_ignores_short_and_unmarked_values(self):
        with mock.patch.dict(os.environ, {**self.ENV, "PLAIN_VALUE": "not-a-secret-123"}):
            self.assertEqual(cf._redact(f"{self.SECRET} abc not-a-secret-123"), "[REDACTED] abc not-a-secret-123")


class MutationExecTests(ExecCase):
    def test_mutation_control_failure_is_inconclusive_and_gate_still_needs_regression_guard(self):
        repo = self.git_repo()
        self.chdir(repo)
        needs_git = {"id": "AC3", "text": "t", "command": f"{PY} -c \"import os, sys; sys.exit(0 if os.path.isdir('.git') else 1)\""}
        crit = [ADD, IMPORTS, needs_git]
        nonce = self.to_verifier(crit, changed=["calc.py"], repo=repo)
        m = json.loads((self.dir / "mutation-a1.json").read_text(encoding="utf-8"))
        rows = {r["id"]: r for r in m["criteria"]}
        self.assertEqual((rows["AC1"]["control_exit"], rows["AC1"]["discriminates"]), (0, True))
        self.assertNotEqual(rows["AC1"]["baseline_exit"], 0)
        self.assertEqual((rows["AC2"]["control_exit"], rows["AC2"]["baseline_exit"], rows["AC2"]["discriminates"]), (0, 0, False))
        self.assertEqual((rows["AC3"]["control_exit"], rows["AC3"]["discriminates"]), (1, None))
        self.assertTrue(rows["AC3"]["reason"].strip())
        self.assertEqual(cf.validate_mutation(self.dir, 1, json.loads((self.dir / "packet-a1.json").read_text(encoding="utf-8"))), [])
        v = self.verdict_file(1, nonce=nonce, criteria=crit)
        code, _, err = self.end_verified()
        self.assertEqual(code, 2)
        self.assertIn("criterion AC2: its command also passes with the change reverted", err)
        self.assertNotIn("criterion AC3: its command", err)
        v["command_assessments"][1].update(regression_guard=True, reason="guards that calc keeps importing")
        jdump(self.dir / "verdict-a1.json", v)
        code, _, err = self.end_verified()
        self.assertEqual(code, 0, err)

    def test_mutation_refuses_commands_with_the_repo_absolute_path(self):
        repo = self.git_repo()
        forms = [str(repo), repo.as_posix()] + ([str(repo).upper()] if os.name == "nt" else [])
        crit = [ADD] + [{"id": f"P{i}", "text": "t", "command": f"{PY} -c \"open(r'{p}/marker{i}', 'w')\""}
                        for i, p in enumerate(forms)]
        res = cf.mutation_probe(repo, "HEAD", ["calc.py"], crit)
        self.assertEqual(res["status"], "ran")
        self.assertTrue(res["criteria"][0]["discriminates"])
        for i, row in enumerate(res["criteria"][1:]):
            self.assertEqual((row["control_exit"], row["baseline_exit"], row["discriminates"]), (None, None, None))
            self.assertIn("absolute path", row["reason"])
            self.assertFalse((repo / f"marker{i}").exists())

    def test_mutation_exception_is_error_and_does_not_block(self):
        repo = self.git_repo()
        with mock.patch.object(cf.shutil, "copytree", side_effect=OSError("disk full")):
            res = cf.mutation_probe(repo, "HEAD", ["calc.py"], [ADD])
        self.assertEqual((res["status"], res["criteria"]), ("error", []))
        self.assertIn("OSError", res["reason"])
        self.chdir(repo)
        self.assertEqual(self.packet([ADD])[0], 0)
        self.report(1, changed_files=["calc.py"])
        self.assertEqual(run("check", self.dir)[0], 0)
        with mock.patch.object(cf.shutil, "copytree", side_effect=OSError("disk full")):
            code, out, err = run("mutate", self.dir, "--repo", repo)
        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads(out)["status"], "error")
        packet = json.loads((self.dir / "packet-a1.json").read_text(encoding="utf-8"))
        self.assertEqual(cf.validate_mutation(self.dir, 1, packet), [])
        self.assertEqual(cf.next_action(self.dir)["action"], "dispatch_verifier")
        self.assertEqual(run("dispatch", self.dir)[0], 0)

    def test_mutation_validation_accepts_legacy_rows_and_needs_a_reason_for_null(self):
        self.assertEqual(self.packet([ADD, IMPORTS])[0], 0)
        self.report(1)
        packet = json.loads((self.dir / "packet-a1.json").read_text(encoding="utf-8"))
        f = self.dir / "mutation-a1.json"

        def write(rows, status="ran", reason=""):
            jdump(f, {"schema": "cf-mutation-1", "task_id": "T1", "attempt": 1, "status": status, "reason": reason,
                      "reverted": [], "criteria": rows, "base": "HEAD", "packet_sha256": cf.file_sha(self.dir / "packet-a1.json"),
                      "report_sha256": cf.file_sha(self.dir / "report-a1.json")})
            return cf.validate_mutation(self.dir, 1, packet)
        legacy = [{"id": "AC1", "command": ADD["command"], "baseline_exit": 1, "discriminates": True},
                  {"id": "AC2", "command": IMPORTS["command"], "baseline_exit": None, "discriminates": False}]
        self.assertEqual(write(legacy), [])
        null = [dict(legacy[0], control_exit=2, discriminates=None, reason="inconclusive: control exited 2"),
                dict(legacy[1], control_exit=0, baseline_exit=0)]
        self.assertEqual(write(null), [])
        null[0]["reason"] = ""
        self.assertTrue(write(null))
        self.assertTrue(write([dict(legacy[0], control_exit=2)] + legacy[1:]))  # discriminates true needs control 0
        self.assertEqual(write([], "error", "OSError: x"), [])
        self.assertTrue(write([], "error", ""))

    def test_mutation_leaves_the_real_tree_byte_identical(self):
        repo = self.git_repo()
        before = tree_hash(repo)
        crit = [ADD,
                {"id": "W1", "text": "t", "command": f"{PY} -c \"open('written.txt', 'w').write('x'); open('calc.py', 'w').write('broken')\""},
                {"id": "W2", "text": "t", "command": f"{PY} -c \"import sys; sys.exit(4)\""},
                {"id": "W3", "text": "t", "command": f"{PY} -c \"import time; time.sleep(30)\""}]
        with mock.patch.object(cf, "EXEC_TIMEOUT", 3):
            res = cf.mutation_probe(repo, "HEAD", ["calc.py"], crit)
        self.assertEqual(res["status"], "ran")
        self.assertEqual([r["discriminates"] for r in res["criteria"]], [True, False, None, None])
        self.assertEqual(tree_hash(repo), before)


if __name__ == "__main__":
    unittest.main()
