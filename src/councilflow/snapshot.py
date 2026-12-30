"""Start snapshot and changes since start (05-spec §3).

In scope: working-tree content of tracked and untracked non-ignored files, git index entries, HEAD and the current
branch. Not in scope: other refs, stash, reflog, config, hooks, ignored paths (except new sensitive ones), files outside
the repository root.
"""
from __future__ import annotations

import fnmatch
import os
from pathlib import Path
import subprocess

from .state import EnvProblem, file_sha, now, sha

SCHEMA = "cf3-start-snapshot-1"
START_FILE_CAP, START_FILES_CAP = 2_000_000, 20_000_000  # bytes per file, bytes in all; bigger files are not kept
CACHE_DIRS = {"__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache"}  # written by test runs, never the Worker's work
SENSITIVE = (".env*", "*.pem", "*.key", "secrets*")


def git(root: Path, *args, input_: bytes | None = None) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(["git", "-C", str(root), *args], capture_output=True, input=input_)
    except OSError as exc:
        raise EnvProblem(f"git is not available: {exc}")


def _names(r: subprocess.CompletedProcess) -> list[str]:
    return [n for n in r.stdout.decode("utf-8", "replace").split("\0") if n]


def repo_root(cwd: Path) -> Path:
    r = git(cwd, "rev-parse", "--show-toplevel")
    if r.returncode != 0:
        raise EnvProblem(f"{cwd} is not inside a git repository; CouncilFlow needs git to tell your changes from the Worker's")
    return Path(r.stdout.decode("utf-8", "replace").strip()).resolve()


def _ok(r: subprocess.CompletedProcess, what: str) -> subprocess.CompletedProcess:
    if r.returncode != 0:
        raise EnvProblem(f"git failed reading {what}: {r.stderr.decode('utf-8', 'replace').strip()}")
    return r


def index_entries(root: Path) -> list[list]:
    out = []
    for rec in _names(_ok(git(root, "ls-files", "-s", "-z"), "the index")):
        meta, path = rec.split("\t", 1)
        mode, blob, stage = meta.split()
        out.append([mode, blob, int(stage), path])
    return out


def head_state(root: Path) -> dict:
    head = git(root, "rev-parse", "--verify", "--quiet", "HEAD^{commit}")
    ref = git(root, "symbolic-ref", "-q", "HEAD")
    branch = ref.stdout.decode().strip() if ref.returncode == 0 else None
    return {"head": head.stdout.decode().strip() if head.returncode == 0 else None, "branch": branch}


def path_sha(p: Path) -> str | None:
    # a symlink hashes its link text, never its target (nothing outside the repo is read)
    return sha(b"symlink\0" + os.fsencode(os.readlink(p))) if p.is_symlink() else file_sha(p)


def content_id(root: Path, path: str) -> str | None:
    """Everything about a path that a test can notice: its content, where a link points and what is behind it (only
    inside the repository), and the exec bit. A plain file has its sha256, None means there is no file."""
    p = Path(root) / path
    out = path_sha(p)
    if p.is_symlink():
        real = p.resolve()
        return sha(f"{out} {file_sha(real) if real.is_relative_to(Path(root).resolve()) else None}".encode("utf-8"))
    return f"{out}+x" if out and _executable(p) else out


def _executable(p: Path) -> bool:
    return os.name != "nt" and bool(p.stat().st_mode & 0o100)  # Windows has no exec bit


def blocking(root: Path, path: str) -> tuple[str, str] | None:
    """(folder, "file" or "link") for the first folder above `path` that is no longer a real folder. Git never tracks a
    file behind one, and putting `path` back would destroy it or write through it."""
    parts = path.split("/")
    for i in range(1, len(parts)):
        q = Path(root) / "/".join(parts[:i])
        if q.is_symlink() or (q.exists() and not q.is_dir()):
            return "/".join(parts[:i]), "link" if q.is_symlink() else "file"
    return None


def overlooked(root: Path, path: str) -> bool:
    """True when git was told not to look at changes in this tracked file (skip-worktree, assume-unchanged)."""
    flag = git(root, "--literal-pathspecs", "ls-files", "-v", "--", path).stdout[:1].decode("ascii", "replace")
    return flag == "S" or flag.islower()


def keep_out_of_commits(root: Path) -> None:
    """Run records, caches and lessons are local. A repo skills profile stays visible: it is the user's to commit."""
    p = Path(root) / ".councilflow" / ".gitignore"
    if not p.exists():
        p.parent.mkdir(exist_ok=True)
        p.write_bytes(b"/.gitignore\n/bin/\n/cache/\n/lessons.md\n/lib/\n")


def nested_repo(root: Path, path: str) -> str | None:
    """The folder of a separate git repository that holds `path`, or None. The outer repository never commits its files."""
    parts = path.rstrip("/").split("/")
    for i in range(1, len(parts) + (1 if path.endswith("/") else 0)):
        folder = "/".join(parts[:i])
        if (Path(root) / folder / ".git").exists():
            return folder
    return None


def _nested_state(root: Path, name: str) -> dict:
    """What git's own listing hides: `name` (a folder ending in /) -> its HEAD, plus its files that differ from that HEAD."""
    common = lambda p: (Path(p) / git(p, "rev-parse", "--git-common-dir").stdout.decode("utf-8", "replace").strip()).resolve()  # noqa: E731
    folder = root / name
    if not (folder / ".git").exists() or common(folder) == common(root):
        return {name: None}  # not a repository, or another working copy of this same one (its work is not this run's)
    try:
        st = repo_state(folder)
    except EnvProblem:  # git refuses to read it: seen by name only, as before
        return {name: None}
    return {name: sha(f"{st['head']} {st['branch']}".encode("utf-8")), **{name + f: h for f, h in st["files"].items()}}


