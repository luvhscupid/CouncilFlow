"""CouncilFlow 2.x capability enforcement: registry, classification, bundles, preflight. Standard library only.

The registry (capabilities.json) is the single source for infrastructure and methodology capabilities. This module
derives everything else from it: which capabilities a role needs for a task, whether each one is really available,
whether the role's agent file preloads exactly that bundle, and whether the infrastructure answers. It never
dispatches agents and never claims a skill was *loaded*: the host exposes no proof, so the strongest state it records
is `configured_resolved_runtime_load_unverified`. That is CONFIGURED and PRELOADED (named in the agent's manifest) only;
OBSERVED needs host or router evidence and APPLIED needs a Verifier-cited verdict entry (see cf.py capability-report).
"""
from __future__ import annotations

import calendar
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
import urllib.request

HERE = Path(__file__).resolve().parent
PLUGIN_JSON = HERE.parents[2] / ".claude-plugin" / "plugin.json"


def plugin_version(path: Path | None = None) -> str:
    """The plugin version: plugin.json is its only source (plan 7.4); cf.py, cfdash and the generated agents read it."""
    return str(json.loads(Path(path or PLUGIN_JSON).read_text(encoding="utf-8"))["version"])
REGISTRY = HERE.parent / "capabilities.json"
AGENTS = HERE.parents[2] / "agents"
CATEGORIES = ("backend", "frontend", "fullstack", "infrastructure", "documentation")
ROLES = ("planner", "worker", "verifier")
CODING = ("backend", "frontend", "fullstack", "infrastructure")
STATES = ("available", "resolved", "configured")  # `configured` = in the agent's preload manifest, not loaded; `loaded`, `applied`, `verified` need host or Verifier evidence
LOAD_STATUS = "configured_resolved_runtime_load_unverified"
NO_PRELOAD_STATUS = "resolved_not_a_preloaded_skill"


def _sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def parse_frontmatter(text: str) -> dict:
    """Minimal YAML subset: `key: value`, `key:` followed by `- item` lines, and `|`-less scalars. Raises ValueError."""
    m = re.match(r"---\r?\n(.*?)\r?\n---\r?\n", text, re.S)
    if not m:
        raise ValueError("no frontmatter block")
    out, key = {}, None
    for line in m.group(1).splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if re.match(r"\s+-\s+", line) and key is not None:
            if not isinstance(out.get(key), list):
                raise ValueError(f"list item under non-list key {key}")
            out[key].append(re.sub(r"^\s+-\s+", "", line).strip())
            continue
        if re.match(r"\s", line):
            continue  # nested mapping (e.g. metadata); only top-level keys matter here
        k, sep, v = line.partition(":")
        if not sep:
            raise ValueError(f"bad frontmatter line {line!r}")
        key, v = k.strip(), v.strip()
        out[key] = [] if v == "" else v.strip("\"'")
    return out


# ---- registry
LOCK_NAME = "capabilities.lock.json"


def lock_path() -> Path:
    """This machine's skill pins: `councilflow/capabilities.lock.json` in the Claude config directory (the skills it pins
    live there too, so one pin serves every repository), or CF_CAPABILITIES_LOCK. The registry shipped with the plugin is
    policy only and is never rewritten."""
    env = os.environ.get("CF_CAPABILITIES_LOCK")
    return Path(env) if env else claude_home() / "councilflow" / LOCK_NAME


def load_lock(path=None) -> tuple[dict, bytes]:
    p = Path(path) if path else lock_path()
    try:
        raw = p.read_bytes()
    except OSError:
        return {}, b""
    data = json.loads(raw.decode("utf-8"))
    if not isinstance(data, dict) or data.get("schema") != "cf-capabilities-lock-1" or not isinstance(data.get("skills"), dict):
        raise ValueError(f"{p}: a capabilities lock needs schema cf-capabilities-lock-1 and a skills mapping")
    return data, raw


def write_lock(reg: dict, home: Path, path=None) -> dict:
    """`cf.py capabilities --pin`: record the sha256 of every resolvable skill's SKILL.md on this machine."""
    p = Path(path) if path else lock_path()
    skills = {}
    for c in reg["capabilities"]:
        if c.get("kind") == "skill" and c.get("status") == "resolved":
            loc = locate_skill(c["location"], home)
            if loc and loc.is_file():
                skills[c["id"]] = {"sha256": _sha(loc.read_bytes()), "path": str(loc)}
    data = {"schema": "cf-capabilities-lock-1", "skills": skills}
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8", newline="\n")
    return data


