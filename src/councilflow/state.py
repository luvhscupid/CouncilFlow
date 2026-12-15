"""Run state on disk: run lock, hash-chained ledger, write-ahead transactions, recovery and integrity (05-spec §5, §5a).

Tamper-evident only: anything with write access to .councilflow/ can rewrite the whole chain consistently; there is no
secret key. This detects accidental edits, stale copies and a role that hand-edits a state file, not a deliberate attacker.
"""
from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
import os
import re
from pathlib import Path
import uuid

LEDGER, RUN, LOCK = "ledger.jsonl", "run.json", ".lock"


class Refused(Exception):
    """A gate refused the request (exit 1)."""


class EnvProblem(Exception):
    """Environment problem: lock held, git missing, unreadable file (exit 2)."""


class Paused(Refused):
    """The run is PAUSED; only `cf resume`, `cf status`, `cf next` or `cf end` apply (exit 3)."""


class Tampered(Refused):
    """A hashed artifact or the ledger no longer matches what was recorded."""


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def file_sha(p: Path) -> str | None:
    # Prevents: retargeting a symlink escaping integrity checks (it used to hash as None before and after).
    if p.is_symlink():
        return "symlink:" + sha(os.readlink(p).replace("\\", "/").encode("utf-8"))
    return sha(p.read_bytes()) if p.is_file() else None


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def dumps(obj) -> bytes:
    return (json.dumps(obj, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def canon(obj) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def load(p: Path):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise Refused(f"{p} does not exist")
    except (OSError, ValueError) as exc:
        raise Refused(f"{p} is not readable JSON: {exc}")


def _crash(point: str) -> None:
    """Test hook for invariant 12b: CF_CRASH_AT names a commit-protocol boundary; ignored unless CF_TEST=1."""
    if os.environ.get("CF_TEST") == "1" and os.environ.get("CF_CRASH_AT") == point:
        raise SystemExit(f"CF_CRASH_AT={point}")


def _fsync_dir(d: Path) -> None:
    if os.name != "nt":  # Windows cannot open a directory for fsync; NTFS journals the rename itself
        fd = os.open(d, os.O_RDONLY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


@contextmanager
def run_lock(d: Path):
    # Prevents: two Lead sessions or overlapping verbs corrupting one run (invariant 12).
    p = Path(d) / LOCK
    try:
        fd = os.open(p, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        try:
            holder = p.read_text(encoding="utf-8").strip()
        except OSError:
            holder = "unknown"
        raise EnvProblem(f"run is locked by {holder or 'unknown'} ({p}); a lock whose process is gone is not cleared "
                         "automatically")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(json.dumps({"pid": os.getpid(), "at": now()}))
    try:
        yield
    finally:
        p.unlink(missing_ok=True)


# ---- ledger -------------------------------------------------------------------------------------------------------

def read_ledger(d: Path, repair: bool = False) -> list[tuple[bytes, dict]]:
    """(raw line, entry) pairs with the hash chain checked. A torn final line (no newline, or not JSON) is a crashed
    append: truncated when repair is set, otherwise ignored. An invalid line anywhere else is tampering."""
    p = Path(d) / LEDGER
    data = p.read_bytes() if p.is_file() else b""
    lines = data.split(b"\n")
    torn = lines.pop()  # empty when the file ends with a newline
    if not torn and lines:
        try:
            json.loads(lines[-1])
        except ValueError:
            torn = lines.pop() + b"\n"
    if torn and repair:
        with open(p, "r+b") as f:
            f.truncate(len(data) - len(torn))
            f.flush()
            os.fsync(f.fileno())
    out, prev = [], None
    for i, raw in enumerate(lines, 1):
        try:
            entry = json.loads(raw)
        except ValueError:
            raise Tampered(f"ledger line {i} is not valid JSON")
        # Prevents: silent edits, removals or reordering of ledger entries between verbs.
        if not isinstance(entry, dict) or entry.get("prev") != prev:
            raise Tampered(f"ledger hash chain broken at line {i}")
        out.append((raw, entry))
        prev = sha(raw)
    return out


def _append(d: Path, entry: dict, torn_point: str) -> str:
    raw = json.dumps(entry, sort_keys=True, separators=(",", ":")).encode("utf-8")
    fd = os.open(Path(d) / LEDGER, os.O_WRONLY | os.O_APPEND | os.O_CREAT | getattr(os, "O_BINARY", 0))
    try:
        if os.environ.get("CF_TEST") == "1" and os.environ.get("CF_CRASH_AT") == torn_point:
            os.write(fd, raw[: len(raw) // 2])
            os.fsync(fd)
            raise SystemExit(f"CF_CRASH_AT={torn_point}")
        os.write(fd, raw + b"\n")
        os.fsync(fd)
    finally:
        os.close(fd)
    return sha(raw)


def head_hash(entries) -> str | None:
    return sha(entries[-1][0]) if entries else None


# ---- transactions -------------------------------------------------------------------------------------------------

def transact(d: Path, verb: str, event: str, run: dict, files: dict[str, bytes] | None = None) -> dict:
    """Commit run.json plus new artifacts atomically (05-spec §5a). Caller holds the run lock and has recovered."""
    d = Path(d)
    entries = read_ledger(d)
    run = dict(run, ledger_head=head_hash(entries), updated_at=now())
    files = dict(files or {}, **{RUN: dumps(run)})
    for i, (name, data) in enumerate(files.items(), 1):
        pending = d / (name + ".pending")
        pending.parent.mkdir(parents=True, exist_ok=True)
        with open(pending, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        _crash(f"pending:{i}")
    _crash("before_prepare")
    txn = uuid.uuid4().hex
    targets = {name: {"old": file_sha(d / name), "new": sha(data)} for name, data in files.items()}
    prepare = {"kind": "prepare", "txn": txn, "verb": verb, "event": event, "at": now(),
               "prev": head_hash(entries), "targets": targets}
    prep_hash = _append(d, prepare, "prepare_torn")
    _crash("after_prepare")
    for i, name in enumerate(files, 1):
        os.replace(d / (name + ".pending"), d / name)
        _crash(f"rename:{i}")
    _fsync_dir(d)
    _append(d, {"kind": "commit", "txn": txn, "prev": prep_hash}, "commit_torn")
    _crash("after_commit")
    return run


def recover(d: Path) -> str | None:
    """Finish or undo an interrupted transaction. Caller holds the lock. Returns 'commit', 'abort' or None."""
    d = Path(d)
    entries = read_ledger(d, repair=True)
    result = None
    if entries and entries[-1][1].get("kind") == "prepare":
        last = entries[-1][1]
        targets = last.get("targets") or {}
        def pend(name):
            return file_sha(d / (name + ".pending"))
        forward = all(file_sha(d / n) == t["new"] or pend(n) == t["new"] for n, t in targets.items())
        back = all(file_sha(d / n) == t["old"] for n, t in targets.items())
        if forward:
            for n, t in targets.items():
                if file_sha(d / n) != t["new"]:
                    os.replace(d / (n + ".pending"), d / n)
            _fsync_dir(d)
            result = "commit"
        elif back:
            result = "abort"
        else:
            raise Tampered(f"interrupted transaction {last['txn']} matches neither its old nor its new state")
        _append(d, {"kind": result, "txn": last["txn"], "prev": sha(entries[-1][0])}, "-")
    for stray in d.rglob("*.pending"):  # crash before prepare, or leftovers of a rolled-back transaction
        stray.unlink()
    return result


def recorded_hashes(entries) -> tuple[dict, str | None]:
    """(name -> sha of every committed artifact, ledger_head that the current run.json must carry)."""
    hashes, head, pending = {}, None, None
    for raw, e in entries:
        kind = e.get("kind")
        if kind == "prepare":
            if pending:
                raise Tampered(f"transaction {pending['txn']} has no commit or abort")
            pending = e
        elif kind in ("commit", "abort"):
            if not pending or e.get("txn") != pending.get("txn"):
                raise Tampered(f"ledger {kind} entry without its prepare")
            if kind == "commit":
                hashes.update({n: t["new"] for n, t in pending["targets"].items()})
                head = pending["prev"]
            pending = None
        else:
            raise Tampered(f"unknown ledger entry kind {kind!r}")
    if pending:
        raise Tampered(f"transaction {pending['txn']} is not finished; run a state-changing verb to recover it")
    return hashes, head


def cf_since(run: dict, ver: tuple) -> bool:
    """True when the run was started by cf `ver` or later (older runs keep their old contract)."""
    return tuple(int(x) for x in re.findall(r"\d+", run.get("cf_version", "0"))[:2]) >= ver


ROLE_FILE = re.compile(r"(lead|worker|verifier|planner|cf)/(PACKET|REPORT|VERDICT|PLAN|SLICES|CHECK|DISPATCH|MUTATION)-\d+\.json")


def verify(d: Path) -> dict:
    """Re-hash every recorded artifact and walk the chain; returns run.json. Raises Tampered (invariant 11c)."""
    d = Path(d)
    entries = read_ledger(d)
    if not entries:
        raise Refused(f"{d} is not a CouncilFlow 3 run (no ledger)")
    hashes, head = recorded_hashes(entries)
    # Prevents: hand-edited run.json, packets, reports, verdicts or checks influencing a later decision.
    bad = sorted(n for n, h in hashes.items() if file_sha(d / n) != h)
    if bad:
        raise Tampered(f"recorded artifacts changed after they were written: {', '.join(bad)}")
    run = load(d / RUN)
    if run.get("ledger_head") != head:
        raise Tampered("run.json does not belong to the last committed ledger transaction")
    if cf_since(run, (3, 1)):
        # Prevents: a role writing a PACKET/REPORT/VERDICT-like file straight into a role folder, bypassing cf's gates.
        stray = sorted(p.relative_to(d).as_posix() for p in d.glob("*/*.json")
                       if ROLE_FILE.fullmatch(p.relative_to(d).as_posix()) and p.relative_to(d).as_posix() not in hashes)
        if stray:
            raise Tampered(f"files in the role folders were not written by cf: {', '.join(stray)}; "
                           "roles may only write under outbox/")
    return run


def events(d: Path, n: int = 3) -> list[str]:
    entries = read_ledger(d)
    committed = {e["txn"] for _, e in entries if e.get("kind") == "commit"}
    return [f"{e['at']} {e['verb']}: {e['event']}" for _, e in entries
            if e.get("kind") == "prepare" and e["txn"] in committed][-n:]
