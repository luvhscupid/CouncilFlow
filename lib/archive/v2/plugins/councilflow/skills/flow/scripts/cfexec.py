"""CouncilFlow exec: running criterion commands and observing the working tree.

The command check's shell runs, the start snapshot, the mutation probe and its fresh copies, and the tree hashes that
show what changed. Commands run unsandboxed with the user's permissions (see docs/technical/execution-model.md)."""
from __future__ import annotations

import json
import os
from pathlib import Path, PureWindowsPath
import re
import shutil
import subprocess
import tempfile
import time

from cfmutation import summary as mutation_summary  # noqa: E402
from cfcore import (  # noqa: E402
    _fail, _has_cmd, _ledger_append, _load, any_command, _latest, _load_or_empty, _norm, _paths, _run_root,
    _set_aside, _sha, _try, file_sha, risk_rules, sensitive,
)


START_NOTICE = ("`cf.py check` and `cf.py mutate` run these commands through the shell with your privileges, the full "
                "environment and network access, unsandboxed; the host permission prompt shows only the cf.py call.")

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


def _redact(text: str) -> str:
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


def _run_shell(command: str, cwd=None, timeout=None, env=None) -> tuple[int | None, str, bool]:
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


def _again(d: Path, kind: str) -> list[str]:
    """`cf.py check|mutate --again`: set the attempt's result aside (kept under rejected/ and in the ledger) so it can run
    on a tree that has changed since. A result is never rerun on the same tree, so a failing or flaky one is not re-rolled."""
    n = _latest(d)
    label = "check" if kind == "check" else "mutate"
    if not n or not _paths(d, n)[kind].is_file():
        return [f"nothing to run again: there is no {kind}-a{n}.json; run `cf.py {label}`"]
    p = _paths(d, n)
    if p["verdict"].exists():
        return [f"{p['verdict'].name} exists: the evidence of a verified attempt cannot be replaced; retry instead"]
    old = _load_or_empty(p[kind])
    ignore = _load_or_empty(p["check"]).get("outputs") or ()
    if not isinstance(old.get("tree"), dict) or not _tree_diff(old["tree"], _tree_state(_run_root(d)), ignore):
        return [f"the working tree has not changed since {p[kind].name} ran; a {kind} result is never rerun on the same tree"]
    _set_aside(d, p[kind], kind, n)
    return []


def _git(root: Path, *args) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True)


def repo_state(cwd: Path, ignored: bool = False) -> dict | None:
    """The repository's working state: canonical root, HEAD, and a sha256 (None if deleted) for every path that differs
    from HEAD: staged, unstaged, deleted and untracked non-ignored files of any type; a rename shows as a deletion plus an
    addition. Ignored files follow git's own exclude rules. None outside a git repository or when git fails.
    Submodule contents are not inspected (a submodule shows only as its gitlink path)."""
    try:
        top = _git(cwd, "rev-parse", "--show-toplevel")
        if top.returncode != 0:
            return None
        root = Path(top.stdout.decode("utf-8", "replace").strip()).resolve()
        head = _git(root, "rev-parse", "--verify", "--quiet", "HEAD^{commit}")
        head = head.stdout.decode().strip() if head.returncode == 0 else None
        runs = [_git(root, "diff", "--name-only", "--no-renames", "-z", "HEAD", "--"),
                _git(root, "diff", "--cached", "--name-only", "--no-renames", "-z", "HEAD", "--")] if head else \
            [_git(root, "ls-files", "--cached", "-z")]  # no commit yet: everything staged differs
        runs.append(_git(root, "ls-files", "--others", "--exclude-standard", "-z"))
        ign = _git(root, "ls-files", "--others", "--ignored", "--exclude-standard", "--directory", "-z") if ignored else None
    except OSError:
        return None
    if any(r.returncode != 0 for r in runs + ([ign] if ign else [])):
        return None
    names = {n for r in runs for n in r.stdout.decode("utf-8", "replace").split("\0") if n}
    files = {n: file_sha(root / n) if (root / n).is_file() and not (root / n).is_symlink() else None for n in sorted(names)}
    out = {"root": str(root), "head": head, "files": files}
    if ign is not None:
        out["ignored"] = sorted(n for n in ign.stdout.decode("utf-8", "replace").split("\0") if n)
    return out


def state_id(state: dict) -> str:
    """One hash for root + HEAD + every differing file's content; equal ids mean the same working state."""
    core = {"root": os.path.normcase(state["root"]), "head": state["head"], "files": state["files"]}
    return _sha(json.dumps(core, sort_keys=True, separators=(",", ":")).encode("utf-8"))


def start_snapshot(cwd: Path) -> dict | None:
    """The working tree as `cf.py start` found it, before any Worker ran (repo_state plus ignored paths by name, ignored
    directories collapsed). Every file not listed equals HEAD, so it costs nothing to record."""
    st = repo_state(cwd, ignored=True)
    return {"schema": "cf-start-snapshot-2", **st} if st else None