def load_registry(path=None, lock=None) -> dict:
    p = Path(path) if path else REGISTRY
    raw = p.read_bytes()
    reg = json.loads(raw.decode("utf-8"))
    errors = []
    if reg.get("schema") != "cf-capabilities-1":
        errors.append("registry schema must be cf-capabilities-1")
    caps = reg.get("capabilities")
    if not isinstance(caps, list) or not caps:
        raise ValueError("registry needs a capabilities list")
    seen = set()
    for c in caps:
        cid = c.get("id") if isinstance(c, dict) else None
        if not isinstance(cid, str) or cid in seen:
            errors.append(f"capability id missing or duplicated: {cid!r}")
            continue
        seen.add(cid)
        if c.get("type") not in ("infrastructure", "methodology"):
            errors.append(f"{cid}: type must be infrastructure or methodology")
        if not isinstance(c.get("mandatory"), bool):
            errors.append(f"{cid}: mandatory must be a bool")
        if c.get("status") not in ("resolved", "unresolved"):
            errors.append(f"{cid}: status must be resolved or unresolved")
        if c["status"] == "unresolved" and not str(c.get("unresolved_reason", "")).strip():
            errors.append(f"{cid}: an unresolved capability must say why")
        for r in c.get("roles", []):
            if r not in ROLES:
                errors.append(f"{cid}: unknown role {r}")
        cats = c.get("categories", [])
        if cats != "*" and any(x not in CATEGORIES for x in cats):
            errors.append(f"{cid}: unknown category in {cats}")
        if c.get("status") == "resolved" and c.get("type") == "methodology" and c.get("kind") == "skill":
            if not isinstance(c.get("location"), dict) or not c.get("preload_name"):
                errors.append(f"{cid}: a resolved skill needs location and preload_name")
        if c.get("type") == "infrastructure" and not isinstance(c.get("probes"), list):
            errors.append(f"{cid}: infrastructure needs probes")
        for f in ("observation", "application"):  # name an evidence source, or `unknown: <reason>`
            v = c.get(f)
            if not isinstance(v, str) or not v.strip() or re.fullmatch(r"unknown\W*", v.strip(), re.I):
                errors.append(f"{cid}: {f} must name an evidence source or say `unknown: <reason>` "
                              "(required since CouncilFlow 2.2; a registry written for 2.1 needs both fields on every entry, see RELEASE.md)")
    if errors:
        raise ValueError("; ".join(errors))
    # this machine's pins (task 3.1): the lock wins over a pin written into the registry by an older version, and its
    # bytes are part of the registry hash, so pinning again makes earlier preflights and bundles stale as before
    lk, lraw = load_lock(lock)
    for c in caps:
        if c.get("kind") == "skill" and c["id"] in lk.get("skills", {}):
            c["pinned_sha256"] = lk["skills"][c["id"]].get("sha256")
    reg["_sha256"], reg["_path"] = _sha(raw + (b"\0" + lraw if lraw else b"")), str(p)
    reg["_lock"] = str(Path(lock) if lock else lock_path()) if lraw else None
    return reg


def by_id(reg: dict, cid: str) -> dict:
    return next(c for c in reg["capabilities"] if c["id"] == cid)


# ---- skills: availability and resolution
def claude_home() -> Path:
    return Path(os.environ.get("CLAUDE_CONFIG_DIR") or (Path.home() / ".claude"))


def _json_file(p: Path):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def locate_skill(loc: dict, home: Path) -> Path | None:
    kind = loc.get("kind")
    if kind == "file":
        return Path(loc["path"])
    if kind == "user_skill":
        return home / "skills" / loc["name"] / "SKILL.md"
    if kind == "plugin_skill":
        data = _json_file(home / "plugins" / "installed_plugins.json") or {}
        entries = (data.get("plugins") or {}).get(loc["plugin"]) or []
        if not entries:
            return None
        return Path(entries[0]["installPath"]) / "skills" / loc["skill"] / "SKILL.md"
    return None


def plugin_enabled(loc: dict, home: Path) -> bool:
    if loc.get("kind") != "plugin_skill":
        return True
    settings = _json_file(home / "settings.json") or {}
    return (settings.get("enabledPlugins") or {}).get(loc["plugin"], True) is not False


