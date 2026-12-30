"""Skills profile: load and merge, discovery, sidecars, categories, conditional resolution, overlap and conflict checks,
role implementations, and the per-run snapshot (03-skills-and-installer).

What CouncilFlow can enforce is delivery, acknowledgement, required tools and declared evidence. Output says
"delivered" or "acknowledged"; the stronger word is reserved for skills whose declared evidence was checked.
"""
from __future__ import annotations

import fnmatch
import json
import os
from pathlib import Path
import re

from .state import Refused, file_sha, sha

PROFILE_SCHEMA, SIDECAR_SCHEMA = "cf-skills-profile-1", "cf-skill-1"
CONTRACT = 1  # canonical role-artifact contract version (cf3-*-1)
ROLES = ("lead", "planner", "worker", "verifier")
LISTS = ("skills", "mcps", "context", "tools")
TEMPLATE_CAP = 32 * 1024

# Categories: task-text keywords at `cf start` (provisional), path tags at `cf packet`.
CATEGORIES = {
    "frontend": {"keywords": ("frontend", "ui", "css", "react", "tailwind", "component", "page", "layout", "html"),
                 "paths": ("*.tsx", "*.jsx", "*.css", "*.scss", "*.html", "*.vue", "*.svelte", "tailwind.config.*")},
    "backend": {"keywords": ("api", "endpoint", "server", "database", "backend", "cli"),
                "paths": ("*.py", "*.go", "*.rs", "*.java", "*.rb", "*.sql")},
    "infrastructure": {"keywords": ("deploy", "ci", "docker", "terraform", "workflow", "infra"),
                       "paths": ("Dockerfile", "*.tf", ".github/*", "*.yml", "*.yaml")},
    "documentation": {"keywords": ("docs", "readme", "documentation", "changelog"),
                      "paths": ("*.md", "*.rst", "docs/*")},
}


def home() -> Path:
    return Path(os.environ.get("CF_HOME") or Path.home())


def global_profile_path() -> Path:
    return home() / ".councilflow" / "skills-profile.json"


def repo_profile_path(root: Path) -> Path:
    return Path(root) / ".councilflow" / "skills-profile.json"


# ---- profile ------------------------------------------------------------------------------------------------------

def _item(x, where: str) -> dict:
    if isinstance(x, str) and x.strip():
        return {"id": x.strip(), "required": False}
    if isinstance(x, dict) and isinstance(x.get("id"), str) and x["id"].strip():
        if not isinstance(x.get("required", False), bool):
            raise Refused(f"{where}: {x['id']}: required must be true or false")
        return dict(x, required=x.get("required", False))
    raise Refused(f"{where}: each entry is a skill id or {{id, required}}, got {x!r}")


def validate_profile(obj, src: str) -> dict:
    if not isinstance(obj, dict) or obj.get("schema") != PROFILE_SCHEMA:
        raise Refused(f"{src}: schema must be {PROFILE_SCHEMA}")
    if obj.get("profile", "standard") not in ("minimal", "standard", "strict"):
        raise Refused(f"{src}: profile must be minimal, standard or strict")
    for k in ("strict_pins", "mutation_probe"):
        if k in obj and not isinstance(obj[k], bool):
            raise Refused(f"{src}: {k} must be true or false")
    if obj.get("skill_verification", "evidence") not in ("evidence", "verifier"):
        raise Refused(f"{src}: skill_verification must be evidence or verifier")
    from .stack import validate as validate_stack  # late: stack imports this module
    validate_stack(obj.get("stack"), src)
    if not all(isinstance(x, str) for x in obj.get("library", [])):
        raise Refused(f"{src}: library lists skill ids")
    roles = obj.get("roles", {})
    if not isinstance(roles, dict) or set(roles) - set(ROLES):
        raise Refused(f"{src}: roles may only be {', '.join(ROLES)}")
    out = dict(obj, roles={})
    for role, r in roles.items():
        if not isinstance(r, dict):
            raise Refused(f"{src}: roles.{role} must be an object")
        rr = dict(r)
        for k in LISTS:
            rr[k] = [_item(x, f"{src}: roles.{role}.{k}") for x in r.get(k, [])]
        cond = r.get("conditional", [])
        if not isinstance(cond, list) or not all(
                isinstance(c, dict) and (isinstance(c.get("when_category"), str) or isinstance(c.get("when_keyword"), str))
                and isinstance(c.get("skills"), list) for c in cond):
            raise Refused(f"{src}: roles.{role}.conditional entries are {{when_category|when_keyword, skills}}")
        rr["conditional"] = [dict(c, skills=[_item(x, f"{src}: roles.{role}.conditional") for x in c["skills"]])
                             for c in cond]
        if not all(isinstance(x, str) for x in r.get("exclude", [])):
            raise Refused(f"{src}: roles.{role}.exclude must list skill ids")
        out["roles"][role] = rr
    return out


