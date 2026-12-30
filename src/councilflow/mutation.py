"""Opt-in mutation probe (`mutation_probe`): can each criterion command fail without the Worker's change?

Runs every command criterion twice in a throwaway copy of the repository: once as the tree is now (control), once with
every path changed since the start snapshot put back to its start content. The changed paths come from git and the
disk (snapshot.changes_since_start), never from a role's report. A command discriminates when the control run exits 0
and the reverted run exits non-zero. This shows only that a command can fail, not that the criterion is the right one.
"""
from __future__ import annotations

import os
from pathlib import Path
import shutil
import tempfile

from .execcmd import redact, run_shell
from .recovery import plan_reset
from .snapshot import CACHE_DIRS, git
from .state import Refused

SCHEMA = "cf3-mutation-1"
SKIP = {".git", ".councilflow"} | CACHE_DIRS
GIT_LOCATORS = ("GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE", "GIT_OBJECT_DIRECTORY",
                "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_NAMESPACE")


def _copy_env(tmp: Path) -> dict:
    """A command in the copy must not reach the real repository through git."""
    env = {k: v for k, v in os.environ.items() if k.upper() not in GIT_LOCATORS}
    env["GIT_CEILING_DIRECTORIES"] = str(tmp)
    return env


def _files(root: Path, also) -> list[str]:
    """Tracked plus untracked-not-ignored files, plus the changed paths (they may be ignored). Ignored build output such
    as node_modules is left out, so a command that needs it is inconclusive in the copy rather than wrong."""
    r = git(root, "ls-files", "--cached", "--others", "--exclude-standard", "-z")
    names = [n for n in r.stdout.decode("utf-8", "replace").split("\0") if n] + list(also)
    return [n for n in dict.fromkeys(names) if not SKIP & set(n.split("/"))]


def _copy(root: Path, work: Path, names: list[str]) -> None:
    for n in names:
        src, dst = root / n, work / n
        if src.is_symlink() or not src.is_file():
            continue  # deleted in the tree, a directory, or a link: not copied
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dst)
        if os.name != "nt" and src.stat().st_mode & 0o111:
            os.chmod(dst, 0o755)  # ./gradlew has to run in the copy too; other mode bits (read-only) stay behind


def _revert(root: Path, work: Path, snap: dict, actions) -> None:
    scripts = {p for m, _, _, p in snap["index_entries"] if m == "100755"}
    for path, action, src in actions:
        t = work / path
        if action == "delete":
            if t.is_file():
                t.unlink()
            continue
        data = Path(src).read_bytes() if action == "write" else \
            git(root, "cat-file", "--filters", f"{snap['head']}:./{path}").stdout
        t.parent.mkdir(parents=True, exist_ok=True)
        t.write_bytes(data)
        if os.name != "nt" and path in scripts:
            os.chmod(t, 0o755)


def _row(cid: str, control, reverted) -> dict:
    (c_code, _, c_to), (r_code, r_out, r_to) = control, reverted
    row = {"id": cid, "control_exit": c_code, "reverted_exit": r_code, "discriminates": None,
           "reverted_output_tail": redact(r_out)[-1000:]}
    if c_to or c_code != 0:
        row["reason"] = "the command did not pass in the copy with the change kept (timed out, or needs ignored files)"
    elif r_to:
        row["reason"] = "the command timed out with the change reverted"
    else:
        row["discriminates"] = r_code != 0
        if not row["discriminates"]:
            row["reason"] = "the command also passes with the change reverted"
    return row


def probe(root: Path, snap: dict, start_files: Path, criteria: list[dict]) -> dict:
    """{schema, status: ran|unavailable, reason?, reverted, criteria:[row]}; never raises for an ordinary failure."""
    commands = [c for c in criteria if c.get("command")]
    try:
        actions, bad = plan_reset(root, snap, start_files)
    except Refused as exc:
        return {"schema": SCHEMA, "status": "unavailable", "reason": str(exc), "reverted": [], "criteria": []}
    if bad:
        return {"schema": SCHEMA, "status": "unavailable", "reverted": [], "criteria": [],
                "reason": "start content is not available for: " + "; ".join(bad)}
    if not actions:
        return {"schema": SCHEMA, "status": "unavailable", "reason": "nothing changed since the start snapshot",
                "reverted": [], "criteria": []}
    with tempfile.TemporaryDirectory(prefix="cf-mutation-") as tmp:
        work, env = Path(tmp) / "repo", _copy_env(Path(tmp))
        work.mkdir()
        _copy(root, work, _files(root, [p for p, _, _ in actions]))
        control = {c["id"]: run_shell(c["command"], cwd=work, timeout=c.get("timeout", 120), env=env) for c in commands}
        # the control run may have written files; start again from a fresh copy so its output cannot leak into the revert
        shutil.rmtree(work)
        work.mkdir()
        _copy(root, work, _files(root, [p for p, _, _ in actions]))
        _revert(root, work, snap, actions)
        rows = [_row(c["id"], control[c["id"]],
                     run_shell(c["command"], cwd=work, timeout=c.get("timeout", 120), env=env)) for c in commands]
    return {"schema": SCHEMA, "status": "ran", "reverted": sorted(p for p, _, _ in actions), "criteria": rows}


def problems(mutation: dict | None, baseline: dict, dispatched_hashes: dict) -> list[str]:
    """What stops a PASS when mutation_probe is on (05-spec §4): the probe must have run on the dispatched tree and every
    command criterion must discriminate."""
    if mutation is None:
        return ["mutation_probe is on but this attempt has no mutation result; run `cf mutate <run>`"]
    if mutation.get("file_hashes") != dispatched_hashes:
        return ["the mutation result is stale: files changed after `cf mutate` ran; run it again"]
    if mutation["status"] != "ran":
        return [f"the mutation probe could not run ({mutation.get('reason', '')[:200]}), so no command is shown to "
                "discriminate"]
    want = [c["id"] for c in baseline["criteria"] if c.get("command")]
    rows = {r["id"]: r for r in mutation["criteria"]}
    out = [f"mutation result has no row for {cid}" for cid in want if cid not in rows]
    out += [f"{cid}: does not discriminate ({rows[cid].get('reason')})" for cid in want
            if cid in rows and rows[cid]["discriminates"] is not True]
    return out