def check_skill(cap: dict, home: Path | None = None) -> dict:
    """Is this skill really there, well formed and unchanged? Returns state + errors; never raises."""
    home = home or claude_home()
    out = {"id": cap["id"], "state": "missing", "path": None, "sha256": None, "errors": []}
    if cap["status"] == "unresolved":
        out.update(state="unresolved", errors=[f"unresolved source: {cap['unresolved_reason']}"])
        return out
    path = locate_skill(cap["location"], home)
    if path is None or not path.is_file():
        out["errors"].append(f"SKILL.md not found for {cap['id']} ({cap['location']})")
        return out
    out["path"] = str(path)
    raw = path.read_bytes()
    out["sha256"] = _sha(raw)
    try:
        fm = parse_frontmatter(raw.decode("utf-8"))
    except (ValueError, UnicodeDecodeError) as exc:
        out.update(state="malformed", errors=[f"{path}: {exc}"])
        return out
    want = cap["location"].get("skill") or cap["location"].get("name") or cap.get("skill_name")
    if want and fm.get("name") != want:
        out.update(state="malformed", errors=[f"frontmatter name {fm.get('name')!r} != expected {want!r}"])
        return out
    if str(fm.get("disable-model-invocation", "")).lower() == "true":
        out.update(state="malformed", errors=["disable-model-invocation: true skills cannot be preloaded into a subagent"])
        return out
    if not plugin_enabled(cap["location"], home):
        out.update(state="disabled", errors=[f"plugin {cap['location'].get('plugin')} is disabled in settings.json"])
        return out
    pin = cap.get("pinned_sha256")
    if not pin:
        out.update(state="unpinned", errors=[f"no pinned_sha256 for {cap['id']} on this machine: check this SKILL.md, then pin it "
                                             f"deliberately with `cf.py capabilities --pin` ({lock_path()})"])
        return out
    if pin != out["sha256"]:
        out.update(state="drifted", errors=[f"SKILL.md changed since it was pinned ({pin[:12]} != {out['sha256'][:12]})"])
        return out
    out["state"] = "resolved"
    return out


# ---- deterministic task classification
FRONT_EXT = {".html", ".htm", ".css", ".scss", ".sass", ".less", ".jsx", ".tsx", ".vue", ".svelte"}
BACK_EXT = {".py", ".go", ".rs", ".java", ".rb", ".php", ".cs", ".kt", ".sql", ".js", ".ts", ".mjs", ".cjs", ".c", ".cpp", ".h"}
DOC_EXT = {".md", ".rst", ".txt", ".adoc"}
INFRA_NAMES = {"dockerfile", "makefile", "docker-compose.yml", "docker-compose.yaml", "jenkinsfile"}
INFRA_EXT = {".tf", ".tfvars", ".hcl"}
KEYWORDS = {
    "frontend": r"\b(ui|user interface|web ?page|website|dashboard|component|layout|button|css|stylesheet|render(s|ed|ing)?|browser|screen|responsive|front-?end|interaction)\b",
    "backend": r"\b(api|endpoint|server|database|service|parser|cli|function|script|business logic|data processing|backend|back-end|sql|query|handler|module|library)\b",
    "infrastructure": r"\b(deploy(ment)?|ci/cd|ci pipeline|pipeline|build system|docker|kubernetes|terraform|infrastructure|github actions|release process)\b",
    "documentation": r"\b(documentation|readme|docs?|guide|changelog|tutorial|explain(s|ed|ing)?)\b",
}


def _file_signals(files) -> set[str]:
    sig = set()
    paths = [Path(str(f).replace("\\", "/")) for f in files]
    page_dirs = {p.parent for p in paths if p.suffix.lower() in (".html", ".htm")}
    for p in paths:
        parts = {x.lower() for x in p.parts[:-1]}
        ext, name = p.suffix.lower(), p.name.lower()
        if ext in INFRA_EXT or name in INFRA_NAMES or ".github" in parts or "workflows" in parts:
            sig.add("infrastructure")
        elif ext in DOC_EXT or "docs" in parts:
            sig.add("documentation")
        elif ext in FRONT_EXT or parts & {"frontend", "components", "ui", "site", "public", "static"}:
            sig.add("frontend")  # a script inside a UI directory is part of the interface
        elif ext in (".js", ".mjs", ".ts") and p.parent in page_dirs:
            sig.add("frontend")  # a browser script delivered next to its page is the page's own code
        elif ext in BACK_EXT:
            sig.add("backend")
    return sig