def _cond_key(c: dict) -> tuple:
    return ("category", c["when_category"]) if "when_category" in c else ("keyword", c["when_keyword"])


def merge(glob: dict | None, repo: dict | None) -> tuple[dict, dict]:
    """(merged profile, origin of every list entry: {role: {id: 'global'|'repo'}}). Scalars: repo wins. Lists: union by
    id, repo entry wins. A repo role's `exclude` removes global ids."""
    glob, repo = glob or {"schema": PROFILE_SCHEMA, "roles": {}}, repo or {"schema": PROFILE_SCHEMA, "roles": {}}
    merged = {k: v for k, v in glob.items() if k != "roles"}
    merged.update({k: v for k, v in repo.items() if k != "roles"})
    merged["roles"], origins = {}, {}
    for role in ROLES:
        g, r = glob["roles"].get(role, {}), repo["roles"].get(role, {})
        excl = set(r.get("exclude", []))
        out = {k: v for k, v in g.items() if k not in LISTS + ("conditional", "exclude")}
        out.update({k: v for k, v in r.items() if k not in LISTS + ("conditional", "exclude")})
        origins[role] = {}
        for k in LISTS:
            by_id = {}
            for src, items in (("global", g.get(k, [])), ("repo", r.get(k, []))):
                for it in items:
                    if src == "global" and it["id"] in excl:
                        continue
                    by_id[it["id"]] = it
                    origins[role][it["id"]] = src
            out[k] = list(by_id.values())
        cond = {}
        for src, items in (("global", g.get("conditional", [])), ("repo", r.get("conditional", []))):
            for c in items:
                cond[_cond_key(c)] = dict(c, skills=[s for s in c["skills"] if not (src == "global" and s["id"] in excl)])
                for s in c["skills"]:
                    origins[role].setdefault(s["id"], src)
        out["conditional"] = list(cond.values())
        merged["roles"][role] = out
    return merged, origins


def read_profile(p: Path) -> dict | None:
    if not p.is_file():
        return None
    try:
        obj = json.loads(p.read_text(encoding="utf-8-sig"))
    except ValueError as exc:
        raise Refused(f"{p} is not valid JSON: {exc}")
    return validate_profile(obj, str(p))


def load_profile(root: Path | None) -> tuple[dict, dict, list[str]]:
    """(merged profile, origins, source files used). No profile anywhere = empty profile (the 4 roles still run)."""
    used, parts = [], []
    for p in (global_profile_path(), repo_profile_path(root) if root else None):
        parts.append(read_profile(p) if p is not None else None)
        if parts[-1] is not None:
            used.append(str(p))
    merged, origins = merge(*parts)
    return merged, origins, used


# ---- discovery ----------------------------------------------------------------------------------------------------

def frontmatter(text: str) -> dict:
    m = re.match(r"\A---\s*\n(.*?)\n---\s*(\n|\Z)", text, re.S)
    out = {}
    if m:
        for line in m.group(1).splitlines():
            k, sep, v = line.partition(":")
            if sep and not line.startswith((" ", "\t")):
                out[k.strip()] = v.strip().strip("'\"")
    return out


