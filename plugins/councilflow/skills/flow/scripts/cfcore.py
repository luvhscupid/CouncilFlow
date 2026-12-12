"""CouncilFlow core: run-directory paths, hashing, JSON files, the run log, the pinned baseline and the deterministic risk floor.

Standard library only. Every other cf module builds on this one; it imports none of them."""
from __future__ import annotations

import contextlib
import fnmatch
import hashlib
import json
import os
from pathlib import Path, PureWindowsPath
import re
import sys
import time

HERE = Path(__file__).resolve().parent

import cfcaps  # noqa: E402
from cfmutation import has_cmd as _has_cmd  # noqa: E402


WORKER_TIERS = {("opus", "high"), ("opus", "medium"), ("sonnet", "high"), ("sonnet", "medium")}

TIER_RANK = {("sonnet", "medium"): 0, ("sonnet", "high"): 1, ("opus", "medium"): 2, ("opus", "high"): 3}
# Owner decision 2026-12-12: every Verifier dispatch runs on this tier, whatever the route or Planner says.
VERIFIER_TIER = {"model": "opus", "effort": "high"}
HOST_SOURCES = ("host_debug_log", "host_transcript")  # model evidence the host wrote, not the Lead's word
# Why an attempt failed decides the retry (Step 5). Only the Worker's own failures use up its attempts (max_attempts).
CAUSES = ("implementation", "missing_context", "bad_packet", "wrong_criteria", "environment", "out_of_scope", "unknown")
WORKER_CAUSES = ("implementation", "out_of_scope")
CAUSE_CAP = 2  # retries per other cause before the owner decides
VERIFIER_REDISPATCHES = 2  # invalid verdicts per attempt before the owner decides

# Headroom leaves markers like "[N items compressed ... hash=abc]"; criteria must never be compressed.
# headroom-ai 0.45 writes `<<ccr:<hex>,<type>,<size>>>`; older builds wrote "[N items compressed ... hash=abc]"
COMPRESSED = re.compile(r"compressed[^\]\n]*hash=|hash=[0-9a-f]{8,}|<<ccr:[0-9a-f]{6,}", re.I)

PACKET_FIELDS = ("task_id", "attempt", "objective", "context", "instructions", "files", "writes", "constraints",
                 "criteria", "expected_output", "tests", "decisions", "worker")

# `files` = what the Worker should read (no permission to modify); `writes` = the exact paths it may add, edit, delete or rename
VERBATIM = ("objective", "instructions", "files", "writes", "constraints", "criteria", "tests")

CRITERION_KEYS = {"id", "text", "command", "check", "timeout"}  # `check` is advisory prose, not pinned; `timeout` is pinned

TASK_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}")

BASES = ("observed", "inference", "missing", "contradictory", "unverified_claim")  # per-criterion evidence basis (required, task 1.5)

NO_PASS_BASES = ("missing", "contradictory", "unverified_claim")

VERDICT_SCHEMA = "cf-verdict-2"  # recorded in each dispatch: verdicts answering it need a basis on every criterion result

VERDICT_REQUIREMENT_FIELDS = ("rendered_evidence",)  # bundle `requirements` that name a non-empty list in the verdict


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def file_sha(path) -> str:
    return _sha(Path(path).read_bytes())


