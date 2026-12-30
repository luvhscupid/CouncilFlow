"""Skill adapter (14-think-exec-read §6): installed skills are adapted to CouncilFlow, never the other way round.

`cf skills add <SKILL.md>` without --take only analyzes: sections, size, sections that clash with CouncilFlow's rules,
and overlaps with the library. With --take it writes an adapted copy (chosen, non-clashing sections only) to
~/.councilflow/skills/<id>/ and adds the id to the global profile's `library`. The original skill is never touched.
The Planner then names library skills in a spec, which makes them required for that run's Worker.
"""
from __future__ import annotations

import json
from pathlib import Path
import re

from . import skills as sk
from .state import Refused, dumps, file_sha

SMALL = 200  # body lines; a small skill may be adapted whole without the Owner picking sections
# Sections that would make a role break CouncilFlow's rules (only the Lead talks to the Owner; roles never commit,
# approve their own work or override the contract). Keyword-based: catches the common cases, not every phrasing.
CLASHES = {
    "talks to the user": r"\b(ask|tell|confirm with|check with|wait for|consult)\s+(the\s+)?(user|human|owner)\b",
    "asks questions": r"\bask\s+(clarifying\s+|follow-up\s+)?questions\b",
    "commits or pushes": r"\bgit\s+(commit|push)\b|\b(commit|push)\s+(the|your|all)\s+changes\b",
    "approves its own work": r"\b(mark|declare)\s+(it|the task|the work)\s+(as\s+)?(done|complete)\b"
                             r"|\bverify\s+your\s+own\b",
    "overrides other instructions": r"\b(ignore|override|supersede)s?\s+(all\s+|any\s+)?(other|previous)\s+"
                                    r"(skills?|instructions|rules)\b",
}


def _need(cond, msg):
    if not cond:
        raise Refused(msg)


def library_dir() -> Path:
    return sk.home() / ".councilflow" / "skills"


def sections(body: str) -> list[dict]:
    """Split on ## and deeper headings; a # title stays with the text before it."""
    out, cur = [], {"heading": "(intro)", "lines": []}
    for line in body.splitlines():
        if re.match(r"#{2,6}\s", line):
            out.append(cur)
            cur = {"heading": line.lstrip("#").strip(), "lines": []}
        cur["lines"].append(line)
    out = [s for s in out + [cur] if any(x.strip() for x in s["lines"])]
    for i, s in enumerate(out, 1):
        text = "\n".join(s["lines"])
        s.update(n=i, line_count=len(s["lines"]), text=text,
                 flags=[name for name, rx in CLASHES.items() if re.search(rx, text, re.I)])
    return out


def _description(text: str) -> str:
    """Frontmatter description, including YAML block scalars (`description: >` + indented lines)."""
    m = re.search(r"^description:[ \t]*[>|][-+]?[ \t]*\n((?:[ \t]+.*(?:\n|$))+)", text, re.M)
    return " ".join(x.strip() for x in m.group(1).splitlines()) if m else sk.frontmatter(text).get("description", "")


def _library(prof: dict) -> list[str]:
    return list(prof.get("library", []))


def analyze(path: str) -> dict:
    p = Path(path)
    if p.is_dir():
        p = p / "SKILL.md"
    _need(p.is_file(), f"{path}: no SKILL.md here")
    text = p.read_text(encoding="utf-8-sig", errors="replace")
    fm = sk.frontmatter(text)
    body = re.sub(r"\A---\s*\n.*?\n---\s*\n", "", text, count=1, flags=re.S)
    secs = sections(body)
    sid = fm.get("name") or p.parent.name
    desc = _description(text)
    cats = sk.task_categories(f"{sid} {desc}")
    prof, _, _ = sk.load_profile(None)
    found = sk.discover(None)
    lib = [dict((found.get(x) or [{}])[0], id=x) for x in _library(prof) if x != sid]
    me = {"id": sid, "description": desc, "sidecar": {"category": cats}}
    for x in lib:  # adapted skills carry categories in their sidecar; others are compared by description words
        x["sidecar"] = x.get("sidecar") or {}
    return {"id": sid, "source": str(p), "source_sha256": file_sha(p), "description": desc, "category": cats,
            "size": "small" if len(body.splitlines()) <= SMALL else "large", "lines": len(body.splitlines()),
            "sections": [{k: s[k] for k in ("n", "heading", "line_count", "flags")} for s in secs],
            "dropped_by_default": [s["n"] for s in secs if s["flags"]],
            "overlaps": [o for o in sk.overlaps([me] + lib) if o.startswith(f"{sid} and ")],
            "conflicts": sk.conflicts([me] + lib), "_secs": secs}