def repo_state(root: Path, nested: bool = True) -> dict:
    """HEAD plus a sha256 (None if deleted) for every path that differs from HEAD, and ignored paths by name."""
    hs = head_state(root)
    runs = ([git(root, "diff", "--name-only", "--no-renames", "-z", "HEAD", "--"),
             git(root, "diff", "--cached", "--name-only", "--no-renames", "-z", "HEAD", "--")] if hs["head"]
            else [git(root, "ls-files", "--cached", "-z")])  # unborn branch: everything staged differs
    runs.append(git(root, "ls-files", "--others", "--exclude-standard", "-z"))
    names = {n for r in runs for n in _names(_ok(r, "the working tree")) if n.split("/")[0] != ".councilflow"}
    ign = _names(_ok(git(root, "ls-files", "--others", "--ignored", "--exclude-standard", "--directory", "-z"), "ignores"))
    files = {}
    for n in sorted(names):
        files.update(_nested_state(root, n) if nested and n.endswith("/") else {n: path_sha(root / n)})
    return {**hs, "files": files, "ignored": sorted(ign)}


def refuse_reason(root: Path) -> str | None:
    if (root / ".gitmodules").exists() or any(e[0] == "160000" for e in index_entries(root)):
        return "the repository has submodules; their contents cannot be attributed, so CouncilFlow refuses to start"
    return None


def take(root: Path) -> tuple[dict, dict[str, bytes]]:
    """(snapshot, start-file contents by sha) — the Owner's own uncommitted work, kept so it can be told apart."""
    st = repo_state(root)
    entries = index_entries(root)
    snap = {"schema": SCHEMA, "root": str(root), "nested": True, **st, "index_entries": entries,
            "index_entries_sha256": sha(_entries_bytes(entries)), "taken_at": now()}
    kept, total = {}, 0
    snap["exec"] = sorted(n for n, h in st["files"].items() if h and not (root / n).is_symlink() and (root / n).is_file()
                          and _executable(root / n))
    for name, h in st["files"].items():
        p = root / name
        if h is None or p.is_symlink() or not p.is_file() or nested_repo(root, name):
            continue
        size = p.stat().st_size
        if size > START_FILE_CAP or total + size > START_FILES_CAP:
            continue
        data = p.read_bytes()
        if sha(data) == h:
            kept[h] = data
            total += size
    snap["start_files_kept"] = sorted(kept)
    return snap, kept


def _entries_bytes(entries) -> bytes:
    return "\0".join(f"{m} {b} {s}\t{p}" for m, b, s, p in entries).encode("utf-8")


def sensitive(path: str) -> bool:
    return any(fnmatch.fnmatch(part, pat) for part in path.split("/") for pat in SENSITIVE)


def changes_since_start(root: Path, snap: dict) -> list[str]:
    """Paths whose content differs from their start value, from git and the disk, never from a role's report.
    Invariant 6: a file already dirty at start counts only if its hash moved."""
    st = repo_state(root, nested=bool(snap.get("nested")))  # a run started by an older cf has no record of nested ones
    committed = set()
    if snap.get("head") and snap["head"] != st["head"]:
        committed = set(_names(_ok(git(root, "diff", "--name-only", "--no-renames", "-z", snap["head"], "HEAD", "--"),
                                   "the start commit")))
    changed = {f for f in committed | set(st["files"]) if f not in snap["files"]}
    changed |= {f for f, h in snap["files"].items() if (st["files"].get(f) if f.endswith("/") else path_sha(root / f)) != h}
    # Prevents: a new secrets/key file hidden by .gitignore escaping the scope gate.
    changed |= {f.rstrip("/") for f in set(st["ignored"]) - set(snap["ignored"]) if sensitive(f.rstrip("/"))}
    return sorted(f for f in changed if not CACHE_DIRS & set(f.split("/")) and f.split("/")[0] != ".councilflow")


def was_ignored(snap: dict, path: str) -> bool:
    """True when git ignored the path (or a folder above it) at the start, so cf holds no start content for it."""
    parts = path.split("/")
    return path in snap["ignored"] or any("/".join(parts[:i]) + "/" in snap["ignored"] for i in range(1, len(parts)))


def index_head_problems(root: Path, snap: dict) -> list[str]:
    """index_changed / head_moved relative to the snapshot (invariant 11b); other refs are deliberately not compared."""
    out = []
    entries = index_entries(root)
    # Prevents: a role staging (or unstaging) content the Owner never sees in the working tree.
    if sha(_entries_bytes(entries)) != snap["index_entries_sha256"]:
        before = {tuple(e) for e in snap["index_entries"]}
        after = {tuple(e) for e in entries}
        diff = sorted({e[3] for e in before ^ after})
        out.append(f"index_changed: index entries differ from the start snapshot: {', '.join(diff) or '(order)'}")
    # Prevents: a role committing, resetting, checking out or rebasing during the run.
    hs = head_state(root)
    if (hs["head"], hs["branch"]) != (snap["head"], snap["branch"]):
        out.append(f"head_moved: HEAD {snap['head']} on {snap['branch']} is now {hs['head']} on {hs['branch']}")
    return out