def pin_criteria(criteria) -> list[dict]:
    """Project criteria onto the fields that define acceptance (id, text, command, timeout), in order. Raises ValueError."""
    if not isinstance(criteria, list) or not criteria:
        raise ValueError("criteria must be a nonempty list")
    out = []
    for c in criteria:
        if not isinstance(c, dict):
            raise ValueError("every criterion must be an object")
        extra = sorted(set(c) - CRITERION_KEYS)
        if extra:
            raise ValueError(f"criterion has unsupported keys {extra}; allowed: {sorted(CRITERION_KEYS)}")
        if not isinstance(c.get("id"), str) or not c["id"].strip():
            raise ValueError("every criterion needs a nonempty string id")
        if not isinstance(c.get("text"), str) or not c["text"].strip():
            raise ValueError(f"criterion {c['id']} needs nonempty text")
        item = {"id": c["id"], "text": c["text"]}
        if "command" in c:
            if not isinstance(c["command"], str) or not c["command"].strip():
                raise ValueError(f"criterion {c['id']} command must be a non-empty string")
            item["command"] = c["command"]
        if "timeout" in c:
            if type(c["timeout"]) is not int or not 1 <= c["timeout"] <= 3600:
                raise ValueError(f"criterion {c['id']} timeout must be an integer from 1 to 3600 seconds")
            item["timeout"] = c["timeout"]
        out.append(item)
    ids = [i["id"] for i in out]
    if len(set(ids)) != len(ids):
        raise ValueError("duplicate criterion id")
    return out


def canonical_criteria(pinned: list[dict]) -> bytes:
    """Canonical form: UTF-8 JSON of the pinned list, list order kept, keys sorted, no whitespace, no ASCII escaping."""
    return json.dumps(pinned, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def criteria_sha256(criteria) -> str:
    return _sha(canonical_criteria(pin_criteria(criteria)))


def criteria_diff(baseline: list[dict], got: list[dict]) -> str:
    bi, gi = [c["id"] for c in baseline], [c["id"] for c in got]
    parts = []
    if [i for i in bi if i not in gi]:
        parts.append(f"missing {[i for i in bi if i not in gi]}")
    if [i for i in gi if i not in bi]:
        parts.append(f"added {[i for i in gi if i not in bi]}")
    bmap, gmap = {c["id"]: c for c in baseline}, {c["id"]: c for c in got}
    changed = [i for i in bi if i in gmap and gmap[i] != bmap[i]]
    if changed:
        parts.append(f"modified {changed}")
    if not parts and bi != gi:
        parts.append("reordered")
    return "criteria differ from the pinned baseline: " + "; ".join(parts or ["unknown difference"])


def _load(path) -> dict:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"{path}: top level must be a JSON object")
    return data


def _strings(value) -> bool:
    return isinstance(value, list) and all(isinstance(v, str) and v.strip() for v in value)


def _rule_errors(rules, names) -> list[str]:
    if not isinstance(rules, list):
        return ["risk_rules must be a list"]
    return [f"risk rule {i}: needs a known `route` and `paths`/`keywords` lists of non-blank strings" for i, r in enumerate(rules)
            if not isinstance(r, dict) or r.get("route") not in names
            or not all(_strings(r.get(k, [])) or r.get(k, []) == [] for k in ("paths", "keywords"))]


def risk_rules(cwd=None, config_path: Path = HERE.parent / "routes.json") -> tuple[dict, list, str | None]:
    """(routes config, plugin + owner risk rules, owner file sha). The owner file sits at the repository root, found
    from any subfolder; it can only add rules."""
    cfg = json.loads(Path(config_path).read_text(encoding="utf-8"))
    here = Path(cwd or Path.cwd())
    from cfexec import _git  # cfexec imports this module; a call-time import keeps the layering
    try:
        top = _git(here, "rev-parse", "--show-toplevel")
        root = Path(top.stdout.decode("utf-8", "replace").strip()) if top.returncode == 0 else here
    except OSError:
        root = here
    owner = root / ".councilflow" / "risk.json"
    if not owner.is_file():
        return cfg, list(cfg.get("risk_rules", [])), None
    extra = json.loads(owner.read_text(encoding="utf-8"))
    extra = extra.get("risk_rules") if isinstance(extra, dict) else None
    if errs := _rule_errors(extra, {r["name"] for r in cfg["routes"]}):
        raise ValueError(f"{owner}: {'; '.join(errs)}")
    return cfg, list(cfg.get("risk_rules", [])) + extra, file_sha(owner)


def sensitive(path, rules) -> bool:
    return any(fnmatch.fnmatchcase(str(path).replace("\\", "/").lower(), g.lower()) for r in rules for g in r.get("paths", []))