START_FILES = "start-files"  # run-dir folder: content of files that already differed at start, named by sha256

START_FILE_CAP, START_FILES_CAP = 2_000_000, 20_000_000  # bytes per file, bytes in all; bigger files stay doubtful


def store_start_files(snap: dict, d: Path) -> int:
    """Keep the content of each file that already differed from HEAD at `cf.py start` (the user's own uncommitted work),
    so the mutation check can put exactly that content back instead of calling the file doubtful (plan 6.1, reviewer A
    F8). Each copy is named by its sha256 and checked against it before use; files over the caps are not kept."""
    root, out, total = Path(snap["root"]), Path(d) / START_FILES, 0
    for name, sha in snap["files"].items():
        t = root / name
        if sha is None or not t.is_file() or t.is_symlink():
            continue
        size = t.stat().st_size
        if size > START_FILE_CAP or total + size > START_FILES_CAP:
            continue
        data = t.read_bytes()
        if _sha(data) != sha:  # changed between the hash and the read: not the state at start
            continue
        out.mkdir(parents=True, exist_ok=True)
        (out / sha).write_bytes(data)
        total += size
    return total


def _start_content(d: Path | None, sha: str | None):
    """The stored start content for sha, or None when it was not kept or no longer matches its name."""
    if d is None or not sha or not re.fullmatch(r"[0-9a-f]{64}", sha):
        return None
    p = Path(d) / START_FILES / sha
    if not p.is_file():
        return None
    data = p.read_bytes()
    return data if _sha(data) == sha else None


def _snapshot_for(d: Path, repo) -> dict | None:
    """start-snapshot.json when it describes this repository root, else None (another root's state proves nothing)."""
    snap = _try(d / "start-snapshot.json")
    ok = isinstance(snap, dict) and snap.get("schema") == "cf-start-snapshot-2" and isinstance(snap.get("files"), dict) \
        and isinstance(snap.get("ignored"), list) and all(isinstance(e, str) for e in snap["ignored"]) \
        and os.path.normcase(str(snap.get("root"))) == os.path.normcase(str(Path(repo).resolve()))
    return snap if ok else None


# Tool caches that running tests or checks write next to the code; never source the Worker meant to change.
# shortcut: a Worker could in principle plant a stale __pycache__ entry; acceptable against mistakes, not against an
# adversarial Worker (see docs/technical/trust-model.md); narrow the list if that threat model changes.
CACHE_DIRS = {"__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache"}


def scope_changes(d: Path, cwd=".") -> tuple[list[str] | None, str | None, str | None]:
    """Paths changed since `cf.py start` (added, edited, deleted, either side of a rename), from git and the disk, never from
    the Worker's report. Files already dirty at start count only if their content changed again. Returns (paths, None, root),
    or (None, why, None) when the start snapshot or the repository state cannot vouch for the comparison: fail closed.
    Ignored paths are compared by name, and only sensitive ones (risk-rule paths: secrets, keys, .env, ...) count when
    new: caches such as __pycache__ appear on every test run. An edit inside an ignored path that existed at start, or a
    new non-sensitive ignored path, is not seen (hashing every ignored file, e.g. node_modules, is not affordable)."""
    st = repo_state(Path(cwd), ignored=True)
    if st is None:
        return None, "the repository state cannot be determined (no git repository or git failed)", None
    snap = _snapshot_for(d, st["root"])
    if snap is None:
        return None, ("start-snapshot.json is missing, malformed or for another repository root, so owner changes cannot be "
                      "told from the Worker's; `cf.py start` must run in the repository root before the Worker"), None
    committed = set()
    if snap.get("head") and snap["head"] != st["head"]:
        r = _git(Path(st["root"]), "diff", "--name-only", "--no-renames", "-z", snap["head"], "HEAD", "--")
        if r.returncode != 0:
            return None, f"cannot compare HEAD with the start commit {snap['head']}", None
        committed = {n for n in r.stdout.decode("utf-8", "replace").split("\0") if n}
    root = Path(st["root"])
    def disk(f):
        return file_sha(root / f) if (root / f).is_file() and not (root / f).is_symlink() else None
    changed = {f for f in committed | set(st["files"]) if f not in snap["files"]}
    changed |= {f for f, h in snap["files"].items() if disk(f) != h}
    try:
        rules = risk_rules(root)[1]
    except (OSError, ValueError, KeyError, TypeError) as exc:
        return None, f"the risk rules cannot be read to check new ignored files: {exc}", None
    changed |= {f.rstrip("/") for f in set(st["ignored"]) - set(snap["ignored"]) if sensitive(f.rstrip("/"), rules)}
    # files the criterion commands rewrote during `cf.py check` (same shape, so a new timestamped log matches too) and
    # CouncilFlow's own run files are not the Worker's changes
    shapes = {_output_shape(o) for c in Path(d).glob("check-a*.json") for o in (_try(c) or {}).get("outputs") or []
              if isinstance(o, str)}
    return sorted(f for f in changed if not CACHE_DIRS & set(f.split("/")) and f.split("/")[0] != ".councilflow"
                  and _output_shape(f) not in shapes), None, st["root"]


