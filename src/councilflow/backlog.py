"""Backlog delivery: the proposals a closed run committed reach .councilflow/lib/backlog.md exactly once.

Policy:
- The durable intent is lead/BACKLOG-PROPOSALS.md, committed in the same transaction as state=CLOSED.
- Delivery identity is the run id (the run folder name). An entry is bracketed by begin/end marker lines and written
  with one append, so the end marker is the acknowledgement: no separate ack step exists.
- Delivery is idempotent. It runs under the run lock from `cf finalize` and, for a crash between commit and append,
  again from `cf start` (`deliver_pending`).
- backlog.md stays append-only. A torn or malformed earlier entry is kept byte for byte and a complete entry is
  appended after it; an entry without its end marker counts as undelivered. Entries written by earlier versions
  (`## From <run id>` with no markers) count as delivered.
"""
from __future__ import annotations

import os
from pathlib import Path

from .state import EnvProblem, Refused, load, recover, run_lock

PROPOSALS = "lead/BACKLOG-PROPOSALS.md"
BACKLOG = Path(".councilflow") / "lib" / "backlog.md"


def _begin(run_id: str) -> str:
    return f"<!-- cf-backlog:begin {run_id} -->"


def _end(run_id: str) -> str:
    return f"<!-- cf-backlog:end {run_id} -->"


def delivered(text: str, run_id: str) -> bool:
    lines = text.splitlines()
    return _end(run_id) in lines or (f"## From {run_id}" in lines and _begin(run_id) not in lines)


def deliver(root: Path, d: Path) -> bool:
    """Append the run's proposals unless already delivered. The caller holds run_lock(d). True if it appended."""
    run_id = Path(d).name
    text = (Path(d) / PROPOSALS).read_text(encoding="utf-8").strip()
    bl = Path(root) / BACKLOG
    if bl.is_file() and delivered(bl.read_text(encoding="utf-8", errors="replace"), run_id):
        return False
    bl.parent.mkdir(parents=True, exist_ok=True)
    entry = f"\n{_begin(run_id)}\n## From {run_id}\n\n{text}\n\n{_end(run_id)}\n".encode("utf-8")
    with open(bl, "ab") as f:
        f.write(entry)
        f.flush()
        os.fsync(f.fileno())
    return True


def deliver_pending(root: Path, only: str | None = None) -> dict:
    """Deliver proposals of every closed run that still owes them. Never raises: trouble is reported in `skipped`."""
    out = {"delivered": [], "skipped": []}
    runs = Path(root) / ".councilflow" / "lib" / "runs"
    try:
        folders = sorted(runs.iterdir()) if runs.is_dir() else []
    except OSError as exc:
        return {"delivered": [], "skipped": [{"run": "*", "why": str(exc)[:200]}]}
    for r in folders:
        try:
            if (only and r.name != only) or not any((r / (PROPOSALS + s)).exists() for s in ("", ".pending")):
                continue
            with run_lock(r):
                recover(r)
                if (r / PROPOSALS).exists() and load(r / "run.json").get("state") == "CLOSED" and deliver(root, r):
                    out["delivered"].append(r.name)
        except (EnvProblem, Refused, OSError, ValueError) as exc:  # Tampered is a Refused; UnicodeDecodeError is a ValueError
            out["skipped"].append({"run": r.name, "why": str(exc)[:200]})
    return out