def classify(criteria: list[dict], files=(), declared=()) -> dict:
    """Pure function of the pinned criteria, the packet's files and any Lead-declared labels.

    Labels come from explicit deliverables (files) and from criteria text and commands, never from a title.
    `fullstack` means acceptance needs both frontend and backend work. Declared labels can only add categories.
    """
    text = " ".join(f"{c.get('text', '')} {c.get('command', '')}" for c in criteria).lower()
    from_files = _file_signals(files)
    from_text = {k for k, rx in KEYWORDS.items() if re.search(rx, text)}
    comps = set(declared) | from_files | from_text
    bad = [d for d in declared if d not in CATEGORIES]
    if bad:
        raise ValueError(f"unknown declared categories {bad}")
    code = comps & {"backend", "frontend", "infrastructure"}
    if not code and "documentation" in comps:
        labels = {"documentation"}
    else:
        labels = set(code)
        # documentation words next to code deliverables do not make a docs task; declared documentation does
        if "documentation" in declared:
            labels.add("documentation")
        if {"frontend", "backend"} <= labels:
            labels = (labels - {"frontend", "backend"}) | {"fullstack"}
    if not labels:
        raise ValueError("cannot classify: no deliverable file or criterion text indicates a category; pass --declare CATEGORY")
    components = sorted(comps & {"backend", "frontend", "infrastructure", "documentation"}) if "fullstack" in labels else sorted(labels)
    return {"categories": sorted(labels), "components": components,
            "signals": {"files": sorted(from_files), "criteria_text": sorted(from_text), "declared": sorted(declared)}}


def expand(categories) -> set[str]:
    """fullstack is the union of backend and frontend bundles."""
    out = set(categories)
    if "fullstack" in out:
        out |= {"backend", "frontend"}
    return out


def triggered(cap: dict, haystack: str, facts: dict) -> bool:
    t = cap.get("trigger")
    if not t or cap["id"] in facts.get("force", ()):
        return True
    if "keywords" in t and re.search(t["keywords"], haystack, re.I):
        return True
    return bool(t.get("fact")) and bool(facts.get(t["fact"]))


def adhd_decision(facts: dict) -> dict:
    """ADHD's fixed trigger. The Lead supplies structured facts; the rule, not the Lead's mood, decides.

    Triggered iff at least one unresolved decision point has two or more materially different approaches AND names an
    impact area, and the owner has not already fixed the approach. Known-root-cause bugs, syntax fixes and routine
    work are recorded as non-triggers.
    """
    impacts = {"architecture", "design", "api", "workflow", "strategy", "flexibility"}
    points = facts.get("decision_points") or []
    valid = [p for p in points if isinstance(p, dict) and len({str(a).strip().lower() for a in p.get("approaches", []) if str(a).strip()}) >= 2
             and set(p.get("impact", [])) & impacts]
    blockers = [k for k in ("owner_specified_approach", "known_root_cause", "syntax_fix", "routine_maintenance") if facts.get(k)]
    trigger = bool(valid) and "owner_specified_approach" not in blockers and not ({"known_root_cause", "syntax_fix", "routine_maintenance"} & set(blockers))
    reason = ("an unresolved decision with several materially different approaches and an impact area: "
              + "; ".join(str(p.get("question", "?")) for p in valid)) if trigger else \
             ("not triggered: " + (", ".join(blockers) if blockers else "no unresolved decision with two or more materially different approaches"))
    return {"trigger": trigger, "reason": reason, "decision_points": points, "blockers": blockers}


