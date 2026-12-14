"""Shared fixture: a throwaway git repo with a buggy calc.py, and cf driven in-process (fast) or as a subprocess."""
from __future__ import annotations

import contextlib
import io
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest

SRC = Path(__file__).resolve().parents[1]
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from councilflow import cli  # noqa: E402
from councilflow.state import read_ledger  # noqa: E402

PY = f'"{sys.executable}"'
ADD = {"id": "AC1", "text": "add returns the sum", "command": PY + " -c \"import calc, sys; sys.exit(0 if calc.add(2, 2) == 4 else 1)\""}
IMPORTS = {"id": "AC2", "text": "calc still imports", "command": PY + " -c \"import calc\""}
CRITERIA = [ADD, IMPORTS]
BUGGY, FIXED, WRONG = ("def add(a, b):\n    return a - b\n", "def add(a, b):\n    return a + b\n",
                       "def add(a, b):\n    return a - b + 1\n")


def _rm_readonly(func, path, _exc):
    os.chmod(path, stat.S_IWRITE)  # git marks object files read-only on Windows
    func(path)


class RepoCase(unittest.TestCase):
    def setUp(self):
        self._nonces: dict[int, str] = {}
        self.tmp = Path(tempfile.mkdtemp(prefix="cf3-"))
        self.addCleanup(shutil.rmtree, self.tmp, onerror=_rm_readonly)
        self.repo = self.tmp / "repo"
        self.repo.mkdir()
        self.home = self.tmp / "home"  # hermetic: no real ~/.claude skills or ~/.councilflow profile
        self.home.mkdir()
        old_home = os.environ.get("CF_HOME")
        os.environ["CF_HOME"] = str(self.home)
        self.addCleanup(lambda: os.environ.__setitem__("CF_HOME", old_home) if old_home else os.environ.pop("CF_HOME", None))
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.email", "t@example.invalid")
        self.git("config", "user.name", "t")
        self.git("config", "core.autocrlf", "false")
        self.write("calc.py", BUGGY)
        self.write(".gitignore", "node_modules/\n.env*\n")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "init")
        cwd = os.getcwd()
        os.chdir(self.repo)
        self.addCleanup(os.chdir, cwd)
        sys.modules.pop("calc", None)

    # ---- plumbing ----
    def git(self, *args) -> str:
        r = subprocess.run(["git", "-C", str(self.repo), *args], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    def write(self, name: str, text: str) -> Path:
        p = self.repo / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8", newline="\n")
        return p

    def jfile(self, name: str, obj) -> str:
        p = self.tmp / name
        p.write_text(json.dumps(obj), encoding="utf-8")
        return str(p)

    def cf(self, *args) -> tuple[int, dict]:
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = cli.main([str(a) for a in args])
        out = json.loads(buf.getvalue())
        return code, out

    def ok(self, *args) -> dict:
        code, out = self.cf(*args)
        self.assertEqual(code, 0, out)
        if args[0] == "dispatch" and "nonce" in out:  # the dispatch file keeps only the hash
            self._nonces[self.run_json()["attempt"]] = out["nonce"]
        return out

    def refused(self, *args, contains: str = "") -> dict:
        code, out = self.cf(*args)
        self.assertEqual(code, 1, out)
        self.assertIn(contains, out.get("error", ""))
        return out

    def run_json(self) -> dict:
        return json.loads((self.d / "run.json").read_text(encoding="utf-8"))

    def ledger_tail(self) -> str:
        return read_ledger(self.d)[-1][1]["kind"]

    # ---- lifecycle steps ----
    def start(self, criteria=CRITERIA, *extra) -> Path:
        out = self.ok("start", "--task", "fix add in calc", "--criteria", self.jfile("criteria.json", criteria), *extra)
        self.d = Path(out["run"])
        return self.d

    def baseline_sha(self) -> str:
        return json.loads((self.d / "baseline.json").read_text(encoding="utf-8"))["sha256"]

    def packet_obj(self, attempt=1, writes=("calc.py",), **kw) -> dict:
        return {"schema": "cf3-packet-1", "attempt": attempt, "objective": "make add return the sum",
                "instructions": "edit calc.py", "writes": list(writes), "criteria_sha256": self.baseline_sha(),
                "planner": "skipped", **kw}

    def packet(self, attempt=1, **kw) -> dict:
        return self.ok("packet", self.d, "--from", self.jfile(f"packet{attempt}.json", self.packet_obj(attempt, **kw)))

    def report_obj(self, attempt=1, changed=("calc.py",), **kw) -> dict:
        return {"schema": "cf3-report-1", "attempt": attempt, "changed_files": list(changed), "summary": "fixed add",
                "issues": [], "findings": [], **kw}

    def report(self, attempt=1, **kw) -> dict:
        return self.ok("save-json", self.d, "--kind", "report", "--from",
                       self.jfile(f"report{attempt}.json", self.report_obj(attempt, **kw)))

    def nonce(self, attempt=1) -> str:
        return self._nonces[attempt]

    def verdict_obj(self, attempt=1, outcome="PASS", criteria=CRITERIA, **kw) -> dict:
        res = "pass" if outcome == "PASS" else "fail"
        v = {"schema": "cf3-verdict-1", "attempt": attempt, "nonce": self.nonce(attempt), "outcome": outcome,
             "criteria": [{"id": c["id"], "result": res, "basis": "ran it"} for c in criteria],
             "command_meaningfulness": [
                 {"id": c["id"], "meaningful": True, "would_fail_without_change": "yes",
                  "basis": "fails on the unfixed code", "evidence_refs": [f"check-a{attempt}.json#{c['id']}", "calc.py"]}
                 for c in criteria if c.get("command")], "issues": [], "findings": []}
        v.update(kw)
        return v

    def save_verdict(self, v: dict, name="verdict.json") -> tuple[int, dict]:
        return self.cf("save-json", self.d, "--kind", "verdict", "--from", self.jfile(name, v))

    def to_dispatch(self, code=FIXED, attempt=1, **packet_kw) -> None:
        """packet -> Worker edit -> report -> check -> dispatch for one attempt."""
        self.packet(attempt, **packet_kw)
        self.write("calc.py", code)
        self.report(attempt)
        self.ok("check", self.d)
        self.ok("dispatch", self.d)

    def verified_run(self) -> None:
        self.start()
        self.to_dispatch()
        code, out = self.save_verdict(self.verdict_obj())
        self.assertEqual(code, 0, out)