def scope_errors(d: Path, packet: dict, cwd=".") -> tuple[list[str], list[str]]:
    """(errors, out-of-scope paths): every actual change must be a declared write; declared writes must stay inside."""
    changed, why, root = scope_changes(d, cwd)
    if changed is None:
        return [why], []
    root = Path(root)
    writes = {_norm(w) for w in packet.get("writes", [])}
    errors = [f"declared write {w!r} resolves outside the repository (symlink)" for w in sorted(writes)
              if not (root / w).resolve().is_relative_to(root.resolve())]
    outside = [f for f in changed if f not in writes]
    if outside:
        errors.append(f"changed outside the declared writes: {', '.join(outside)}")
    return errors, outside


def mutation_probe(root: Path, base: str, changed: list, criteria: list[dict], snapshot: dict | None = None,
                   earlier: list = (), run_dir: Path | None = None) -> dict:
    """Run each criterion command on a copy of root whose changed files are reverted to `base`.

    A command that still exits 0 there cannot tell the change apart from no change (`discriminates: false`). A row that
    could not show either (`discriminates: null`: a copy could not be prepared, the control run failed or timed out, the
    reverted run timed out, or the command names the repository's absolute path) carries `needs_guard: true`; both block a
    PASS without regression_guard. `invalid_report` means the Worker's changed_files cannot drive the probe.
    `snapshot` is the tree recorded by `cf.py start` (start_snapshot). A listed file unchanged since then is not the Worker's
    change (invalid_report). A listed file whose state at start already differed from base (staged, edited, untracked,
    ignored) is `doubtful`: deleting or reverting it must not be what makes a command fail (see _probe_copy). When the
    start content was kept (store_start_files in `run_dir`), the file is reverted to that start content instead, which is exactly "without the Worker", and it is not doubtful. Without a
    snapshot every listed file absent from base is doubtful.
    `earlier` lists files from earlier attempts' reports: they are reverted too, and one that no longer qualifies is
    skipped instead of invalidating this attempt's report.
    This proves only that a command can fail, not that the Verifier judged the criterion correctly.
    """
    def unavailable(reason):
        return {"status": "unavailable", "reason": reason, "reverted": [], "criteria": []}

    def invalid(reason):
        return {"status": "invalid_report", "reason": reason, "reverted": [], "criteria": []}
    root = Path(root).resolve()
    try:
        if _git(root, "rev-parse", "--show-toplevel").returncode != 0:
            return unavailable(f"{root} is not inside a git repository")
    except OSError:
        return unavailable("git is not installed or not on PATH")
    if _git(root, "rev-parse", "--verify", "--quiet", f"{base}^{{commit}}").returncode != 0:
        # a typo, not an environment: nothing is written, so the Lead can rerun with the right --base
        return {"status": "invalid_base", "reason": f"base {base!r} is not a commit in this repository (pass --base REF)",
                "reverted": [], "criteria": []}
    errors = _changed_file_errors(changed)
    if errors:
        return invalid("; ".join(errors))
    in_base = _git(root, "ls-tree", "-r", "-z", "--full-tree", base).stdout.decode("utf-8", "replace").split("\0")
    staged = _git(root, "ls-files", "-s", "-z").stdout.decode("utf-8", "replace").split("\0")
    gitlinks = {e.split("\t", 1)[1] for e in in_base + staged if e.startswith("160000 ") and "\t" in e}
    base_names = {e.split("\t", 1)[1].casefold(): e.split("\t", 1)[1] for e in in_base if "\t" in e}
    snap_files = snapshot.get("files", {}) if snapshot else {}
    snap_fold = {n.casefold(): n for n in snap_files}
    old, doubtful = {}, set()
    def take(f):
        """Record f's base content in `old`, or return why it cannot be reverted."""
        t = root / f
        if not t.resolve().is_relative_to(root):  # through a symlinked directory or a symlink itself
            return f"changed file {f!r} resolves outside the repository through a symlink"
        if t.is_dir():
            return f"changed entry {f!r} is a directory; list the files the Worker changed"
        if os.path.lexists(t) and not _exact_name(root, f):  # CALC.PY or calc.py. would alias calc.py on Windows/macOS
            return (f"changed file {f!r} does not match the name on disk exactly (letter case, trailing dot or space); "
                           "list each file under its real name")
        if any(f == g or f.startswith(g + "/") for g in gitlinks):
            return f"changed file {f!r} is inside a git submodule; the mutation check reverts only this repository's files"
        r = _git(root, "cat-file", "--filters", f"{base}:./{f}")  # checkout filters, so CRLF checkouts compare equal
        old[f] = r.stdout if r.returncode == 0 else None  # None: the file does not exist in base
        if old[f] is None and base_names.get(f.casefold(), f) != f:
            return (f"changed file {f!r} differs only in letter case from {base_names[f.casefold()]!r} in {base}; a case "
                           "rename would read as a new file, so list the real change")
        now = file_sha(t) if t.is_file() else None
        if (t.read_bytes() if t.is_file() else None) == old[f]:
            return (f"changed file {f!r} does not differ from {base}: it was not changed, does not exist, or the change "
                           "is already committed (then rerun with --base <commit before the change>)")
        base_sha = _sha(old[f]) if old[f] is not None else None
        if snapshot is None:
            if old[f] is None:
                doubtful.add(f)
            return None
        at_start = snap_fold.get(f.casefold())  # a case rename of a pre-existing file is still that file
        if at_start is not None:
            start_sha = snap_files[at_start]
        elif snapshot.get("head"):  # not listed: the file was exactly as in the start HEAD (or absent from it)
            h = _git(root, "cat-file", "--filters", f"{snapshot['head']}:./{f}")
            start_sha = _sha(h.stdout) if h.returncode == 0 else None
        else:
            start_sha = None
        if start_sha == now:  # also a file already deleted (or absent) at start that is still gone
            return (f"changed file {f!r} is unchanged since `cf.py start`, so it is not the Worker's change "
                           f"(if the change was committed before the run started, rerun with --base)")
        if any(f == e.rstrip("/") or f.startswith(e.rstrip("/") + "/") for e in snapshot["ignored"]):
            doubtful.add(f)  # ignored at start: its content was never recorded
        elif start_sha != base_sha:
            kept = _start_content(run_dir, start_sha) if at_start is not None else None
            if kept is not None:
                old[f] = kept  # the user's own content before the Worker ran
            else:  # not kept (too big, a symlink, deleted at start) or committed differently: unknown start state
                doubtful.add(f)  # staged, edited, untracked, ignored or committed differently before the Worker ran
        return None

    own = list(dict.fromkeys(_norm(x) for x in changed))
    for f in own + [e for e in dict.fromkeys(_norm(x) for x in earlier) if e not in own]:
        why = take(f)
        if why:
            old.pop(f, None)
            doubtful.discard(f)
            if f in own:
                return invalid(why)
    try:
        res = _probe_copy(root, old, criteria, doubtful)
    except Exception as exc:  # an ordinary failure is recorded, never counted as a probe that ran; it still needs a guard
        return {"status": "error", "reason": f"{type(exc).__name__}: {exc}", "reverted": [], "criteria": []}
    res["unreported_changes"] = _unreported(root, base, old)
    return res


