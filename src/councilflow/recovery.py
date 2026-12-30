"""`--reset`: put the files the run's packets list back to their start content (02-architecture §4).

The person may work in the same folder during a run, so a reset touches only what a packet names, in the tree and in
the index. Everything it changes is copied into the run folder first, and the result says what was put back, where the
copy is and what was left alone. All-or-nothing: every needed start content and index blob is checked before the first
write, and a failure halfway puts the tree and the index back. HEAD is never rewritten; a moved HEAD is refused with
the commands.
"""
from __future__ import annotations

import os
from pathlib import Path

from .snapshot import _ok, blocking, changes_since_start, git, head_state, index_entries, nested_repo, was_ignored
from .state import Refused, dumps, now, sha


def tree_state_id(root: Path, snap: dict) -> str:
    """Hash of the tree relative to the start snapshot: changed paths and their current content."""
    changed = changes_since_start(root, snap)
    return sha(repr([(p, _content(root / p)) for p in changed]).encode("utf-8"))


def _content(p: Path):
    return sha(p.read_bytes()) if p.is_file() else None


def _in_head(root: Path, head: str | None, path: str) -> bool:
    return bool(head) and git(root, "cat-file", "-e", f"{head}:{path}").returncode == 0


def _start_actions(root: Path, snap: dict, start_files: Path, paths) -> tuple[list[tuple[str, str, object]], list[str]]:
    """([(path, action, source)], unrecoverable) where action is write|checkout|delete."""
    actions, bad = [], []
    for path in paths:
        p, block = root / path, blocking(root, path)
        if block:
            # Prevents: git clearing the person's file or link out of the way, unnamed and uncopied.
            bad.append(f"{path} ({block[0]} is now a {block[1]}, not a folder; move it away first)")
        elif nested_repo(root, path):
            bad.append(f"{path} (inside another git repository; restore it there)")
        elif p.is_dir() and not p.is_symlink():
            bad.append(f"{path} (a directory; restore it by hand)")
        elif path in snap["files"]:
            h = snap["files"][path]
            if h is None:
                actions.append((path, "delete", None))
            elif (start_files / h).is_file():
                actions.append((path, "write", start_files / h))
            else:
                bad.append(f"{path} (start content was too large to keep)")
        elif _in_head(root, snap["head"], path):
            actions.append((path, "checkout", None))
        else:
            actions.append((path, "delete", None))
    return actions, bad


def plan_reset(root: Path, snap: dict, start_files: Path, only=None) -> tuple[list[tuple[str, str, object]], list[str]]:
    """What it takes to put every changed path (or only those in `only`) back to the start; refuses a moved HEAD."""
    hs = head_state(root)
    if (hs["head"], hs["branch"]) != (snap["head"], snap["branch"]):
        if not snap["head"]:
            raise Refused("head_moved: the repository had no commit when the run started, so there is nothing to go back to. "
                          "Go on without --reset and undo the edits by hand")
        raise Refused("head_moved: cf does not rewrite history. Run `git switch " + (snap["branch"] or "<branch>").replace(
            "refs/heads/", "") + f"` and `git reset --soft {snap['head']}` yourself, then the same command again")
    changed = [p for p in changes_since_start(root, snap) if only is None or p in only]
    actions, bad = _start_actions(root, snap, start_files, changed)
    entries = [e for e in snap["index_entries"] if only is None or e[3] in only]
    if entries:
        r = git(root, "cat-file", "--batch-check", input_=("\n".join(e[1] for e in entries) + "\n").encode())
        missing = [e[3] for e, line in zip(entries, r.stdout.decode().splitlines()) if line.endswith("missing")]
        bad += [f"{m} (index blob no longer in the object store)" for m in missing]
    return actions, bad


def _read(p: Path):
    """What a path holds, so it can be put back exactly: ("link", text), ("file", bytes, mode) or None."""
    if p.is_symlink():
        return ("link", os.readlink(p))
    return ("file", p.read_bytes(), p.stat().st_mode) if p.is_file() else None


def _put(p: Path, was) -> None:
    if p.is_symlink() or p.is_file():
        p.unlink()  # never write through a link
    if was is None:
        return
    p.parent.mkdir(parents=True, exist_ok=True)
    if was[0] == "link":
        os.symlink(was[1], p)
    else:
        p.write_bytes(was[1])
        os.chmod(p, was[2])


