"""`cf init`, `cf doctor`, `cf skills list|explain` (03-skills-and-installer §3). Deterministic: no model calls, no
LLM matching. Writes only the profile and the adapter files it lists in a manifest."""
from __future__ import annotations

import json
from pathlib import Path
import shutil
import sys
import time

from . import skills as sk
from .adapters import ADAPTERS
from .state import Refused, dumps

# OD-1: the recommended default profile pre-fills the Lead slot; user-owned entries, never core capabilities.
RECOMMENDED = {"lead": {"mcps": ["codanna"], "skills": ["codebase-design", "improve-codebase-architecture"]}}
WORK = {  # interview question 2 -> which discovered skills are suggested for which role
    "backend": {"worker": ("karpathy-guidelines", "tdd", "ponytail")},
    "frontend": {"worker": ("karpathy-guidelines", "frontend-design"), "verifier": ("browser-verification",)},
    "mixed": {"worker": ("karpathy-guidelines", "ponytail", "tdd")},
    "infra": {"worker": ("karpathy-guidelines",)},
    "docs": {"worker": ("antislop-copywriting",)},
    "other": {},
}
# Vendored so zip installs have it.
TWO_X = Path(__file__).resolve().parent / "presets" / "2x.json"


def two_x_profile() -> dict:
    """The optional broad profile: every entry optional, frontend ones conditional."""
    return json.loads(TWO_X.read_text(encoding="utf-8"))


def _ask(question: str, default: str, choices=None, interactive=True) -> str:
    if not interactive:
        return default
    hint = f" [{'/'.join(choices)}]" if choices else ""
    while True:
        print(f"{question}{hint} (default {default}): ", end="", file=sys.stderr, flush=True)
        ans = (sys.stdin.readline() or "").strip() or default
        if not choices or ans in choices:
            return ans
        print(f"  choose one of {', '.join(choices)}", file=sys.stderr)


def build_profile(root: Path | None, work: str, strictness: str, preset: str, found: dict, mcps: set[str]) -> tuple[dict, list[str]]:
    """(profile, plain-words notes on what was added and what was skipped and why)."""
    notes = []
    if preset == "2x":
        prof = two_x_profile()
    else:
        prof = {"schema": sk.PROFILE_SCHEMA, "roles": {r: {"skills": [], "mcps": []} for r in sk.ROLES},
                "skipped_recommendations": []}
        if preset == "recommended":
            for role, kinds in RECOMMENDED.items():
                for sid in kinds.get("skills", []):
                    if sid in found:
                        prof["roles"][role]["skills"].append(sid)
                        notes.append(f"added {sid} to the {role} (recommended, found at {found[sid][0]['path']})")
                    else:
                        prof["skipped_recommendations"].append({"id": sid, "role": role, "why": "not installed"})
                        notes.append(f"skipped {sid} for the {role}: not installed on this machine")
                for mid in kinds.get("mcps", []):
                    if sk.mcp_present(mid, mcps):
                        prof["roles"][role]["mcps"].append(mid)
                        notes.append(f"added MCP {mid} to the {role} (recommended, configured)")
                    else:
                        prof["skipped_recommendations"].append({"id": mid, "role": role, "why": "MCP not configured"})
                        notes.append(f"skipped MCP {mid} for the {role}: not configured")
            for role, ids in WORK.get(work, {}).items():
                for sid in ids:
                    if sid in found:
                        prof["roles"][role]["skills"].append(sid)
                        notes.append(f"added {sid} to the {role} (suggested for {work} work)")
    prof["profile"] = strictness
    return sk.validate_profile(prof, "generated profile"), notes


def check_profile(prof: dict, found: dict) -> tuple[list[str], list[str], list[str]]:
    """(duplicates, overlaps, conflicts) across the chosen skills."""
    dups, ovl, conf = [], [], []
    for role in sk.ROLES:
        chosen = []
        for it in prof["roles"].get(role, {}).get("skills", []):
            locs = found.get(it["id"], [])
            if len(locs) > 1:
                dups.append(f"{it['id']}: {len(locs)} copies; the host loads {locs[0]['path']}")
            if locs:
                chosen.append({"id": it["id"], "description": locs[0]["description"], "sidecar": locs[0]["sidecar"]})
        ovl += [f"{role}: {o}" for o in sk.overlaps(chosen)]
        conf += [f"{role}: {c}" for c in sk.conflicts(chosen)]
    return sorted(set(dups)), ovl, conf