def nested_agents_possible(agents_dir: Path, agent: str, env=None) -> dict:
    """Can the ADHD Planner spawn parallel branches? Static evidence only: depth setting and the agent's tools."""
    env = os.environ if env is None else env
    depth = env.get("CLAUDE_CODE_MAX_SUBAGENT_SPAWN_DEPTH")
    errors = []
    if depth is not None and (not depth.isdigit() or int(depth) < 2):
        errors.append(f"CLAUDE_CODE_MAX_SUBAGENT_SPAWN_DEPTH={depth} forbids a subagent from spawning branches")
    try:
        fm = parse_frontmatter((agents_dir / f"{agent}.md").read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return {"ok": False, "errors": [f"{agent}.md: {exc}"], "runtime_verified": False}
    tools = {t.strip() for t in str(fm.get("tools", "")).split(",")}
    if "Agent" not in tools:
        errors.append(f"{agent} has no Agent tool, so it cannot run parallel branches")
    return {"ok": not errors, "errors": errors, "runtime_verified": False,
            "note": "static check; the Planner's real spawns must be proven from the transcript"}


# ---- bundles and agent files
def required_bundle(reg: dict, role: str, categories, haystack: str = "", facts: dict | None = None) -> list[dict]:
    facts = facts or {}
    cats = expand(categories)
    out = []
    for c in reg["capabilities"]:
        if c["type"] != "methodology" or role not in c.get("roles", []) or not c["mandatory"]:
            continue
        if c["categories"] != "*" and not (cats & set(c["categories"])):
            continue
        if not triggered(c, haystack, facts):
            continue
        out.append(c)
    return out


def variants_of(bundle: list[dict]) -> list[str]:
    """Keyword-triggered, preloadable skills change the fixed preload list, so they get their own agent variant."""
    return sorted({c["variant"] for c in bundle if c.get("kind") == "skill" and c["status"] == "resolved"
                   and (c.get("trigger") or {}).get("keywords") and c.get("variant")})


def conditional_variants(reg: dict, role: str, category: str) -> dict[str, list[str]]:
    cats = expand([category])
    out: dict[str, list[str]] = {}
    for c in reg["capabilities"]:
        if c["type"] == "methodology" and role in c.get("roles", []) and c.get("kind") == "skill" and c["status"] == "resolved"                 and (c.get("trigger") or {}).get("keywords") and c.get("variant") and (c["categories"] == "*" or cats & set(c["categories"])):
            out.setdefault(c["variant"], []).append(c["id"])
    return out


def agent_for(role: str, categories, adhd: bool = False, variants=()) -> str:
    cats = set(categories)
    if role == "planner":
        return "flow-planner-adhd" if adhd else "flow-planner"
    if "fullstack" in cats or {"frontend", "backend"} <= cats:
        suffix = "fullstack"
    elif "frontend" in cats:
        suffix = "frontend"
    elif "infrastructure" in cats:
        suffix = "infrastructure"
    elif "documentation" in cats and not cats & {"backend"}:
        suffix = "documentation"
    else:
        suffix = "backend"
    base = f"flow-{role}" if suffix == "backend" else f"flow-{role}-{suffix}"
    return base + "".join(f"-{v}" for v in sorted(variants))


def preload_names(bundle: list[dict]) -> list[str]:
    return sorted(c["preload_name"] for c in bundle if c.get("kind") == "skill" and c["status"] == "resolved")


def check_agent_file(agents_dir: Path, agent: str, bundle: list[dict]) -> list[str]:
    f = agents_dir / f"{agent}.md"
    try:
        fm = parse_frontmatter(f.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return [f"agent {agent}: {exc}"]
    have = fm.get("skills") or []
    if not isinstance(have, list):
        return [f"agent {agent}: skills must be a YAML list"]
    want = preload_names(bundle)
    errors = []
    if sorted(have) != want:
        errors.append(f"agent {agent} preload manifest {sorted(have)} != required bundle {want}")
    if len(have) > 32:
        errors.append(f"agent {agent} lists {len(have)} skills; Claude Code preloads only the first 32")
    return errors


# ---- infrastructure probes
def with_user_site() -> None:
    """SKILL.md runs cf.py as `python -I`, which leaves out the user's site-packages, so a `pip install --user` copy of a
    required package is invisible. Append that one directory (never the current directory or PYTHONPATH) so it is found;
    a venv's packages are already visible when its python runs cf.py (task 3.5)."""
    import site
    try:
        p = site.getusersitepackages()
    except Exception:  # some embedded Pythons have no user site
        return
    if p and os.path.isdir(p) and p not in sys.path:
        sys.path.append(p)


def _vtuple(v: str) -> tuple:
    return tuple(int(x) for x in re.findall(r"\d+", str(v).split("+")[0])[:4])


def version_ok(have: str, want: str) -> bool:
    """A compatible version: the registry names the oldest version it was checked with, and a newer one passes."""
    try:
        return _vtuple(have) >= _vtuple(want)
    except ValueError:
        return False


def _run(argv, timeout=60) -> tuple[int, str]:
    try:
        p = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
        return p.returncode, (p.stdout or "") + (p.stderr or "")
    except (OSError, subprocess.TimeoutExpired) as exc:
        return -1, f"{type(exc).__name__}: {exc}"


def probe(p: dict, ctx: dict) -> dict:
    """Run one readiness probe. Each returns {name, ok, required, detail}; unknown kinds fail closed."""
    kind, name = p.get("kind"), p.get("name", p.get("kind"))
    res = {"name": name, "kind": kind, "required": p.get("required", True), "ok": False, "detail": ""}
    try:
        if kind == "command":
            code, out = _run(p["argv"], p.get("timeout", 60))
            res["ok"] = code == 0 and (not p.get("expect") or re.search(p["expect"], out) is not None)
            res["detail"] = out.strip()[-200:]
        elif kind == "python_package":
            from importlib import metadata
            with_user_site()
            v = metadata.version(p["package"])
            res["ok"], res["detail"] = version_ok(v, p["version"]), f"{p['package']} {v} (needs >= {p['version']})"
        elif kind == "mcp_server":
            lines = ctx.get("mcp_list")
            if lines is None:
                code, out = _run(["claude", "mcp", "list"], 90)
                lines = ctx["mcp_list"] = out if code == 0 else None
                if lines is None:
                    res["detail"] = f"`claude mcp list` failed: {out.strip()[-120:]}"
                    return res
            row = next((ln for ln in lines.splitlines() if ln.strip().startswith(p["server"] + ":")), None)
            res["ok"] = bool(row) and "Connected" in row and "✔" in row
            res["detail"] = (row or f"server {p['server']} not listed").strip()[:200]
        elif kind == "http":
            try:
                with urllib.request.urlopen(p["url"], timeout=p.get("timeout", 3)) as r:
                    res["ok"], res["detail"] = r.status == 200, f"HTTP {r.status}"
            except OSError as exc:
                res["detail"] = f"unreachable: {exc}"
        elif kind == "env_equals":
            v = os.environ.get(p["var"])
            res["ok"], res["detail"] = v == p["value"], f"{p['var']}={v!r}"
        elif kind == "aurelio_router":
            res.update(aurelio_probe(p))
        elif kind == "memory_status_file":
            res.update(memory_probe(p, ctx))
        else:
            res["detail"] = f"unknown probe kind {kind!r}"
    except Exception as exc:  # a probe that crashes is a failed probe, never a pass
        res.update(ok=False, detail=f"{type(exc).__name__}: {exc}")
    return res


def aurelio_probe(p: dict) -> dict:
    from importlib import metadata
    with_user_site()
    v = metadata.version("semantic-router")
    if not version_ok(v, p["version"]):
        return {"ok": False, "detail": f"semantic-router {v} is older than {p['version']}"}
    out = route_aurelio(p["canary"], p)
    ok = out["status"] == "MATCHED" and out["route"] == p["canary_route"]
    return {"ok": ok, "detail": f"semantic-router {v}, canary {p['canary']!r} -> {out['status']} {out['route']} ({out['confidence']})"}


def memory_probe(p: dict, ctx: dict) -> dict:
    """Judge a raw `index_status` result (JSON saved by the Lead from the MCP tool) against the repo and git."""
    f = ctx.get("memory_status")
    if not f:
        return {"ok": False, "detail": "no index_status evidence; call the MCP `index_status` tool and pass --memory-status FILE"}
    st = json.loads(Path(f).read_text(encoding="utf-8"))
    root = ctx["repo_root"]
    errors = []
    if str(st.get("status")) != "ready":
        errors.append(f"index status is {st.get('status')!r}, not ready")
    # realpath: Windows can report the same directory as RUNNER~1 or runneradmin
    same = lambda p: os.path.normcase(os.path.realpath(str(p)))
    if same(st.get("root_path", "")) != same(root):
        errors.append(f"index root {st.get('root_path')!r} != repo root {str(root)!r}")
    stamp = st.get("last_scan_at") or (st.get("watch") or {}).get("last_scan_at") or st.get("indexed_at")
    try:
        t = calendar.timegm(time.strptime(str(stamp).replace("Z", ""), "%Y-%m-%dT%H:%M:%S"))
    except ValueError:
        t = None
        errors.append(f"unparseable index timestamp {stamp!r}")
    if t is not None:
        code, out = _run(["git", "-C", str(root), "log", "-1", "--format=%ct"])
        if code == 0 and out.strip().isdigit() and int(out.strip()) > t + 1:
            errors.append("index is older than the latest commit")
        code, out = _run(["git", "-C", str(root), "status", "--porcelain"])
        stale = []
        for line in (out.splitlines() if code == 0 else []):
            path = Path(root) / line[3:].strip().strip('"')
            try:
                if path.is_file() and path.stat().st_mtime > t + 1 and path.suffix in (".py", ".js", ".ts", ".tsx", ".jsx", ".html", ".css"):
                    stale.append(path.name)
            except OSError:
                pass
        if stale:
            errors.append(f"files changed after the last index scan: {stale[:5]}")
    return {"ok": not errors, "detail": "; ".join(errors) or f"ready, indexed {stamp}"}


# ---- Aurelio semantic router
def route_aurelio(tags: str, cfg: dict, routes_file: Path | None = None) -> dict:
    """Classify route tags with aurelio-labs/semantic-router (IndexedRouter + FastEmbedEncoder), offline once the model is cached."""
    with_user_site()  # a `pip install --user` copy is found under `python -I` too (task 3.5)
    try:
        from semantic_router import IndexedRouter, Route
        from semantic_router.encoders import FastEmbedEncoder
    except ImportError as exc:  # a ValueError so cf.py reports it cleanly; there is no fallback engine
        raise ValueError(f"semantic-router/fastembed not installed ({exc}); install semantic-router>=1.3.1 and fastembed>=0.9.1 (in the python that runs cf.py, or with pip install --user)") from exc
    cfgfile = json.loads((routes_file or HERE.parent / "routes.json").read_text(encoding="utf-8"))
    routes = [Route(name=r["name"], utterances=r["examples"], metadata=r["metadata"]) for r in cfgfile["routes"]]
    os.environ.setdefault("HF_HUB_OFFLINE", "1")
    router = IndexedRouter(encoder=FastEmbedEncoder(), routes=routes, confidence_threshold=cfg.get("confidence_threshold", 0.70))
    r = router(tags)
    name = getattr(r, "name", None)
    conf = round(float(getattr(r, "confidence", 0.0) or 0.0), 4)
    meta = next((x["metadata"] for x in cfgfile["routes"] if x["name"] == name), None)
    return {"engine": "aurelio-labs/semantic-router", "status": "MATCHED" if name and meta else "NO_MATCH",
            "route": name if meta else None, "confidence": conf, "metadata": meta}


# ---- agent files are generated from the registry, never hand-maintained
TEMPLATES = HERE.parent / "templates"
VARIANTS = {"worker": CATEGORIES, "verifier": CATEGORIES, "planner": ("base", "adhd")}
BROWSER_TOOLS = ("mcp__Claude_Browser__navigate, mcp__Claude_Browser__read_page, mcp__Claude_Browser__get_page_text, "
                 "mcp__Claude_Browser__computer, mcp__Claude_Browser__read_console_messages")
METHOD_ULTRA = ("Your mandatory methodology skills are preloaded (see `skills` in your frontmatter). Apply them. Work at Ponytail level "
                "**ultra**: before building, question any part of the packet the criteria do not justify, name what you skipped, and keep "
                "the diff the smallest complete change. Do not decide which skills apply; the Lead already did.")
METHOD_PLAIN = ("Your mandatory methodology skills are preloaded (see `skills` in your frontmatter). Apply them, and make the smallest change "
                "that fully meets every criterion, with no extra features.")
ADHD_STEP = ("2b. **ADHD (mandatory for this task).** The `adhd` skill is preloaded. Before you finalize the packet, run it as written: spawn its "
             "parallel, isolated Agent branches, score, cluster and converge. If you cannot spawn the branches (no Agent tool, the spawn is "
             "rejected, or the depth limit is reached), return only `{\"blocked\": \"adhd: <exact reason>\"}`. Never simulate the branches "
             "one after another and never substitute another ideation method. Add `\"adhd_result\": {\"candidates\": [...], \"selected\": "
             "\"...\", \"rationale\": \"...\", \"parallel_evidence\": [\"<agent ids or call descriptions of the parallel spawns>\"]}` to the JSON.\n")
BROWSER_STEP = ("0. **Rendered behaviour is part of your job for this task.** Open the page in a real browser with your browser tools, interact "
                "with it, read the console, and list what you saw in `rendered_evidence` (a non-empty list) in your verdict. Source review "
                "alone cannot pass a UI criterion.\n")


def render_agent(reg: dict, role: str, variant: str, templates: Path | None = None, force=()) -> tuple[str, str]:
    t = (templates or TEMPLATES) / f"{role}.md"
    text = t.read_text(encoding="utf-8").replace("{{VERSION}}", plugin_version())
    fm_text, body = re.match(r"---\n(.*?)\n---\n(.*)", text, re.S).groups()
    adhd = role == "planner" and variant == "adhd"
    cats = [] if role == "planner" else [variant]
    bundle = required_bundle(reg, role, cats, "", {"adhd_trigger": adhd, "force": set(force)})
    name = agent_for(role, cats, adhd=adhd, variants=variants_of(bundle))
    fm = parse_frontmatter("---\n" + fm_text + "\n---\n")
    lines = ["---", f"name: {name}", f"description: {fm['description']} Category: {variant}."]
    tools = fm["tools"]
    if adhd:
        tools += ", Agent"
    if role == "verifier" and variant in ("frontend", "fullstack"):
        tools += ", " + BROWSER_TOOLS
    lines += [f"model: {fm['model']}", f"effort: {fm['effort']}", f"tools: {tools}"]
    skills = preload_names(bundle)
    if skills:
        lines += ["skills:"] + [f"  - {x}" for x in skills]
    lines.append("---")
    body = body.replace("{{METHOD}}", METHOD_ULTRA if any(c["id"] == "ponytail-ultra" for c in bundle) else METHOD_PLAIN)
    body = body.replace("{{ADHD}}", ADHD_STEP if adhd else "")
    body = body.replace("{{BROWSER}}", BROWSER_STEP if role == "verifier" and variant in ("frontend", "fullstack") else "")
    return f"{name}.md", "\n".join(lines) + "\n" + body


def render_all(reg: dict, templates: Path | None = None) -> dict[str, str]:
    from itertools import combinations
    out = {}
    for role, vs in VARIANTS.items():
        for v in vs:
            groups = conditional_variants(reg, role, v) if role != "planner" else {}
            names = sorted(groups)
            for k in range(len(names) + 1):
                for combo in combinations(names, k):
                    force = [cid for n in combo for cid in groups[n]]
                    name, text = render_agent(reg, role, v, templates, force)
                    out[name] = text
    return out


# ---- host evidence: what Claude Code's own debug log says about each subagent dispatch
PRELOAD = re.compile(r"\[Agent: (?P<agent>[^\]]+)\] Preloaded skill '(?P<skill>[^']+)'")
MODEL = re.compile(r"dispatching to \w+ model=(?P<model>[\w.\-\[\]]+)")
REQUEST = re.compile(r"\[API REQUEST\].*source=agent:custom:(?P<agent>\S+)")
DONE = re.compile(r"agent_completion agentId=(?P<id>\S+) agentType=(?P<agent>\S+)")


def parse_host_log(text: str) -> list[dict]:
    """One entry per subagent dispatch in a `claude --debug-file` log: agent type, preloaded skills, model, agent id.

    A dispatch opens with its Preloaded-skill lines (or, with no skills, its first API request), keeps every later
    request of that agent type, and closes at the host's `agent_completion agentId=... agentType=...` line. The model
    is the `dispatching to ... model=` line right before the dispatch's first request.
    """
    out, open_by, last_model = [], {}, None
    for i, ln in enumerate(text.splitlines()):
        m = MODEL.search(ln)
        if m:
            last_model = (i, m.group("model"))
        p = PRELOAD.search(ln)
        if p:
            cur = open_by.get(p.group("agent"))
            if cur is None or cur["requests"]:
                cur = {"agent": p.group("agent"), "skills": [], "line": i + 1, "model": None, "agent_id": None, "requests": 0}
                out.append(cur)
                open_by[cur["agent"]] = cur
            cur["skills"].append(p.group("skill"))
            continue
        r = REQUEST.search(ln)
        if r:
            cur = open_by.get(r.group("agent"))
            if cur is None:
                cur = {"agent": r.group("agent"), "skills": [], "line": i + 1, "model": None, "agent_id": None, "requests": 0}
                out.append(cur)
                open_by[cur["agent"]] = cur
            if not cur["requests"] and last_model and i - last_model[0] <= 5:
                cur["model"] = last_model[1]
            cur["requests"] += 1
            continue
        d = DONE.search(ln)
        if d and d.group("agent") in open_by:
            open_by.pop(d.group("agent"))["agent_id"] = d.group("id")
    return out