def restore_index(root: Path, snap: dict, only: set) -> None:
    """Put the index entries of `only` back to the start; every other entry stays as the person staged it."""
    start = [e for e in snap["index_entries"] if e[3] in only]
    current = [e for e in index_entries(root) if e[3] in only]
    if current == start:
        return
    lines = [f"0 {'0' * len(e[1])}\t{e[3]}" for e in current] + [f"{m} {b} {s}\t{p}" for m, b, s, p in start]
    _ok(git(root, "update-index", "-z", "--index-info", input_=b"".join(x.encode("utf-8") + b"\0" for x in lines)),
        "the saved index entries")
    if [e for e in index_entries(root) if e[3] in only] != start:
        raise Refused("the restored index entries do not match the start snapshot")


def _unfinished(folder: Path) -> list[str]:
    """Copies of earlier resets that never got to the end: they hold the only record of what those replaced."""
    return [str(p) for p in sorted(folder.glob("*")) if p.is_dir() and not (p / "RESET.json").is_file()]


def _keep_copy(folder: Path, held: dict, index: bytes | None) -> Path:
    """Copy everything a reset is about to change to a new folder inside the run."""
    n = 1
    while (folder / str(n)).exists():
        n += 1
    dst = folder / str(n)
    dst.mkdir(parents=True)
    for path, was in held.items():
        if was is not None:
            p = dst / "files" / path
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(was[1] if was[0] == "file" else b"symlink to " + os.fsencode(was[1]))
    if index is not None:
        (dst / "index").write_bytes(index)  # what was staged; its blobs stay in the object store
    return dst


def reset_to_start(root: Path, snap: dict, start_files: Path, writes, copies: Path) -> dict:
    """Restore the files in `writes` (every packet's); returns {restored, copy, left_alone}. Refuses, changing nothing,
    if any start content it needs is unavailable."""
    # Prevents: a reset deleting or undoing the person's own work in the same folder.
    unknown = {w for w in writes if w not in snap["files"] and was_ignored(snap, w) and not _in_head(root, snap["head"], w)}
    only = set(writes) - unknown
    actions, bad = plan_reset(root, snap, start_files, only)
    if bad:
        raise Refused("cannot --reset, nothing was changed; unrecoverable: " + "; ".join(bad) +
                      ". Sort these out by hand and run it again, or go on without --reset")
    index_file = root / git(root, "rev-parse", "--git-path", "index").stdout.decode().strip()
    index_was = index_file.read_bytes() if index_file.is_file() else None
    held = {path: _read(root / path) for path, _, _ in actions}
    staged = [e for e in index_entries(root) if e[3] in only] != [e for e in snap["index_entries"] if e[3] in only]
    earlier = _unfinished(copies)
    copy = _keep_copy(copies, held, index_was) if actions or staged else None
    try:
        for path, action, src in actions:
            p = root / path
            if action == "checkout":
                if p.is_symlink():
                    p.unlink()
                _ok(git(root, "--literal-pathspecs", "checkout", snap["head"], "--", path), f"start content of {path}")
            else:
                mode = held[path][2] if held[path] and held[path][0] == "file" else 0o644
                if "exec" in snap:
                    mode = mode | 0o111 if path in snap["exec"] else mode & ~0o111
                _put(p, ("file", Path(src).read_bytes(), mode) if action == "write" else None)
        restore_index(root, snap, only)
        left = [p for p in changes_since_start(root, snap) if p in only]
        if left:
            raise Refused(f"paths still differ from the start after the reset: {', '.join(left)}")
    except BaseException as exc:
        stuck = []
        for path, was in held.items():
            try:
                _put(root / path, was)
            except OSError:  # e.g. a file held open on Windows: go on, so one file cannot strand the others
                stuck.append(path)
        if index_was is not None:
            index_file.write_bytes(index_was)
        if stuck:
            raise Refused(f"the reset failed ({exc}) and these files could not be put back: {', '.join(stuck)}; "
                          f"their content is in {copy}") from exc
        raise
    out = {"restored": [a[0] for a in actions], "copy": str(copy) if copy else None,
           "left_alone": sorted(set(changes_since_start(root, snap)) | {w for w in unknown if (root / w).is_file()})}
    if earlier:
        out["unfinished"] = earlier
    if copy:
        (copy / "RESET.json").write_bytes(dumps(dict(out, at=now())))
    return out