def _changed_file_errors(files) -> list[str]:
    """Shape rules for a Worker's changed_files when a mutation check depends on them (no filesystem access)."""
    if not isinstance(files, list) or not files:
        return ["changed_files is empty: the mutation check reverts exactly the files the Worker lists"]
    errors, seen = [], set()
    for x in files:
        if not isinstance(x, str) or not x.strip() or x != x.strip() or "\x00" in x:
            errors.append(f"changed file {x!r} must be a non-empty path without surrounding whitespace")
            continue
        f = _norm(x)
        if f.startswith("/") or ":" in f or PureWindowsPath(x).drive:
            errors.append(f"changed file {x!r} must be relative to the repository root (no drive or leading slash)")
        elif any(part in ("", ".", "..") for part in f.split("/")):
            errors.append(f"changed file {x!r} must be a plain path inside the repository (no '..', '.', empty part or trailing slash; list files, not a directory)")
        elif f in seen:
            errors.append(f"changed file {x!r} is listed twice")
        seen.add(f)
    return errors


def _exact_name(root: Path, f: str) -> bool:
    """Every part of f appears byte-for-byte in its parent's listing (case-insensitive file systems resolve aliases)."""
    p = root
    for part in f.split("/"):
        try:
            if part not in os.listdir(p):
                return False
        except OSError:
            return False
        p = p / part
    return True


def _unreported(root: Path, base: str, old: dict) -> list[str]:
    """Files that differ from base but are not in the report: shown to the Verifier, never fatal (the tree may hold the
    user's own unrelated edits). Omitting a changed file only keeps it unreverted, which cannot help a command discriminate."""
    tracked = _git(root, "diff", "--name-only", "--relative", "-z", base, "--")
    untracked = _git(root, "ls-files", "--others", "--exclude-standard", "-z")
    names = {n for r in (tracked, untracked) if r.returncode == 0
             for n in r.stdout.decode("utf-8", "replace").split("\0") if n
             and n.split("/")[0] != ".councilflow" and "__pycache__" not in n.split("/")}  # run files and bytecode
    return sorted(names - set(old))[:50]