def route(tags: str, config_path: Path = HERE.parent / "routes.json", writes=(), criteria=(), cwd=None) -> dict:
    """Deterministic, raise-only Worker floor: the highest tier among the route tags and every risk rule that a declared
    write path or criterion text matches. No model and no network; an off-vocabulary tag is an error, never a guess.
    Rules come from routes.json plus the owner's optional <repo root>/.councilflow/risk.json, which can only add rules."""
    cfg, rules, owner_sha = risk_rules(cwd, config_path)
    names = {r["name"]: r for r in cfg["routes"]}
    by_tag = {t: r for r in cfg["routes"] for t in r["tags"]}
    rank = lambda r: TIER_RANK[(r["metadata"]["worker_model"], r["metadata"]["worker_effort"])]
    got = [t for t in (" ".join(x.lower().split()) for x in str(tags).split("|")) if t]
    unknown = [t for t in got if t not in by_tag]
    if not got or unknown:
        raise ValueError(f"route tags {unknown or [str(tags)]} are not in the vocabulary: {' | '.join(by_tag)}")
    text = " ".join(str(c.get("text", "")) if isinstance(c, dict) else str(c) for c in criteria).lower()
    matches = []
    for r in rules:
        matches += [{"route": r["route"], "by": f"path {w}"} for w in writes if sensitive(w, [r])]
        matches += [{"route": r["route"], "by": f"keyword {k!r}"} for k in r.get("keywords", [])
                    if re.search(rf"\b{re.escape(k.lower())}\b", text)]
    tag_route = max((by_tag[t] for t in got), key=rank)
    top = max([tag_route] + [names[m["route"]] for m in matches], key=rank)
    return {"engine": "deterministic", "version": cfg.get("version"), "status": "MATCHED", "tags": got, "route": tag_route["name"],
            "floor_route": top["name"], "risk_matches": matches,
            "worker_floor": {"model": top["metadata"]["worker_model"], "effort": top["metadata"]["worker_effort"]},
            "route_config_sha256": file_sha(config_path), "owner_risk_sha256": owner_sha, "input_sha256": _sha(str(tags).encode("utf-8"))}


def packet_floor(packet: dict, cwd=None, config_path: Path = HERE.parent / "routes.json") -> dict:
    """The floor recomputed from the packet's own tags, writes and criteria; the stored route field is never trusted.
    A packet built before the tag table (route name only) uses every tag of that route, which gives the same floor."""
    rt = packet.get("route") or {}
    tags = rt.get("tags")
    if not tags and rt.get("route"):
        tags = next((r["tags"] for r in json.loads(Path(config_path).read_text(encoding="utf-8"))["routes"] if r["name"] == rt["route"]), [])
    return route("|".join(tags or []), config_path, writes=packet.get("writes") or [], criteria=packet.get("criteria") or [], cwd=cwd)


def _text(v) -> bool:
    return isinstance(v, str) and bool(v.strip())


MAX_ATTEMPTS = 3  # the default; a run pins its own at `cf.py start --max-attempts N` (plan task 2.2)


def _key(e: dict) -> str:
    return json.dumps({k: v for k, v in e.items() if k != "ts"}, sort_keys=True)


def _events(path) -> list[dict]:
    """Every well-formed event. A torn or foreign line is reported on stderr and skipped, so it cannot block every task."""
    out = []
    for i, line in enumerate(Path(path).read_text(encoding="utf-8", errors="replace").splitlines(), 1):
        if not line.strip():
            continue
        try:
            e = json.loads(line)
        except ValueError:
            e = None
        if isinstance(e, dict) and "task_id" in e and "event" in e:
            out.append(e)
        else:
            print(f"warning: skipped bad line {i} of {path}", file=sys.stderr)
    return out


@contextlib.contextmanager
def _locked(path: Path):
    """Exclusive lock on a sidecar file; the OS releases it if the process dies, so it cannot go stale."""
    with open(path.with_name(path.name + ".lock"), "a+b") as fh:
        if os.name == "nt":
            import msvcrt
            fh.seek(0)
            msvcrt.locking(fh.fileno(), msvcrt.LK_LOCK, 1)  # retries for about 10 s, then OSError
            try:
                yield
            finally:
                fh.seek(0)
                msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            fcntl.flock(fh, fcntl.LOCK_EX)
            yield