def skill_dir(sid: str) -> Path:
    """The one authority for where a library skill lives; a refusal here happens before anything is written."""
    _need(re.fullmatch(r"[A-Za-z0-9_.-]{1,64}", sid) is not None and sid.strip(".") != "", f"skill id {sid!r} is invalid")
    root = library_dir().resolve()  # a symlinked library root is allowed: its resolved path is the boundary
    dst = root / sid
    _need(not dst.is_symlink() and dst.resolve().parent == root, f"skill id {sid!r} is invalid: it leaves the skill library")
    _need(not any((dst / f).is_symlink() for f in ("SKILL.md", "councilflow.json")),
          f"skill {sid!r} contains a symlinked SKILL.md or councilflow.json; refusing to write through it")
    return dst


def add(path: str, take: str | None, new_id: str | None, replace: str | None, keep_both: bool) -> dict:
    a = analyze(path)
    secs = a.pop("_secs")
    if take is None:
        hint = ("small skill: adapt it with `--take auto`" if a["size"] == "small" else
                "large skill: show the Owner the sections, then `--take n,n,...` with the ones they pick")
        return dict(a, next_action=hint + ("; it overlaps the library: ask the Owner replace (--replace <id>), keep both "
                                           "(--keep-both) or take only the difference" if a["overlaps"] else ""))
    clean = [s["n"] for s in secs if not s["flags"]]
    if take == "auto":
        _need(a["size"] == "small", f"{a['id']} is large ({a['lines']} lines): the Owner picks sections (--take n,n)")
        chosen = clean
    elif take == "all":
        chosen = clean
    else:
        try:
            chosen = sorted({int(x) for x in take.split(",") if x.strip()})
        except ValueError:
            raise Refused("--take is auto, all, or section numbers like 1,3,4")
        bad = [n for n in chosen if n not in {s["n"] for s in secs}]
        _need(not bad, f"no such sections: {bad}")
        # Prevents: CouncilFlow adapting to a skill rule that would break its own (roles never talk to the Owner...).
        flagged = [f"{s['n']} ({', '.join(s['flags'])})" for s in secs if s["n"] in chosen and s["flags"]]
        _need(not flagged, f"sections clash with CouncilFlow's rules and are never taken: {'; '.join(flagged)}")
    _need(chosen, "nothing left to take: every section clashes with CouncilFlow's rules")
    _need(not a["overlaps"] or replace or keep_both, "overlaps the library: " + "; ".join(a["overlaps"]) +
          ". Ask the Owner: --replace <id>, --keep-both, or take only the sections that add something new")
    sid = new_id or a["id"]
    dst = skill_dir(sid)
    taken = [s for s in secs if s["n"] in chosen]
    md = (f"---\nname: {sid}\ndescription: {json.dumps(a['description'] or sid, ensure_ascii=False)}\n---\n\n"
          f"> Adapted for CouncilFlow from `{a['source']}` (sha256 {a['source_sha256'][:12]}). CouncilFlow's rules win "
          "over anything below: only the Lead talks to the Owner; roles never commit or approve their own work.\n\n"
          + "\n\n".join(s["text"].strip() for s in taken) + "\n")
    side = {"schema": sk.SIDECAR_SCHEMA, "category": a["category"], "trust": "community", "adapted_from": a["source"],
            "source_sha256": a["source_sha256"], "sections": [s["heading"] for s in taken],
            "dropped": [{"heading": s["heading"], "flags": s["flags"]} for s in secs if s["n"] not in chosen]}
    dst.mkdir(parents=True, exist_ok=True)
    (dst / "SKILL.md").write_text(md, encoding="utf-8")
    (dst / "councilflow.json").write_text(json.dumps(side, indent=2), encoding="utf-8")
    gp = sk.global_profile_path()
    prof = json.loads(gp.read_text(encoding="utf-8-sig")) if gp.is_file() else {"schema": sk.PROFILE_SCHEMA, "roles": {}}
    lib = [x for x in prof.get("library", []) if x not in (sid, replace)]
    prof["library"] = lib + [sid]
    gp.parent.mkdir(parents=True, exist_ok=True)
    gp.write_bytes(dumps(prof))
    return {"added": sid, "path": str(dst / "SKILL.md"), "sections": side["sections"], "dropped": side["dropped"],
            "replaced": replace, "library": prof["library"],
            "next_action": "run `cf adapter install --host claude-code`, so that no role loads the original skill at its start"}


def library(root: Path | None) -> dict:
    prof = sk.load_profile(root)[0]
    found = sk.prefer_library(sk.discover(root), prof)
    return {"library": [{"id": x, "description": ((found.get(x) or [{}])[0]).get("description", ""),
                         "path": ((found.get(x) or [{}])[0]).get("path")} for x in _library(prof)]}