GIT_LOCATORS = ("GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE", "GIT_OBJECT_DIRECTORY",
                "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_NAMESPACE", "GIT_DISCOVERY_ACROSS_FILESYSTEM")


def _copy_env(tmp: Path) -> dict:
    """The environment for a command in a probe copy: git may neither be pointed at another repository nor climb out of tmp."""
    env = {k: v for k, v in os.environ.items() if k.upper() not in GIT_LOCATORS}
    env["GIT_CEILING_DIRECTORIES"] = str(tmp)  # the copy is tmp/repo; git stops before entering tmp
    return env


def _revert(work: Path, old: dict) -> None:
    for f, content in old.items():
        t = work / f
        if not t.parent.resolve().is_relative_to(work.resolve()):  # a symlinked directory must not lead outside the copy
            raise ValueError(f"changed file {f!r} resolves outside the copy through a symlink")
        if t.is_symlink():
            t.unlink()
        if content is None:
            if t.is_file():
                t.unlink()
        else:
            t.parent.mkdir(parents=True, exist_ok=True)
            t.write_bytes(content)


COPY_SKIP = (".git", ".councilflow", "__pycache__")


def _tree_files(root: Path, also=()) -> list[str]:
    """What a probe copy holds: tracked files plus untracked files git does not ignore (plan 6.2), and every file in
    `also` (the reverted files, which may be ignored ones). Ignored build output such as node_modules is left out, so a
    copy costs the size of the source, not of the dependencies; a command that needs ignored files runs without them."""
    r = _git(root, "ls-files", "--cached", "--others", "--exclude-standard", "-z")
    if r.returncode != 0:
        raise OSError(f"git ls-files failed: {r.stderr.decode('utf-8', 'replace').strip()}")
    names = [n for n in r.stdout.decode("utf-8", "replace").split("\0") if n] + [str(f) for f in also]
    return [n for n in dict.fromkeys(names) if not any(p in COPY_SKIP for p in n.split("/"))]


def _copy_into(root: Path, work: Path, files: list[str]) -> None:
    """Copy the listed paths of root into work, symlinks as symlinks; a listed directory (a submodule) is copied whole
    without its .git. A path that no longer exists (deleted in the working tree) is skipped."""
    work.mkdir(parents=True)
    for n in files:
        src, dst = root / n, work / n
        if not src.resolve().is_relative_to(root) and not src.is_symlink():
            continue  # under a symlinked directory that leads outside: the link itself is copied as a link
        if src.is_symlink():
            dst.parent.mkdir(parents=True, exist_ok=True)
            if not os.path.lexists(dst):
                os.symlink(os.readlink(src), dst)
        elif src.is_dir():
            shutil.copytree(src, dst, symlinks=True, ignore=shutil.ignore_patterns(*COPY_SKIP), dirs_exist_ok=True)
        elif src.is_file():
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)


def _fresh_run(root: Path, command: str, old: dict | None, timeout: int | None = None, files: list | None = None) -> dict:
    """One command in its own fresh copy of root (reverted to `old` when given), so no run sees another run's files."""
    tmp = Path(tempfile.mkdtemp(prefix="cf-mutation-")).resolve()
    work = tmp / "repo"
    out = {"exit": None, "timed_out": False, "setup_error": None, "output": ""}
    try:
        # tracked plus untracked-not-ignored files only (plan 6.2); still two or more copies per command
        _copy_into(root, work, files if files is not None else _tree_files(root, old or ()))
        if old is not None:
            _revert(work, old)
    except Exception as exc:
        out["setup_error"] = f"{type(exc).__name__}: {exc}"
    else:
        out["exit"], out["output"], out["timed_out"] = _run_shell(command, cwd=work, timeout=timeout, env=_copy_env(tmp))
    shutil.rmtree(tmp, ignore_errors=True)
    out["leftover"] = str(tmp) if tmp.exists() else None  # e.g. a file a killed process still holds open on Windows
    return out


TEST_DIRS = ("tests", "test", "__tests__", "spec", "specs")

# files that decide which tests run and how: switching a test off here is a test change, not a code change
RUNNER_FILES = {"conftest.py", "pytest.ini", "tox.ini", "setup.cfg", "pyproject.toml", "noxfile.py", ".coveragerc",
                "package.json", "makefile", "gnumakefile", "justfile", "phpunit.xml", "phpunit.xml.dist"}