def _append_event(path, event: dict) -> bool:
    """Append unless an identical event (ignoring ts) is already there; False means skipped."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with _locked(path):
        if path.exists() and _key(event) in {_key(e) for e in _events(path)}:
            return False
        event.setdefault("ts", round(time.time(), 3))
        old = path.read_bytes() if path.exists() else b""
        with open(path, "a", encoding="utf-8", newline="\n") as f:
            if old and not old.endswith(b"\n"):  # a torn last line must not swallow this event
                f.write("\n")
            f.write(json.dumps(event, sort_keys=True) + "\n")
    return True


CF_EVENTS = ("start", "dispatch", "verdict", "end")  # lifecycle events only cf.py writes; `log` refuses them (plan task 2.1)


def _ended(runs: Path, task: str) -> str | None:
    """The outcome of the task's cf-written end event in the runs log, or None while it is open."""
    if not Path(runs).is_file():
        return None
    ends = [e for e in _events(runs) if e.get("task_id") == task and e.get("event") == "end"]
    return ends[0].get("outcome") or "unknown" if ends else None


def _cf_event(d: Path, event: dict) -> None:
    """Append a lifecycle event for run directory d to its runs log (d.parent/runs.jsonl, where `cf.py start` put it)."""
    log = Path(d).parent / "runs.jsonl"
    if log.is_file():
        _append_event(log, {"task_id": Path(d).name, **event, "source": "cf"})


def _norm(p) -> str:
    p = str(p).replace("\\", "/")
    while p.startswith("./"):
        p = p[2:]
    return p


def _tier(packet: dict, role: str) -> dict:
    if role == "verifier":  # fixed: route tags, NO_MATCH and the Planner can neither lower nor pick it
        return dict(VERIFIER_TIER)
    return {"model": packet["worker"]["model"], "effort": packet["worker"]["effort"]}


def all_commands(packet: dict) -> bool:
    return all(_has_cmd(c) for c in packet["criteria"])


def any_command(packet: dict) -> bool:
    return any(_has_cmd(c) for c in packet["criteria"])


def _latest(d: Path) -> int | None:
    nums = [int(m.group(1)) for p in d.glob("packet-a*.json") if (m := re.fullmatch(r"packet-a(\d+)\.json", p.name))]
    return max(nums) if nums else None


def _paths(d: Path, n: int) -> dict:
    return {k: d / f"{k}-a{n}.json" for k in ("packet", "report", "check", "mutation", "dispatch", "verdict")}


# ---- baseline: the criteria pinned at `start`
# shortcut: baseline.json and the hash in the runs log sit in files any process with write access can edit together;
# upgrade to a signature or a store outside the agents' write reach if that threat matters.
def max_attempts(base: dict) -> int:
    """The attempt limit pinned in baseline.json at start (3 for a baseline written before the pin existed)."""
    n = base.get("max_attempts", MAX_ATTEMPTS)
    return n if isinstance(n, int) and not isinstance(n, bool) and 1 <= n <= 10 else MAX_ATTEMPTS


def write_baseline(d: Path, task_id: str, criteria, attempts: int = MAX_ATTEMPTS) -> tuple[dict, bool]:
    pinned = pin_criteria(criteria)
    base = {"schema": "cf-baseline-1", "task_id": task_id, "criteria": pinned,
            "criteria_sha256": _sha(canonical_criteria(pinned)), "max_attempts": attempts}
    f = d / "baseline.json"
    if f.exists():
        old = _load(f)
        if {k: v for k, v in old.items() if k != "max_attempts"} != {k: v for k, v in base.items() if k != "max_attempts"}:
            raise ValueError("baseline already pinned with different criteria; criteria are fixed for the task")
        if max_attempts(old) != attempts:
            raise ValueError(f"baseline already pinned with max_attempts {max_attempts(old)}; the limit is fixed at start")
        return old, False
    d.mkdir(parents=True, exist_ok=True)
    with open(f, "x", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(base, indent=2, ensure_ascii=False) + "\n")
    return base, True


