"""Cross-platform criterion command runner with process-tree kill and secret redaction (ported from 2.x cfexec)."""
from __future__ import annotations

import os
import re
import subprocess
import time

EXEC_TIMEOUT = 120  # seconds per criterion command; read at call time so tests can patch it

# Substrings anywhere in the name, plus short words only as whole `_`/`-` separated parts (PAT not PATH, AUTH not AUTHOR,
# PASS not BYPASS). PWD is left out on purpose: on POSIX it is the working directory.
# TOKENS (MAX_TOKENS, a count) and *_SOCK (a socket path) are not secrets.
SECRET_NAME = re.compile(r"^(?!.*_SOCK$).*(?:TOKEN(?!S(?:$|[_-]))|SECRET|PASSWORD|PASSWD|CREDENTIAL|AUTHORIZATION|API[_-]?KEY|"
                         r"(?:ACCESS|PRIVATE|SIGNING|ENCRYPTION|MASTER|SERVICE[_-]?ACCOUNT)[_-]?KEY|"
                         r"DATABASE[_-]?URL|CONN(?:ECTION)?[_-]?STR(?:ING)?|(?:^|[_-])(?:PASS|PAT|AUTH|DSN)(?:$|[_-]))", re.I)

MIN_SECRET_LEN = 8  # shorter values would redact ordinary words

# NAME=value, as `env` or .env files print it; a quoted value runs to its closing quote (escapes and spaces included,
# bounded so an unterminated quote cannot make the scan quadratic), otherwise to the next space or quote
_ASSIGNMENT = re.compile(r"\b([A-Za-z_][A-Za-z0-9_-]*)(\s*=\s*)(?:([\"'])((?:\\.|(?!\3)[^\\\n]){0,1024})\3|([\"']?)([^\s\"']+))")

# scheme://user:password@host; a raw `/` cannot be in a password (RFC 3986 percent-encodes it), so host:port/path@x stays
_URL_USERINFO = re.compile(r"(\b[a-z][a-z0-9+.-]*://[^\s:/@]*:)([^\s@/]+)(@)", re.I)

_PROVIDER_TOKEN = re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_\w{20,}|glpat-[\w-]{20,}|xox[abprs]-[\w-]{10,}|"
                             r"AKIA[0-9A-Z]{16}|sk-[A-Za-z0-9_-]{20,})")


def redact(text: str) -> str:
    """Defense in depth, not detection: hide secret-named environment values (exact values only, not encoded ones),
    values assigned to secret-named variables, URL passwords and a few well-known provider token shapes."""
    values = {v for k, v in os.environ.items() if SECRET_NAME.search(k) and len(v) >= MIN_SECRET_LEN}
    for v in sorted(values, key=len, reverse=True):
        text = text.replace(v, "[REDACTED]")
    def assignment(m):
        q, value = (m.group(3), m.group(4)) if m.group(3) else (m.group(5), m.group(6))
        if not SECRET_NAME.search(m.group(1)):  # cmd="export API_TOKEN=..." still hides the inner assignment
            return m.group(1) + m.group(2) + q + _ASSIGNMENT.sub(assignment, value) + q if m.group(3) else m.group(0)
        if value == "[REDACTED]":
            return m.group(0)
        return m.group(1) + m.group(2) + q + "[REDACTED]" + (q if m.group(3) else "")
    text = _ASSIGNMENT.sub(assignment, text)
    text = _URL_USERINFO.sub(r"\1[REDACTED]\3", text)
    return _PROVIDER_TOKEN.sub("[REDACTED]", text)


def run_shell(command: str, cwd=None, timeout=None, env=None) -> tuple[int | None, str, bool]:
    """Run a criterion command through the shell, unsandboxed. Returns (exit code or None, stdout+stderr, timed_out).

    On timeout the shell's process group is killed (POSIX), or its process tree via taskkill /T (Windows); descendants that
    detach (setsid, re-parented or detached Windows processes) can survive. The call returns without waiting on stragglers.
    """
    timeout = EXEC_TIMEOUT if timeout is None else timeout
    kw = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt" else {"start_new_session": True}
    try:
        proc = subprocess.Popen(command, shell=True, cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                text=True, encoding="utf-8", errors="replace", **kw)
    except OSError as exc:
        return None, f"could not start the command: {exc}", False
    try:
        out, _ = proc.communicate(timeout=timeout)
        return proc.returncode, out or "", False
    except subprocess.TimeoutExpired as exc:
        partial = exc.output or ""
    if os.name == "nt":
        try:
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True, timeout=30)
        except (OSError, subprocess.TimeoutExpired):
            pass
        proc.kill()  # fallback when taskkill is missing or failed
    else:
        import signal
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    try:
        out, _ = proc.communicate(timeout=5)
        return None, out or "", True
    except subprocess.TimeoutExpired:
        # a detached process still holds the pipe; on Windows close() would block on communicate's reader thread
        if os.name != "nt":
            proc.stdout.close()
        return None, partial if isinstance(partial, str) else "", True


def run_criteria(criteria: list[dict], cwd, tail: int = 2000) -> list[dict]:
    """Run every criterion that has a command; the redacted output tail is kept, never the full output."""
    results = []
    for c in criteria:
        if not c.get("command"):
            continue
        t0 = time.monotonic()
        code, out, timed_out = run_shell(c["command"], cwd=cwd, timeout=c.get("timeout", 120))
        results.append({"id": c["id"], "command": c["command"], "exit_code": code if code is not None else -1,
                        "timed_out": timed_out, "duration_s": round(time.monotonic() - t0, 2),
                        "output_tail": redact(out)[-tail:]})
    return results