RUNNER_PATTERN = r"^(?:(?:jest|vitest|karma|playwright|cypress|mocha|ava)\.conf(?:ig)?\.[^.]+|\.mocharc(?:\.[^.]+)?)$"


def _is_test_file(f: str) -> bool:
    """A test or a test-runner setting by its path: under a tests/ directory, named test_*, *_test.*, *.test.* or
    *.spec.*, or one of the files that choose which tests run (pytest.ini, setup.cfg, package.json, jest.config.js, ...)."""
    parts = _norm(f).split("/")
    name = parts[-1].lower()
    return any(p.lower() in TEST_DIRS for p in parts[:-1]) or name.startswith("test_") or name in RUNNER_FILES \
        or bool(re.search(r"(_test|\.test|\.spec)\.[^.]+$", name)) or bool(re.match(RUNNER_PATTERN, name))


def _probe_copy(root: Path, old: dict, criteria: list[dict], doubtful: set) -> dict:
    """Per command: a control run on a fresh unreverted copy, then a run on a fresh reverted copy. Only control 0 plus a
    reverted exit code is conclusive; every other row is inconclusive and needs a regression guard."""
    def canon(s):  # one separator, no doubled or `/./` segments, case-folded on Windows
        s = re.sub(r"/(?:\./)+", "/", re.sub(r"/+", "/", s.replace("\\", "/")))
        return s.lower() if os.name == "nt" else s
    own_path = canon(root.as_posix())
    # `doubtful`: files whose pre-Worker state already differed from base; reverting them must not be what makes a command fail
    kept_revert = {f: c for f, c in old.items() if f not in doubtful}
    files = _tree_files(root, old)  # one listing for every copy of this probe

    def tests_of(c):  # reverted files that are tests: by path shape, or named in the criterion's command
        cmd = c["command"].replace("\\", "/")
        return {f for f in old if _is_test_file(f) or re.search(r"(?<![\w.-])(?:\./)?" + re.escape(f) + r"(?![\w/-])", cmd)}
    rows, leftovers = [], []
    for c in criteria:
        row = {"id": c["id"], "command": c["command"], "control_exit": None, "baseline_exit": None, "discriminates": None}
        # advisory, not containment: other spellings (env vars, `..`, short names) and other absolute paths still reach out
        if own_path in canon(c["command"]):
            row["reason"] = "not run: the command contains the repository's absolute path, so it would act on the real tree"
        else:
            ctl = _fresh_run(root, c["command"], None, c.get("timeout"), files=files)
            leftovers.append(ctl["leftover"])
            row["control_exit"] = ctl["exit"]
            if ctl["setup_error"]:
                row["reason"] = f"inconclusive: the control copy could not be prepared ({ctl['setup_error']})"
            elif ctl["timed_out"]:
                row["reason"] = "inconclusive: the control run on the unreverted copy timed out"
            elif ctl["exit"] is None:
                row["reason"] = "inconclusive: the control run could not start"
            elif ctl["exit"] != 0:
                tail = _redact(ctl["output"]).strip()[-200:]
                row["reason"] = f"inconclusive: the control run on the unreverted copy exited {ctl['exit']}, not 0" + (f": {tail}" if tail else "")
            else:
                rev = _fresh_run(root, c["command"], old, c.get("timeout"), files=files)
                leftovers.append(rev["leftover"])
                row["baseline_exit"] = rev["exit"]
                if rev["setup_error"]:
                    row["reason"] = f"inconclusive: the reverted copy could not be prepared ({rev['setup_error']})"
                elif rev["exit"] is None:  # a hang is not evidence that the command fails, but it cannot show the change
                    row["reason"] = "inconclusive: the run with the change reverted " + ("timed out" if rev["timed_out"] else "could not start")
                elif rev["exit"] != 0 and doubtful:
                    # the change discriminates only if the revert still fails with the doubtful files left in place
                    kept = _fresh_run(root, c["command"], kept_revert, c.get("timeout"), files=files) if kept_revert else ctl
                    leftovers.append(kept.get("leftover") if kept is not ctl else None)
                    row["new_files_kept_exit"] = None if kept["setup_error"] else kept["exit"]
                    if isinstance(row["new_files_kept_exit"], int) and row["new_files_kept_exit"] != 0:
                        row["discriminates"] = True
                    else:
                        row["reason"] = ("inconclusive: the command fails only when these files are reverted or deleted: "
                                         f"{', '.join(sorted(doubtful))}; they already differed from the base when `cf.py start` "
                                         "ran (or no start-snapshot.json for this repository shows otherwise)")
                else:
                    row["discriminates"] = rev["exit"] != 0
                if row["discriminates"] is True and tests_of(c):
                    # a failing revert proves nothing when it only drops the Worker's own test: the code change must
                    # make the difference with the Worker's tests kept (plan task 1.1)
                    code_only = {f: v for f, v in kept_revert.items() if f not in tests_of(c)}
                    row["code_changed"] = bool(code_only)
                    if code_only:
                        co = _fresh_run(root, c["command"], code_only, c.get("timeout"), files=files)
                        leftovers.append(co["leftover"])
                        row["code_only_exit"] = None if co["setup_error"] or co["timed_out"] else co["exit"]
                    else:
                        row["code_only_exit"] = ctl["exit"]  # nothing but tests changed: the code-only revert is the control
                    if row["code_only_exit"] == 0:
                        row["discriminates"] = False
                        row["reason"] = ("only the Worker's test changed: with the code reverted and the Worker's tests "
                                         f"({', '.join(sorted(tests_of(c)))}) kept, the command still passes"
                                         + ("" if code_only else "; the change touches tests only"))
                    elif row["code_only_exit"] is None:
                        row["discriminates"] = None
                        row["reason"] = "inconclusive: the run with only the code reverted (tests kept) did not finish"
        if row["discriminates"] is None:
            row["reason"] += "; a PASS needs regression_guard"
            row["needs_guard"] = True
        rows.append(row)
    out = {"status": "ran", "reason": "", "reverted": list(old), "criteria": rows}
    if any(leftovers):
        out["cleanup_leftovers"] = [x for x in leftovers if x]  # recorded, not hidden; the results above do not depend on them
    return out