def read_sidecar(skill_dir: Path) -> dict | None:
    p = Path(skill_dir) / "councilflow.json"
    if not p.is_file():
        return None
    try:
        obj = json.loads(p.read_text(encoding="utf-8-sig"))
    except ValueError as exc:
        raise Refused(f"{p} is not valid JSON: {exc}")
    if not isinstance(obj, dict) or obj.get("schema") != SIDECAR_SCHEMA:
        raise Refused(f"{p}: schema must be {SIDECAR_SCHEMA}")
    req = obj.get("requires", {})
    if not isinstance(req, dict) or not all(isinstance(req.get(k, []), list) for k in ("cli", "mcp")):
        raise Refused(f"{p}: requires is {{cli: [...], mcp: [...]}}")
    for k in ("evidence_keys", "conflicts", "category", "roles"):
        if not all(isinstance(x, str) for x in obj.get(k, [])):
            raise Refused(f"{p}: {k} must be a list of strings")
    if obj.get("trust", "community") not in ("builtin", "owner", "community"):
        raise Refused(f"{p}: trust must be builtin, owner or community")
    return obj


def skill_dirs(root: Path | None) -> list[tuple[str, Path]]:
    """(source label, folder of skill folders) in the order Claude Code would prefer them: repo, user, plugins."""
    h = home()
    out = []
    if root:
        out += [("repo", Path(root) / ".claude" / "skills"), ("repo", Path(root) / ".agents" / "skills")]
    out += [("user", h / ".claude" / "skills"), ("user", h / ".agents" / "skills"),
            ("library", h / ".councilflow" / "skills"), ("cursor", h / ".cursor" / "skills"),
            ("gemini", h / ".gemini" / "skills")]
    return out