def load_baseline(d: Path, log: Path | None = None) -> dict:
    f = d / "baseline.json"
    if not f.is_file():
        raise ValueError(f"no baseline.json in {d}; start the task with `start --criteria FILE`")
    base = _load(f)
    pinned = pin_criteria(base.get("criteria"))
    if base.get("criteria") != pinned or base.get("criteria_sha256") != _sha(canonical_criteria(pinned)):
        raise ValueError("baseline.json is inconsistent: its criteria do not match its recorded hash")
    if base.get("task_id") != d.name:
        raise ValueError(f"baseline.json belongs to task {base.get('task_id')!r}, not {d.name!r}")
    log = log if log is not None else d.parent / "runs.jsonl"
    if Path(log).exists():
        pins = [e.get("criteria_sha256") for e in _events(log)
                if e.get("task_id") == base["task_id"] and e.get("event") == "start" and "criteria_sha256" in e]
        if not pins:
            raise ValueError("the runs log has no pinned start event for this task")
        if any(p != base["criteria_sha256"] for p in pins):
            raise ValueError("baseline.json does not match the criteria hash the runs log recorded at start")
        limits = [e["max_attempts"] for e in _events(log) if e.get("task_id") == base["task_id"]
                  and e.get("event") == "start" and "max_attempts" in e]
        if any(m != max_attempts(base) for m in limits):
            raise ValueError("baseline.json does not match the max_attempts the runs log recorded at start")
    return base


# ---- capability evidence: four separate states per role and capability, read from files that already exist
def _try(path) -> dict | None:
    try:
        return _load(path)
    except (OSError, ValueError):
        return None


def _run_root(d: Path) -> str:
    """The repository a run works in: start-snapshot.json's root, else the current directory."""
    return str((_try(Path(d) / "start-snapshot.json") or {}).get("root") or Path.cwd().resolve())


def _load_or_empty(path) -> dict:
    try:
        data = _load(path)
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _claimed(path):
    """The `verdict` value a role file claims, stripped and upper-cased (so "fail " counts as FAIL), or None; never raises
    (an unparseable file claims nothing)."""
    v = _load_or_empty(path).get("verdict")
    return v.strip().upper() if isinstance(v, str) else None


LEDGER = "verdicts.jsonl"  # append-only record of every verdict file `cf.py save-json` wrote or `cf.py next` saw claim FAIL


def _ledger_append(d: Path, entry: dict) -> None:
    f = Path(d) / LEDGER
    with _locked(f):
        with open(f, "a", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps(entry, sort_keys=True) + "\n")


def _ledger(d: Path) -> list[dict]:
    try:
        lines = (Path(d) / LEDGER).read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return []
    out = []
    for line in lines:
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if isinstance(e, dict) and isinstance(e.get("attempt"), int) and isinstance(e.get("sha256"), str):
            out.append(e)
    return out


def _set_aside(d: Path, src: Path, kind: str, n: int) -> Path:
    """Move src to rejected/<kind>-a<n>-<ms>.json without ever overwriting (time.time() is coarse on Windows)."""
    rejected = Path(d) / "rejected"
    rejected.mkdir(exist_ok=True)
    ms = int(time.time() * 1000)
    while (rejected / f"{kind}-a{n}-{ms}.json").exists():
        ms += 1
    dest = rejected / f"{kind}-a{n}-{ms}.json"
    src.replace(dest)
    return dest


# ---- Stage 3: classification, preflight, bundles, evidence (rules live in cfcaps and capabilities.json)
def _write_json(path: Path, data) -> None:
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


def _registry(path=None) -> dict:
    return cfcaps.load_registry(path)


def _fail(errors) -> int:
    print(json.dumps({"valid": False, "errors": errors}, indent=2), file=sys.stderr)
    return 2