def _reported_files(d: Path, last: int) -> list[str]:
    """Plain repo-relative paths from the Worker reports of attempts 1..last."""
    out = []
    for k in range(1, last + 1):
        files = _load_or_empty(_paths(d, k)["report"]).get("changed_files")
        out += [_norm(f) for f in files if not _changed_file_errors([f])] if isinstance(files, list) else []
    return list(dict.fromkeys(out))


def _tree_hashes(root, names) -> dict:
    return {f: file_sha(Path(root) / f) if (Path(root) / f).is_file() else None for f in names}


def _tree_state(root) -> dict | None:
    """The whole working tree as git sees it: the HEAD commit plus a sha256 (None if deleted) of every file that differs
    from HEAD or is untracked and not ignored, except run files (.councilflow/) and __pycache__. Two equal states mean
    nothing a later `end verified` could rely on has changed. None outside a git repository."""
    try:
        if _git(Path(root), "rev-parse", "--show-toplevel").returncode != 0:
            return None
        head = _git(Path(root), "rev-parse", "--verify", "--quiet", "HEAD^{commit}")
        st = _git(Path(root), "status", "--porcelain", "-z", "--untracked-files=all", "--no-renames")
    except OSError:
        return None
    if st.returncode != 0:
        return None
    names = []
    for entry in st.stdout.decode("utf-8", "replace").split("\0"):
        name = entry[3:] if len(entry) > 3 else ""
        parts = name.split("/")
        if name and parts[0] != ".councilflow" and "__pycache__" not in parts:
            names.append(name)
    return {"head": head.stdout.decode().strip() if head.returncode == 0 else None,
            "files": _tree_hashes(root, sorted(set(names)))}


def _tree_files_moved(old: dict | None, new: dict | None) -> list[str]:
    """Files whose state differs between two _tree_state results (no HEAD comparison)."""
    a, b = (old or {}).get("files") or {}, (new or {}).get("files") or {}
    return sorted(f for f in set(a) | set(b) if a.get(f, "<clean>") != b.get(f, "<clean>"))


def _tree_diff(old: dict, new: dict | None, ignore=()) -> list[str]:
    """What differs between two _tree_state results, for an error message. `ignore`: files a command criterion itself
    rewrites (recorded by `cf.py check` as its outputs), so rerunning the commands does not count as a change."""
    if new is None:
        return ["the repository can no longer be read"]
    out = [f"HEAD moved from {str(old.get('head'))[:12]} to {str(new.get('head'))[:12]}"] if old.get("head") != new["head"] else []
    skip = set(ignore or ())
    shapes = {_output_shape(f) for f in skip}
    added = set((new.get("files") or {})) - set((old.get("files") or {}))
    # a new file shaped like an output the check recorded (out-1712.log next to out-1699.log) is the commands writing a
    # uniquely named file again when the Verifier reruns them; a new test or runner file never counts as one (reviewer B, F3)
    return out + [f for f in _tree_files_moved(old, new) if f not in skip
                  and not (f in added and not _is_test_file(f) and _output_shape(f) in shapes)]


def _output_shape(f: str) -> tuple:
    """A file's directory, extension and name with its digit runs (timestamps, counters, pids) removed."""
    parent, _, name = f.rpartition("/")
    stem, dot, ext = name.rpartition(".") if "." in name.lstrip(".") else (name, "", "")
    return parent, re.sub(r"\d+", "#", stem), ext