def cmd_init(a, root: Path | None) -> dict:
    interactive = not a.non_interactive
    found, mcps = sk.discover(root), sk.configured_mcps(root)
    hosts = a.host or [h for h, cls in ADAPTERS.items() if cls().detect()]
    scope = a.scope or _ask("1. Profile for all repositories (global) or this repo only?", "global",
                            ("global", "repo"), interactive)
    if scope == "repo" and root is None:
        raise Refused("--scope repo needs to run inside a git repository")
    work = a.work or _ask("2. What kind of work?", "mixed", tuple(WORK), interactive)
    preset = a.preset or _ask("3. Start from which profile?", "recommended", ("recommended", "2x", "empty"), interactive)
    strict = a.strictness or _ask("4. Strictness?", "standard", ("minimal", "standard", "strict"), interactive)
    prof, notes = build_profile(root, work, strict, preset, found, mcps)
    if interactive:
        for role in sk.ROLES:
            for it in list(prof["roles"][role]["skills"]):
                ans = _ask(f"5. Keep {it['id']} on the {role}? (yes / no / required)", "yes", ("yes", "no", "required"))
                if ans == "no":
                    prof["roles"][role]["skills"].remove(it)
                    notes.append(f"removed {it['id']} from the {role} (your choice)")
                elif ans == "required":
                    it["required"] = True
    if getattr(a, "stack", None):  # 14 §5: opt-in; checked before every run by `cf stack` and preflight
        from .stack import NAMES
        prof["stack"] = {"require": list(NAMES), "launcher": a.stack_launcher or ""}
        notes.append("owner stack required: " + ", ".join(NAMES))
    dups, ovl, conf = check_profile(prof, found)
    if conf and not a.allow_conflicts:
        raise Refused("conflicting skills chosen: " + "; ".join(conf) + ". Remove one, or pass --allow-conflicts")
    if conf:
        prof["allow_conflicts"] = True
    unknown = [h for h in hosts if h not in ADAPTERS]  # refuse before writing anything: no partial install
    if unknown:
        raise Refused(f"unknown host {unknown[0]!r}; known: {', '.join(ADAPTERS)}")
    target = sk.global_profile_path() if scope == "global" else sk.repo_profile_path(root)
    if target.exists() and not a.yes:
        if not interactive or _ask(f"{target} exists. Replace it (a .bak copy is kept)?", "no", ("yes", "no")) != "yes":
            raise Refused(f"{target} exists; re-run with --yes to replace it (a .bak copy is kept)")
    if target.exists():
        # Prevents: re-running the installer to update dropping what the interview never asks about.
        try:
            old = sk.read_profile(target) or {}
        except Refused:  # a broken profile is being replaced; the .bak keeps it
            old = {}
        if old.get("library"):
            prof["library"] = old["library"]
        for role, r in old.get("roles", {}).items():
            if r.get("model"):
                prof["roles"].setdefault(role, {}).setdefault("model", r["model"])
        shutil.copy2(target, target.with_name(target.name + ".bak"))
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(dumps(prof))
    installed = {}
    for h in hosts:
        models = {r: prof["roles"][r]["model"] for r in ("planner", "worker", "verifier") if prof["roles"][r].get("model")}
        paths = ADAPTERS[h]().install(Path(a.target) if a.target else sk.home(), a.layout, models, root=root)
        installed[h] = len(paths)
    doc = doctor(root, a.layout, Path(a.target) if a.target else None)
    missing = [f"{s['id']} ({s['role']}): {s['why']}" for s in prof.get("skipped_recommendations", [])]
    return {"profile": str(target), "hosts": installed, "added": notes, "missing_on_this_host": missing,
            "duplicates": dups, "overlaps": ovl, "conflicts_allowed": conf, "doctor": doc,
            "brief": f"Profile written to {target}. {len(notes)} choices recorded; {len(missing)} recommended items "
                     f"are not installed here; {len(ovl)} overlap warnings. Re-run `cf init` any time."}


def doctor(root: Path | None, layout: str = "user", target: Path | None = None) -> dict:
    """Install health, local only, under 2 s."""
    t0 = time.monotonic()
    problems, warnings = [], []
    try:
        prof, _, used = sk.load_profile(root)
    except Refused as exc:
        return {"healthy": False, "problems": [str(exc)], "warnings": [], "seconds": round(time.monotonic() - t0, 2)}
    if not used:
        warnings.append("no skills profile yet: run `cf init` (CouncilFlow still runs with the four roles and no skills)")
    found, mcps = sk.discover(root), sk.configured_mcps(root)
    for role in sk.ROLES:
        r = prof["roles"].get(role, {})
        for it in r.get("skills", []):
            if it["id"] not in found:
                (problems if it["required"] else warnings).append(f"{role}: skill {it['id']} not found")
        for m in r.get("mcps", []):
            if not sk.mcp_present(m["id"], mcps):
                (problems if m["required"] else warnings).append(f"{role}: MCP {m['id']} not configured")
        if r.get("implementation"):
            _, why = sk.implementation(role, r["implementation"], r.get("implementation_path"))
            if why:
                problems.append(why)
    for h, cls in ADAPTERS.items():
        ad = cls()
        tgt = target or sk.home()
        if not ad.installed(tgt, layout):
            continue
        problems += [f"{h}: {f}" for f in ad.doctor(tgt, layout)]
    return {"healthy": not problems, "problems": problems, "warnings": warnings,
            "seconds": round(time.monotonic() - t0, 2)}


def skills_list(root: Path | None) -> dict:
    snap, problems = sk.snapshot(root, "")
    out = {role: [{"id": s["id"], "required": s["required"], "path": s.get("path"), "from": s.get("origin")}
                  for s in items] for role, items in snap["roles"].items()}
    return {"roles": out, "conditional": {r: [{k: v for k, v in c.items() if k != "skills"} |
                                              {"skills": [s["id"] for s in c["skills"]]}
                                              for c in snap.get("conditional", {}).get(r, [])]
                                          for r in ("worker", "verifier")},
            "problems": problems}


def skills_explain(root: Path | None, sid: str) -> dict:
    prof, origins, used = sk.load_profile(root)
    roles = []
    for role in sk.ROLES:
        r = prof["roles"].get(role, {})
        for it in r.get("skills", []) + r.get("context", []):
            if it["id"] == sid:
                roles.append({"role": role, "required": it["required"], "from": origins[role].get(sid)})
        for c in r.get("conditional", []):
            if any(s["id"] == sid for s in c["skills"]):
                roles.append({"role": role, "when": c.get("when_category") or c.get("when_keyword"),
                              "from": origins[role].get(sid)})
    locs = sk.discover(root).get(sid, [])
    return {"id": sid, "roles": roles, "profile_files": used,
            "locations": [{"path": x["path"], "source": x["source"]} for x in locs],
            "loaded_by_host": locs[0]["path"] if locs else None,
            "sidecar": locs[0]["sidecar"] if locs else None,
            "why": "not in the profile" if not roles else "listed in the profile"}
