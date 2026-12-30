"""Role findings cache and run lessons (14-think-exec-read §3-4).

Findings: what each role learned about where things live, so later fresh roles do not re-explore. Advice, never
evidence: each entry keeps the file hash from when it was recorded and is shown as stale once the file changes.
Lessons: every role's `issues` (what went wrong, why, what it did instead) plus the run's pauses, gaps, overrides and
failed attempts, collected for the Lead's end-of-run "fix it?" list.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

from .state import file_sha as _sha, load, now

CACHE = Path(".councilflow") / "cache"
CAP = 400  # newest entries kept; shortcut: flat list, move to per-path index if repos outgrow it
READ_CAP = 16_000  # characters of findings every role reads (about 4,000 tokens); the newest win
NOTES_CAP = 4_000  # characters of the Lead's own notes


def file_sha(p: Path) -> str | None:
    try:
        return _sha(p)
    except OSError:  # a name the system can't hold: advice about it is never a reason to stop
        return None


def _write(p: Path, text: str) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, p)


def _entries(root: Path) -> list[dict]:
    """The usable entries. The file may have been edited by hand: whatever is not an entry is skipped, never an error."""
    try:
        raw = json.loads((Path(root) / CACHE / "findings.json").read_text(encoding="utf-8-sig"))["entries"]
    except (OSError, ValueError, KeyError, TypeError):
        return []
    return [{"sha256": None, "role": "?", "run": "?", **e} for e in (raw if isinstance(raw, list) else [])
            if isinstance(e, dict) and isinstance(e.get("path"), str) and e["path"] and isinstance(e.get("note"), str)
            and isinstance(e.get("run", ""), str)]


def _lead_notes(root: Path) -> str:
    """`lead-notes.md` beside the cache is the Lead's to write; cf only reads it. findings.md is rewritten at every step."""
    try:
        return (Path(root) / CACHE / "lead-notes.md").read_text(encoding="utf-8-sig", errors="replace").strip()[:NOTES_CAP]
    except OSError:
        return ""


def record(root: Path, role: str, run_id: str, findings: list[dict]) -> int:
    """Merge a role's findings; the same (path, note) is refreshed, not duplicated."""
    if not findings:
        return 0
    new = {(f["path"], f["note"]) for f in findings}
    keep = [e for e in _entries(root) if (e["path"], e["note"]) not in new]
    keep += [{"path": f["path"], "note": f["note"], "sha256": file_sha(Path(root) / f["path"]), "role": role,
              "run": run_id, "at": now()} for f in findings]
    _write(Path(root) / CACHE / "findings.json",
           json.dumps({"schema": "cf-findings-1", "entries": keep[-CAP:]}, indent=1, ensure_ascii=False))
    return len(findings)


def render(root: Path) -> str | None:
    """findings.md for roles to read."""
    entries, notes = _entries(root), _lead_notes(root)
    if not entries and not notes:
        return None
    lines = ["# CouncilFlow findings cache", "",
             "Advice, not evidence. `(stale)` means the file changed since the note was written: re-check it.", ""]
    shown, size = [], 0
    for e in reversed(entries):  # newest first, until the cap
        stale = file_sha(Path(root) / e["path"]) != e["sha256"]
        line = f"- `{e['path']}`: {e['note']} ({e['role']}, {e['run'][:3]})" + (" (stale)" if stale else "")
        size += len(line) + 1
        if size > READ_CAP and shown:
            break
        shown.append((e["path"], line))
    lines += [line for _, line in sorted(shown, key=lambda x: x[0])]
    if len(shown) < len(entries):
        lines += ["", f"{len(entries) - len(shown)} older notes are in findings.json."]
    if notes:
        lines += ["", "## Notes from the Lead", "", notes]
    text = "\n".join(lines) + "\n"
    _write(Path(root) / CACHE / "findings.md", text)
    return (CACHE / "findings.md").as_posix()


def pointer(root: Path) -> dict:
    p = render(root)
    return {"findings_path": p} if p else {}


# ---- lessons ------------------------------------------------------------------------------------------------------

ROLE_FILES = (("planner", "PLAN"), ("worker", "REPORT"), ("verifier", "VERDICT"))


def lessons(d: Path, run: dict) -> list[dict]:
    out = []
    for role, name in ROLE_FILES:
        for p in sorted((Path(d) / role).glob(f"{name}-*.json")):
            try:
                art = load(p)
            except (OSError, ValueError):
                continue
            n = art.get("attempt")
            for i in art.get("issues") or []:
                out.append(dict(i, role=role, attempt=n, source=f"{role}/{p.name}"))
            b = art.get("blocker")
            if b:
                out.append({"role": role, "attempt": n, "kind": "tool" if b["kind"] == "tool_unavailable" else b["kind"],
                            "what": f"blocked ({b['kind']})", "why": b["detail"], "source": f"{role}/{p.name}"})
    for a in run.get("attempts", []):
        if a["result"] != "PASS":
            out.append({"role": "verifier" if a["result"] == "FAIL" else "worker", "attempt": a["n"], "kind": "spec",
                        "what": f"attempt {a['n']} ended {a['result']}", "why": "see that attempt's verdict",
                        "source": "run.json"})
    for g in run.get("gaps", []):
        out.append({"role": "lead", "attempt": g.get("attempt"), "kind": "tool", "what": f"gap: {g['item']}",
                    "why": g.get("why", ""), "source": "run.json"})
    for o in run.get("overrides", []):
        out.append({"role": "lead", "attempt": o.get("attempt"), "kind": "tool",
                    "what": f"{o['item']} skipped with Owner override", "why": o.get("reason", ""), "source": "run.json"})
    reasons = {}  # rejected/<name> -> the ledger event that names the refusal
    try:
        for line in (Path(d) / "ledger.jsonl").read_text(encoding="utf-8").splitlines():
            e = json.loads(line)
            reasons.update({t: e.get("event", "") for t in e.get("targets", {}) if t.startswith("rejected/")})
    except (OSError, ValueError):
        pass
    for p in sorted((Path(d) / "rejected").glob("*.json")):
        src = f"rejected/{p.name}"
        out.append({"role": "lead", "attempt": None, "kind": "spec", "what": f"cf rejected {p.name}",
                    "why": reasons.get(src) or "the artifact was refused or superseded (see the ledger)", "source": src})
        try:  # a refused role output still carries that role's own issues
            out += [dict(i, role="rejected", source=src) for i in load(p).get("issues") or [] if isinstance(i, dict)]
        except (OSError, ValueError, AttributeError):
            pass
    return out


def write_lessons(root: Path, d: Path, run: dict) -> dict:
    items = lessons(d, run)
    body = [f"## {run['run_id']} ({run['status']})", ""]
    body += [f"- [{i['role']}{'' if i.get('attempt') is None else ' a' + str(i['attempt'])}] {i.get('kind', 'other')}: "
             f"{i['what']}. Why: {i.get('why', '')}" + (f". Instead: {i['instead']}" if i.get("instead") else "")
             for i in items] or ["- nothing went wrong"]
    text = "\n".join(body) + "\n"
    _write(Path(d) / "lessons.md", "# Lessons\n\n" + text)
    log = Path(root) / ".councilflow" / "lessons.md"
    old = log.read_text(encoding="utf-8") if log.is_file() else "# CouncilFlow lessons\n"
    if f"## {run['run_id']} " not in old:  # once per run, however often the Lead asks
        _write(log, old.rstrip("\n") + "\n\n" + text)
    return {"lessons": items, "file": str(Path(d) / "lessons.md"), "log": str(log)}
