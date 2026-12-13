"""`resume --reset`: put the working tree and the git index back to the start snapshot (02-architecture §4).

All-or-nothing: every needed start content and index blob is checked first; the tree and index are backed up and
restored if the final index re-hash does not match. HEAD is never rewritten; a moved HEAD is refused with the commands.
"""
from __future__ import annotations

from pathlib import Path

from .snapshot import _entries_bytes, _ok, changes_since_start, git, head_state, index_entries
from .state import Refused, sha


def tree_state_id(root: Path, snap: dict) -> str:
    """Hash of the tree relative to the start snapshot: changed paths and their current content."""
    changed = changes_since_start(root, snap)
    return sha(repr([(p, _content(root / p)) for p in changed]).encode("utf-8"))


def _content(p: Path):
    return sha(p.read_bytes()) if p.is_file() else None


def _in_head(root: Path, head: str | None, path: str) -> bool:
    return bool(head) and git(root, "cat-file", "-e", f"{head}:{path}").returncode == 0


def plan_reset(root: Path, snap: dict, start_files: Path) -> tuple[list[tuple[str, str, object]], list[str]]:
    """([(path, action, source)], unrecoverable) where action is write|checkout|delete."""
    hs = head_state(root)
    if (hs["head"], hs["branch"]) != (snap["head"], snap["branch"]):
        raise Refused("head_moved: cf does not rewrite history. Run `git switch " + (snap["branch"] or "<branch>").replace(
            "refs/heads/", "") + f"` and `git reset --soft {snap['head']}` yourself, then `cf resume --reset` again")
    actions, bad = [], []
    for path in changes_since_start(root, snap):
        p = root / path
        if p.is_dir() and not p.is_symlink():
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
    entries = snap["index_entries"]
    if entries:
        r = git(root, "cat-file", "--batch-check", input_=("\n".join(e[1] for e in entries) + "\n").encode())
        missing = [e[3] for e, line in zip(entries, r.stdout.decode().splitlines()) if line.endswith("missing")]
        bad += [f"{m} (index blob no longer in the object store)" for m in missing]
    return actions, bad


def reset_to_start(root: Path, snap: dict, start_files: Path) -> list[str]:
    """Restore changed paths and index entries; returns the restored paths. Refuses (changing nothing) if anything
    needed is unavailable."""
    actions, bad = plan_reset(root, snap, start_files)
    if bad:
        raise Refused("cannot --reset, nothing was changed; unrecoverable: " + "; ".join(bad) +
                      ". Restore these by hand, or resume without --reset")
    index_file = root / git(root, "rev-parse", "--git-path", "index").stdout.decode().strip()
    index_backup = index_file.read_bytes() if index_file.is_file() else None
    tree_backup = {path: ((root / path).read_bytes() if (root / path).is_file() else None) for path, _, _ in actions}
    try:
        for path, action, src in actions:
            p = root / path
            if action == "write":
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(Path(src).read_bytes())
            elif action == "checkout":
                _ok(git(root, "checkout", snap["head"], "--", path), f"start content of {path}")
            elif p.is_file() or p.is_symlink():
                p.unlink()
        _ok(git(root, "read-tree", "--reset", snap["head"]) if snap["head"] else git(root, "read-tree", "--empty"),
            "the start commit")
        info = b"".join(f"{m} {b} {s}\t{p}".encode("utf-8") + b"\0" for m, b, s, p in snap["index_entries"])
        _ok(git(root, "update-index", "-z", "--index-info", input_=info), "the saved index entries")
        if sha(_entries_bytes(index_entries(root))) != snap["index_entries_sha256"]:
            raise Refused("the restored index entries do not hash to the start snapshot")
        left = changes_since_start(root, snap)
        if left:
            raise Refused(f"paths still differ from the start after the reset: {', '.join(left)}")
    except BaseException:
        for path, data in tree_backup.items():
            p = root / path
            if data is None:
                if p.is_file():
                    p.unlink()
            else:
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(data)
        if index_backup is not None:
            index_file.write_bytes(index_backup)
        raise
    return [a[0] for a in actions]