def run_check(run_dir, again=False) -> int:
    from cfgates import next_action  # gates sit above this module
    d = Path(run_dir)
    if again and (errors := _again(d, "check")):
        return _fail(errors)
    act = next_action(d)
    if act["action"] == "dispatch_verifier" and not any_command(_load(_paths(d, act["attempt"])["packet"])):
        packet = _load(_paths(d, act["attempt"])["packet"])
        print(json.dumps({"needs_verifier": True, "criteria": [c["id"] for c in packet["criteria"] if not str(c.get("command", "")).strip()]}))
        return 0
    if act["action"] != "run_check":
        return _fail([f"cannot run the command check now: next action is {act['action']}"] + list(act.get("errors", [])))
    n = act["attempt"]
    p = _paths(d, n)
    packet = _load(p["packet"])
    results, corrections = [], []
    root = _run_root(d)
    before = _tree_state(root)
    for c in (c for c in packet["criteria"] if _has_cmd(c)):  # prose criteria are the Verifier's alone
        code, output, timed_out = _run_shell(c["command"], timeout=c.get("timeout"))
        code = -1 if code is None else code
        ok = code == 0 and not timed_out
        # redact the whole output before the tail cut so a cut cannot leave part of a secret behind
        tail = f"timeout after {c.get('timeout') or EXEC_TIMEOUT}s" if timed_out else _redact(output).strip()[-300:]
        evidence = tail if timed_out else f"exit {code}: {tail}"
        results.append({"id": c["id"], "command": c["command"], "exit": code, "result": "pass" if ok else "fail", "evidence": evidence})
        if not ok:
            corrections.append({"criterion": c["id"], "command": c["command"], "output": tail})
    out = {"schema": "cf-check-1", "task_id": packet["task_id"], "attempt": n, "kind": "command_check",
           "verified_by": "cf.py check", "independent": False, "result": "FAIL" if corrections else "PASS",
           "cwd": str(Path.cwd().resolve()), "criteria": results, "corrections": corrections,
           "packet_sha256": file_sha(p["packet"]), "report_sha256": file_sha(p["report"]),
           # the tree the commands ran on, and the files they rewrote themselves (ignored by later tree comparisons)
           "tree": before, "outputs": _tree_files_moved(before, _tree_state(root)) if before is not None else []}
    with open(p["check"], "x", encoding="utf-8", newline="\n") as fh:  # one command check per attempt, never overwritten
        fh.write(json.dumps(out, indent=2, ensure_ascii=False) + "\n")
    _ledger_append(d, {"kind": "check", "attempt": n, "sha256": file_sha(p["check"]), "result": out["result"],
                       "ts": round(time.time(), 3)})
    print(json.dumps({"result": out["result"], "check_file": str(p["check"]), "independent": False,
                      "criteria": [{"id": r["id"], "result": r["result"]} for r in results]}))
    return 0


def run_mutation(run_dir, repo=".", base="HEAD", again=False) -> int:
    from cfgates import next_action  # gates sit above this module
    d = Path(run_dir)
    if again and (errors := _again(d, "mutation")):
        return _fail(errors)
    act = next_action(d)
    if act["action"] != "run_mutation":
        return _fail([f"cannot run the mutation check now: next action is {act['action']}"] + list(act.get("errors", [])))
    n = act["attempt"]
    p = _paths(d, n)
    packet, report = _load(p["packet"]), _load(p["report"])
    tree = _tree_state(Path(repo).resolve())  # the tree the copies were made from
    res = mutation_probe(Path(repo), base, report["changed_files"], [c for c in packet["criteria"] if _has_cmd(c)],
                         _snapshot_for(d, repo), _reported_files(d, n - 1), run_dir=d)
    if res["status"] == "invalid_report":  # nothing is written: the report must be fixed, so a later probe sees the new one
        return _fail([f"{p['report'].name}: changed_files cannot drive the mutation check: {res['reason']}",
                      "have the Worker report exactly the files it changed, then rerun `cf.py mutate`"])
    if res["status"] == "invalid_base":
        return _fail([res["reason"]])
    out = {"schema": "cf-mutation-1", "task_id": packet["task_id"], "attempt": n, **res, "base": base,
           "packet_sha256": file_sha(p["packet"]), "report_sha256": file_sha(p["report"]), "tree": tree}
    with open(p["mutation"], "x", encoding="utf-8", newline="\n") as fh:  # one mutation check per attempt, never overwritten
        fh.write(json.dumps(out, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps({"status": out["status"], "reason": out["reason"], "mutation_file": str(p["mutation"]),
                      "summary": mutation_summary(out, None, packet), "unreported_changes": out.get("unreported_changes", []),
                      "criteria": [{"id": r["id"], "discriminates": r["discriminates"], "needs_guard": bool(r.get("needs_guard"))}
                                   for r in out["criteria"]]}))
    return 0