def installed_plugins() -> list[tuple[str, Path]]:
    """(plugin name, install path) for plugins Claude Code lists as installed; marketplace clones are not loaded."""
    try:
        data = json.loads((home() / ".claude" / "plugins" / "installed_plugins.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    out = []
    for key, installs in (data.get("plugins") or {}).items():
        for inst in installs if isinstance(installs, list) else []:
            if isinstance(inst, dict) and inst.get("installPath") and Path(inst["installPath"]).is_dir():
                out.append((key.split("@", 1)[0], Path(inst["installPath"])))
    return out


def discover(root: Path | None) -> dict[str, list[dict]]:
    """{skill id: [locations]} — the first location is the one the host loads."""
    found: dict[str, list[dict]] = {}
    sources = [(label, None, sorted(base.glob("*/SKILL.md"))) for label, base in skill_dirs(root) if base.is_dir()]
    sources += [("plugin", name, sorted((path / "skills").glob("**/SKILL.md"))) for name, path in installed_plugins()]
    for label, plugin, mds in sources:
        for md in mds:
            try:
                fm = frontmatter(md.read_text(encoding="utf-8", errors="replace"))
            except OSError:
                continue
            sid = fm.get("name") or md.parent.name
            try:
                side = read_sidecar(md.parent)
            except Refused as exc:
                side = {"invalid": str(exc)}
            found.setdefault(sid, []).append({"id": sid, "path": str(md), "source": label,
                                              "host_name": f"{plugin}:{sid}" if plugin else sid,
                                              "description": fm.get("description", "")[:300], "sidecar": side})
            if md.parent.name != sid:  # plugin skills are also addressed by folder name
                found.setdefault(md.parent.name, []).append(found[sid][-1])
    return found


def prefer_library(found: dict[str, list[dict]], profile: dict) -> dict[str, list[dict]]:
    """The same map with the adapted copy first for every skill in the profile's library."""
    # Prevents: a role being sent to the original skill, with the sections the adaptation dropped still in it.
    best = {sid: sorted(found[sid], key=lambda x: x["source"] != "library") for sid in profile.get("library", []) if sid in found}
    return {name: best.get(name) or best.get(locs[0]["id"]) or locs for name, locs in found.items()}  # by id or folder name


def configured_mcps(root: Path | None) -> set[str]:
    """Names of MCP servers configured for Claude Code (user, project, repo .mcp.json, plugins). Local files only."""
    names, h = set(), home()
    try:
        cfg = json.loads((h / ".claude.json").read_text(encoding="utf-8"))
        names |= set(cfg.get("mcpServers", {}))
        if root:
            for proj, v in cfg.get("projects", {}).items():
                if Path(proj).resolve() == Path(root).resolve():
                    names |= set(v.get("mcpServers", {}))
    except (OSError, ValueError, AttributeError):
        pass
    files = [Path(root) / ".mcp.json"] if root else []
    for name, path in installed_plugins():
        files.append(path / ".mcp.json")
        try:
            names |= {f"plugin:{name}:{n}" for n in json.loads((path / ".claude-plugin" / "plugin.json").read_text(
                encoding="utf-8")).get("mcpServers", {})}
        except (OSError, ValueError, AttributeError):
            pass
    for f in files:
        try:
            obj = json.loads(f.read_text(encoding="utf-8"))
            names |= set(obj.get("mcpServers", obj))
        except (OSError, ValueError, AttributeError, TypeError):
            pass
    return names


def mcp_present(mcp_id: str, names: set[str]) -> bool:
    return any(mcp_id == n or mcp_id in n.split(":") or n.startswith(mcp_id) for n in names)


# ---- categories and checks ----------------------------------------------------------------------------------------

def _words(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", text.lower()))


def task_categories(task: str) -> list[str]:
    w = _words(task)
    return [c for c, spec in CATEGORIES.items() if w & set(spec["keywords"])]


def path_categories(writes: list[str]) -> list[str]:
    return [c for c, spec in CATEGORIES.items()
            if any(fnmatch.fnmatch(p, pat) or fnmatch.fnmatch(p.rsplit("/", 1)[-1], pat)
                   for p in writes for pat in spec["paths"])]


STOP = {"the", "a", "and", "or", "for", "with", "to", "of", "use", "when", "skill", "skills", "this", "in", "on", "your",
        "you", "any", "code", "user", "asks", "is", "it", "be", "an", "as", "that", "from", "by", "are", "not", "into"}


def overlaps(skills: list[dict]) -> list[str]:
    """Skills on one role that share sidecar categories or at least two description keywords."""
    out = []
    for i, a in enumerate(skills):
        for b in skills[i + 1:]:
            ca = set((a.get("sidecar") or {}).get("category", []))
            cb = set((b.get("sidecar") or {}).get("category", []))
            common = (_words(a.get("description", "")) & _words(b.get("description", ""))) - STOP
            if ca & cb or len(common) >= 3:
                out.append(f"{a['id']} and {b['id']} overlap ({', '.join(sorted(ca & cb) or sorted(common)[:4])}): "
                           "more context and possibly contradicting rules; pick a primary or keep both")
    return out


def conflicts(skills: list[dict]) -> list[str]:
    ids = {s["id"] for s in skills}
    return [f"{s['id']} declares a conflict with {c}" for s in skills
            for c in (s.get("sidecar") or {}).get("conflicts", []) if c in ids]


# ---- role implementations (03 §4b) --------------------------------------------------------------------------------

def _contract_ok(rng: str) -> bool:
    for part in [p.strip() for p in (rng or "").split(",") if p.strip()]:
        m = re.fullmatch(r"(>=|<=|>|<|==)?\s*(\d+)", part)
        if not m:
            return False
        op, v = m.group(1) or "==", int(m.group(2))
        if not {">=": CONTRACT >= v, "<=": CONTRACT <= v, ">": CONTRACT > v, "<": CONTRACT < v, "==": CONTRACT == v}[op]:
            return False
    return bool(rng)


def implementation(role: str, impl_id: str, path: str | None) -> tuple[dict | None, str | None]:
    """({id, path, template, template_sha256, trust} or None, problem). Problems pause the run; they never crash it."""
    if not path:
        return None, f"{role} implementation {impl_id}: not found (re-run cf init to record its path)"
    pkg = Path(path)
    try:
        side = read_sidecar(pkg)
    except Refused as exc:
        return None, f"{role} implementation {impl_id}: {exc}"
    if side is None:
        return None, f"{role} implementation {impl_id}: no councilflow.json in {pkg}"
    if side.get("implements") != role:
        return None, f"{role} implementation {impl_id}: implements {side.get('implements')!r}, not {role}"
    if not _contract_ok(side.get("contract", "")):
        return None, (f"{role} implementation {impl_id}: contract {side.get('contract')!r} does not include "
                      f"CouncilFlow contract {CONTRACT}")
    rel = side.get("template", f"templates/{role}.md")
    t = (pkg / rel)
    if Path(rel).is_absolute() or ".." in Path(rel).parts or not t.resolve().is_relative_to(pkg.resolve()) or t.is_symlink():
        return None, f"{role} implementation {impl_id}: template must be a relative path inside the package"
    if not t.is_file():
        return None, f"{role} implementation {impl_id}: template {rel} missing"
    data = t.read_bytes()
    if not data.strip() or len(data) > TEMPLATE_CAP:
        return None, f"{role} implementation {impl_id}: template is empty or over 32 KB"
    try:
        data.decode("utf-8")
    except UnicodeDecodeError:
        return None, f"{role} implementation {impl_id}: template is not UTF-8"
    return {"id": impl_id, "path": str(pkg), "template": str(t), "template_sha256": sha(data),
            "trust": side.get("trust", "community")}, None


# ---- the run snapshot ---------------------------------------------------------------------------------------------

def _resolve(item: dict, found: dict, mcps: set[str], kind: str = "skill") -> dict:
    if kind == "mcp":
        return {"id": item["id"], "kind": "mcp", "required": item["required"], "configured": mcp_present(item["id"], mcps)}
    loc = (found.get(item["id"]) or [None])[0]
    side = (loc or {}).get("sidecar") or {}
    return {"id": item["id"], "required": item["required"], "path": item.get("path") or (loc or {}).get("path"),
            "source": (loc or {}).get("source"), "delivery": "path", "description": (loc or {}).get("description", ""),
            "sidecar": side if "invalid" not in side else None,
            "evidence_keys": side.get("evidence_keys", []), "requires": side.get("requires", {}),
            "conflicts": side.get("conflicts", []), "duplicates": [x["path"] for x in (found.get(item["id"]) or [])[1:]]}


def snapshot(root: Path, task: str, strict_pins: bool = False, spec_skills: list[str] = ()) -> tuple[dict, list[str]]:
    """(skills snapshot for cf/SKILLS-SNAPSHOT.json, problems that must pause the run). Frozen for the whole run.
    `spec_skills`: library skills the Planner put in the spec (the contract); they become required Worker skills."""
    profile, origins, used = load_profile(root)
    found, mcps = prefer_library(discover(root), profile), configured_mcps(root)
    unknown = [x for x in spec_skills if x not in found]
    if unknown:
        raise Refused(f"the spec names skills that are not installed: {', '.join(unknown)} (see `cf skills list`)")
    cats = task_categories(task)
    words = _words(task)
    roles, tools, problems, impls = {}, [], [], {}
    for role in ROLES:
        r = profile["roles"].get(role, {})
        items = [_resolve(s, found, mcps) for s in r.get("skills", []) + r.get("context", [])]
        if role in ("lead", "planner"):  # their conditionals resolve now, from task-text categories
            for c in r.get("conditional", []):
                if c.get("when_category") in cats or c.get("when_keyword", "\0").lower() in words:
                    items += [_resolve(s, found, mcps) for s in c["skills"]]
        if role == "worker":
            for sid in spec_skills:
                have = next((it for it in items if it["id"] == sid), None)
                if have:
                    have["required"] = True
                else:
                    items.append(_resolve({"id": sid, "required": True}, found, mcps))
                    origins.setdefault(role, {})[sid] = "spec"
        for it in items:
            it["origin"] = origins.get(role, {}).get(it["id"], "global")
        roles[role] = items
        for it in items:
            for cli_ in it["requires"].get("cli", []):
                tools.append({"id": cli_, "kind": "tool", "required": it["required"], "for": it["id"]})
            for m in it["requires"].get("mcp", []):
                tools.append({"id": m, "kind": "mcp", "required": it["required"], "configured": mcp_present(m, mcps),
                              "for": it["id"]})
        tools += [dict(_resolve(m, found, mcps, "mcp"), role=role) for m in r.get("mcps", [])]
        for cli_ in r.get("tools", []):
            tools.append({"id": cli_["id"], "kind": "tool", "required": cli_["required"], "role": role})
        if r.get("implementation"):
            impl, why = implementation(role, r["implementation"], r.get("implementation_path"))
            if why:
                problems.append(why)
            else:
                impls[role] = impl
        clash = conflicts(items)
        if clash and not profile.get("allow_conflicts"):
            problems += [f"{role}: {c} (set allow_conflicts to keep both)" for c in clash]
    if "worker" in impls and "verifier" in impls and impls["worker"]["path"] == impls["verifier"]["path"]:
        problems.append("the same implementation cannot be both the Worker and the Verifier")
    snap = {"schema": "cf3-skills-snapshot-1", "profile": used or None,
            "settings": {k: profile.get(k) for k in ("profile", "strict_pins", "mutation_probe", "skill_verification", "stack")
                         if k in profile},
            "categories": [{"id": c, "source": "cf", "reason": "task text"} for c in cats],
            "roles": roles, "tools": tools, "implementations": impls,
            "conditional": {role: [dict(c, skills=[_resolve(s, found, mcps) for s in c["skills"]])
                                   for c in profile["roles"].get(role, {}).get("conditional", [])]
                            for role in ("worker", "verifier")}}
    if strict_pins:
        snap["pins"] = {it["path"]: file_sha(Path(it["path"])) for role in roles.values() for it in role if it.get("path")}
    return snap, problems


def resolve_packet(snap: dict, task: str, writes: list[str], extra: list[dict]) -> tuple[list[dict], dict]:
    """(final categories, {worker: [...], verifier: [...]}) at `cf packet`. cf-assigned categories can't be removed."""
    cats = {c["id"]: c for c in snap.get("categories", [])}
    for c in path_categories(writes):
        cats.setdefault(c, {"id": c, "source": "cf", "reason": "writes paths"})
    for c in extra:
        if isinstance(c, dict) and isinstance(c.get("id"), str):
            cats.setdefault(c["id"], {"id": c["id"], "source": c.get("source", "lead"), "reason": c.get("reason", "")})
    words = _words(task)
    out = {}
    for role in ("worker", "verifier"):
        items = {s["id"]: dict(s, fired_by=None) for s in snap["roles"].get(role, [])}
        for c in snap.get("conditional", {}).get(role, []):
            if c.get("when_category") in cats or c.get("when_keyword", "\0").lower() in words:
                for s in c["skills"]:
                    items.setdefault(s["id"], dict(s, fired_by=c.get("when_category") or c.get("when_keyword")))
        out[role] = list(items.values())
    return list(cats.values()), out


def bound(items: list[dict]) -> list[dict]:
    """The packet form of a skill list: what the role must read, and why."""
    return [{"id": s["id"], "path": s.get("path"), "delivery": s.get("delivery", "path"), "required": s["required"],
             "evidence_keys": s.get("evidence_keys", []), **({"fired_by": s["fired_by"]} if s.get("fired_by") else {})}
            for s in items]
