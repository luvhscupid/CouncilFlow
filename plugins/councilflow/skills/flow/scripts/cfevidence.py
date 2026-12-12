"""CouncilFlow evidence: what each role ran with, and whether that evidence still holds.

Stage 3 capability evidence (classification, preflight, bundles, model and host records), the tool-use log, FAIL and
check ledgers, the Worker-dispatch checks, and doctor's machine checks. Imports cfcore and cfexec only."""
from __future__ import annotations

import contextlib
import json
import os
from pathlib import Path, PureWindowsPath
import re
import secrets
import sys
import time

HERE = Path(__file__).resolve().parent

import cfcaps  # noqa: E402
from cfcore import (  # noqa: E402
    HOST_SOURCES, VERIFIER_TIER, VERDICT_SCHEMA, WORKER_TIERS, _cf_event, _fail, _rule_errors, _run_root, _set_aside, _sha, any_command, _claimed, _events, _latest, _ledger,
    _ledger_append, _load, _load_or_empty, _paths, _registry, _strings, _text, _tier, _try, _write_json,
    all_commands, file_sha, load_baseline,
)
from cfexec import (  # noqa: E402
    _reported_files, _tree_diff, _tree_hashes, _tree_state, repo_state, state_id,
)


MCP_SERVERS = {"headroom": lambda s: s == "headroom", "codebase-memory": lambda s: "codebase-memory" in s}


def _first_ts(bundle: dict) -> float | None:
    """When this attempt's bundle was first resolved; `ts` moves on every re-resolve, `first_ts` does not."""
    t = bundle.get("first_ts", bundle.get("ts"))
    return t if isinstance(t, (int, float)) else None


def _tool_calls(d: Path, role: str, n: int, bundle: dict) -> list[dict] | None:
    """tool-log.jsonl entries (written by hooks/toollog.py) of this role's agent between this attempt's bundle and the
    next one for the role. None means there is no readable log. Bad lines are skipped."""
    try:
        lines = (d / "tool-log.jsonl").read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return None
    start, agent = _first_ts(bundle), bundle.get("agent")
    if start is None or not _text(agent):
        return []
    kind, floor = ("worker", 0) if role == "planner" else (role, n)
    later = [_first_ts(_try(f) or {}) for f in d.glob(f"bundle-{kind}-a*.json")
             if (m := re.fullmatch(rf"bundle-{kind}-a(\d+)\.json", f.name)) and int(m.group(1)) > floor]
    if None in later:  # a later bundle with no usable time leaves the window unbounded: claim nothing
        return []
    end = min(later, default=float("inf"))
    out = []
    for line in lines:
        try:
            e = json.loads(line)
            if e["agent"] == f"councilflow:{agent}" and start <= e["ts"] < end and isinstance(e["tool"], str):
                out.append(e)
        except (ValueError, KeyError, TypeError, RecursionError):
            continue
    return out


def capability_summary(report: dict) -> dict:
    """Lists of `role:capability`. They are separate dimensions, not a partition: one capability can appear in several.

    `mandatory_satisfied` means mandatory, CONFIGURED and (for skills) PRELOADED: the bundle requirement `end verified`
    enforces. It does not mean observed or applied; those are the other lists."""
    out = {k: [] for k in ("mandatory_satisfied", "unavailable", "configured_not_observed", "observed_application_unverified",
                           "application_evidenced")}
    for role, r in report["roles"].items():
        for row in r["rows"]:
            tag, obs, app = f"{role}:{row['capability']}", row["observed"]["state"], row["applied"]["state"]
            if row["mandatory"] and row["configured"] and row["preloaded"] in (True, None):
                out["mandatory_satisfied"].append(tag)
            if not row["configured"]:
                out["unavailable"].append(tag)
            else:
                if obs != "observed":
                    out["configured_not_observed"].append(tag)
            if obs == "observed" and app != "evidenced":
                out["observed_application_unverified"].append(tag)
            if app == "evidenced":
                out["application_evidenced"].append(tag)
    return out


def _erased_fails(d: Path, n: int) -> list[str]:
    """FAIL verdicts the ledger recorded for attempt n whose file is neither verdict-a<n>.json nor kept in rejected/."""
    p = _paths(d, n)["verdict"]
    kept = {file_sha(f) for f in [p, *_rejected(d, n, "verdict")] if f.is_file()}
    return [e["sha256"] for e in _ledger(d) if e["attempt"] == n and e.get("kind", "verdict") == "verdict"
            and str(e.get("verdict", "")).strip().upper() == "FAIL" and e["sha256"] not in kept]


def _erased_checks(d: Path, n: int) -> list[str]:
    """Command checks the ledger recorded for attempt n whose file is neither check-a<n>.json nor kept in rejected/."""
    p = _paths(d, n)["check"]
    kept = {file_sha(f) for f in [p, *_rejected(d, n, "check")] if f.is_file()}
    return [e["sha256"] for e in _ledger(d) if e["attempt"] == n and e.get("kind") == "check" and e["sha256"] not in kept]


def _note_fail(d: Path, n: int) -> None:
    """A verdict file that claims FAIL but was not saved through `cf.py save-json` (the Lead wrote it some other way) is
    recorded the first time `cf.py next` sees it, so deleting it afterwards cannot re-roll the attempt."""
    f = _paths(d, n)["verdict"]
    if _claimed(f) == "FAIL":
        sha = file_sha(f)
        if not any(e["sha256"] == sha for e in _ledger(d)):
            _ledger_append(d, {"attempt": n, "sha256": sha, "verdict": "FAIL", "seen_by": "cf.py next", "ts": round(time.time(), 3)})


def _rejected(d: Path, n: int, kind: str) -> list[Path]:
    return sorted(Path(d).glob(f"rejected/{kind}-a{n}-*.json"))


def classify_run(d: Path, files=(), declared=()) -> dict:
    base = load_baseline(d)
    new = cfcaps.classify(base["criteria"], list(files), list(declared))
    rec = {"schema": "cf-classification-1", "task_id": base["task_id"], "criteria_sha256": base["criteria_sha256"],
           "files": sorted(set(files)), "declared": sorted(set(declared)), **new}
    f = d / "classification.json"
    if f.exists():
        old = _load(f)
        if not set(old["categories"]) <= set(new["categories"]) and not set(cfcaps.expand(old["categories"])) <= set(cfcaps.expand(new["categories"])):
            raise ValueError(f"classification may only grow: {old['categories']} -> {new['categories']}")
        rec["files"] = sorted(set(old["files"]) | set(files))
        rec["declared"] = sorted(set(old["declared"]) | set(declared))
        rec.update(cfcaps.classify(base["criteria"], rec["files"], rec["declared"]))
    _write_json(f, rec)
    return rec


def load_classification(d: Path) -> dict:
    f = d / "classification.json"
    if not f.is_file():
        raise ValueError("no classification.json; run `cf.py classify`")
    rec, base = _load(f), load_baseline(d)
    again = cfcaps.classify(base["criteria"], rec.get("files", []), rec.get("declared", []))
    if rec.get("categories") != again["categories"] or rec.get("criteria_sha256") != base["criteria_sha256"]:
        raise ValueError("classification.json does not follow from the pinned criteria and its recorded files")
    return rec


def haystack(d: Path, base: dict, cls: dict) -> str:
    return " ".join([c["text"] + " " + c.get("command", "") for c in base["criteria"]] + list(cls.get("files", [])))


def preflight_run(d: Path, registry=None, memory_status=None, repo_root=".") -> dict:
    reg, cls = _registry(registry), load_classification(d)
    ctx = {"repo_root": Path(repo_root).resolve(), "memory_status": memory_status, "run_dir": d}
    cats = cfcaps.expand(cls["categories"]) | set(cls["categories"])
    results, blocked_by = [], []
    for c in reg["capabilities"]:
        if c["type"] != "infrastructure":
            continue
        if not cats & set(c["categories"]):
            results.append({"id": c["id"], "applicable": False, "reason": f"not applicable to categories {cls['categories']} (registry rule)"})
            continue
        rows = [cfcaps.probe(p, ctx) for p in c["probes"]]
        failed = [r for r in rows if r["required"] and not r["ok"]]
        results.append({"id": c["id"], "applicable": True, "mandatory": c["mandatory"], "ok": not failed, "probes": rows,
                        "limitations": c.get("limitations", "")})
        if failed and c["mandatory"]:
            blocked_by.append(f"{c['id']}: " + "; ".join(f"{r['name']}: {r['detail']}" for r in failed))
    rec = {"schema": "cf-preflight-1", "task_id": cls["task_id"], "registry_sha256": reg["_sha256"], "categories": cls["categories"],
           "ts": round(time.time(), 3), "ok": not blocked_by, "blocked_by": blocked_by, "results": results}
    _write_json(d / "preflight.json", rec)
    return rec


def adhd_run(d: Path, facts: dict) -> dict:
    base = load_baseline(d)
    dec = cfcaps.adhd_decision(facts)
    rec = {"schema": "cf-adhd-1", "task_id": base["task_id"], **dec}
    _write_json(d / "adhd.json", rec)
    return rec


def _lead_called(d: Path, tool: str) -> bool:
    """A successful call to `tool` by the main session, as hooks/toollog.py recorded it. It shows the call happened,
    not what was passed to it."""
    try:
        lines = (d / "tool-log.jsonl").read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return False
    for line in lines:
        try:
            e = json.loads(line)
            if e["agent"] == "lead" and e["tool"] == tool and e["ok"] is True:
                return True
        except (ValueError, KeyError, TypeError):
            continue
    return False


# ---- Codebase Memory freshness: the index is accepted only for the exact working state it was built from
INDEX_TRIES = cfcaps.INDEX_TRIES  # Owner policy 2026-12-12: index, retry once, then recorded Grep/Read fallback


def _retrieval(d: Path) -> dict:
    r = _try(d / "retrieval.json")
    return r if isinstance(r, dict) and isinstance(r.get("points"), dict) else {"schema": "cf-retrieval-1", "points": {}}


def index_begin(d: Path, point: str, cwd=".") -> dict:
    """State S1, captured right before the Lead (re)indexes. Raises when the state cannot be determined: never guess."""
    rec, st = _retrieval(d), repo_state(Path(cwd))
    if st is None:
        raise ValueError("the repository state cannot be determined (no git repository or git failed); stop")
    p = rec["points"].setdefault(point, {"attempts": [], "mode": None})
    if p.get("mode") == "fallback":
        raise ValueError(f"retrieval for {point} is already in Grep/Read fallback ({p.get('reason')})")
    p["pending"] = {"begin_ts": round(time.time(), 3), "s1_id": state_id(st), "root": st["root"], "head": st["head"]}
    _write_json(d / "retrieval.json", rec)
    return p["pending"]


def index_end(d: Path, point: str, memory_status=None, unavailable: str | None = None, cwd=".") -> dict:
    """State S2 plus the server's index_status. Accept the index only if it is ready, rooted at this worktree, scanned
    after S1, and S1 == S2. A failed try is recorded; the second failure switches this point to Grep/Read fallback."""
    rec = _retrieval(d)
    p = rec["points"].get(point) or {}
    pend = p.pop("pending", None)
    if not pend:
        raise ValueError(f"no pending index for {point}; run `cf.py index {d} begin --point {point}` first")
    st = repo_state(Path(cwd))
    if st is None:
        raise ValueError("the repository state cannot be determined (no git repository or git failed); stop")
    errors = []
    if unavailable is not None:
        errors.append(f"Codebase Memory unavailable: {unavailable or 'no reason given'}")
    else:
        status = json.loads(Path(memory_status).read_text(encoding="utf-8"))
        errors += cfcaps.index_errors(status, st["root"], pend["begin_ts"])
    if state_id(st) != pend["s1_id"] or os.path.normcase(st["root"]) != os.path.normcase(pend["root"]):
        errors.append("the repository state changed while indexing (S1 != S2)")
    p.setdefault("attempts", []).append({**pend, "end_ts": round(time.time(), 3), "s2_id": state_id(st), "ok": not errors,
                                         "errors": errors})
    if not errors:
        p.update(mode="mcp", state_id=state_id(st), root=st["root"], head=st["head"], reason=None)
    elif sum(1 for a in p["attempts"] if not a["ok"]) >= INDEX_TRIES:
        p.update(mode="fallback", state_id=state_id(st), root=st["root"], head=st["head"],
                 reason="; ".join(errors), retrieval="Grep/Read")
    else:
        p.update(mode=None)
    rec["points"][point] = p
    _write_json(d / "retrieval.json", rec)
    return {"point": point, "ok": not errors, "errors": errors, "mode": p["mode"],
            "next": "use Codebase Memory" if p["mode"] == "mcp" else "use Grep/Read; never claim graph results"
            if p["mode"] == "fallback" else f"retry once: index again, then `cf.py index {d} begin/end --point {point}`"}


def retrieval_status(d: Path, point: str, cwd=".") -> tuple[dict | None, str | None]:
    """(decision, problem) for a dispatch point. An accepted index whose state no longer matches the tree is stale."""
    p = _retrieval(d)["points"].get(point)
    if not p or p.get("mode") not in ("mcp", "fallback"):
        return None, (f"no Codebase Memory decision for {point}: run `cf.py index {d} begin --point {point}`, call "
                      "index_repository, save index_status, then `cf.py index ... end`")
    if p["mode"] == "mcp":
        st = repo_state(Path(cwd))
        if st is None:
            return None, "the repository state cannot be determined; stop"
        if state_id(st) != p.get("state_id"):
            return None, f"the repository changed since the index for {point} was accepted; index again (begin/end)"
    return {"point": point, "mode": p["mode"], "reason": p.get("reason"), "state_id": p.get("state_id"),
            "root": p.get("root"), "head": p.get("head")}, None


def _index_gated(reg: dict, role: str, categories) -> bool:
    """True when the registry has an applicable capability with an `index_state` probe (real Codebase Memory)."""
    cats = cfcaps.expand(categories) | set(categories)
    return any(c["type"] == "infrastructure" and role in c.get("roles", []) and cats & set(c["categories"])
               and any(p.get("kind") == "index_state" for p in c.get("probes", [])) for c in reg["capabilities"])


def resolve_run(d: Path, role: str, registry=None, home=None, agents=None) -> dict:
    """Resolve one role's mandatory bundle. Blocked (and recorded as blocked) if anything is missing, disabled,
    malformed, drifted, unresolved, wrongly preloaded, or if the global preflight did not pass."""
    reg, cls, base = _registry(registry), load_classification(d), load_baseline(d)
    agents = Path(agents) if agents else cfcaps.AGENTS
    home = Path(home) if home else cfcaps.claude_home()
    n = _latest(d) if role != "planner" else 0
    if role != "planner" and n is None:
        raise ValueError("no packet yet; a worker or verifier bundle is resolved per attempt")
    facts, adhd_rec = {}, None
    if (d / "adhd.json").is_file():
        adhd_rec = _load(d / "adhd.json")
        facts["adhd_trigger"] = bool(adhd_rec.get("trigger"))
    elif role == "planner":
        raise ValueError("no adhd.json; the Lead must apply the ADHD trigger rule first (`cf.py adhd`)")
    bundle = cfcaps.required_bundle(reg, role, cls["categories"], haystack(d, base, cls), facts)
    agent = cfcaps.agent_for(role, cls["categories"], adhd=bool(facts.get("adhd_trigger")), variants=cfcaps.variants_of(bundle))
    blocked_by, caps_out = [], []
    pre, fresh_pf = d / "preflight.json", {}
    try:
        pf = _load(pre)
        if not pf.get("ok"):
            blocked_by.append("infrastructure preflight did not pass: " + "; ".join(pf.get("blocked_by", [])))
        if pf.get("registry_sha256") != reg["_sha256"] or pf.get("categories") != cls["categories"]:
            blocked_by.append("preflight.json is stale: it was made for another registry or classification")
        else:
            fresh_pf = {r.get("id"): r for r in pf.get("results", []) if isinstance(r, dict)}
    except (OSError, ValueError):
        blocked_by.append("no preflight.json; run `cf.py preflight` before any dispatch")
    for c in bundle:
        entry = {"id": c["id"], "name": c["name"], "kind": c.get("kind"), "preload_name": c.get("preload_name"),
                 "mandatory": c["mandatory"], "limitations": c.get("limitations", "")}
        if c.get("kind") == "skill":
            r = cfcaps.check_skill(c, home)
            entry.update(state=r["state"], path=r["path"], sha256=r["sha256"], errors=r["errors"])
            ok = r["state"] == "resolved"
        elif c.get("kind") == "builtin":
            src = c["source"].split(" ")[0]
            ok = (Path(".") / src).is_file() or (agents / Path(src).name).is_file()
            entry.update(state="resolved" if ok else "missing", errors=[] if ok else [f"in-repo source {src} not found"])
        else:  # requirement
            ok = c["status"] == "resolved"
            entry.update(state="resolved" if ok else "unresolved", errors=[], requirement=c.get("requirement"))
        entry["evidence"] = {"available": entry["state"] not in ("missing", "unresolved"), "resolved": ok, "configured": False,
                             "loaded": "unverified", "applied": "unverified", "verified": "unverified"}
        if not ok and c["mandatory"]:
            blocked_by.append(f"{c['id']}: {entry['state']}: " + "; ".join(entry["errors"]))
        caps_out.append(entry)
    if role == "worker":
        for c in reg["capabilities"]:
            if c.get("lead_call") and not _lead_called(d, c["lead_call"]):
                blocked_by.append(f"{c['id']}: the Lead has not run `{c['lead_call']}` in this run (no successful call in "
                                  "tool-log.jsonl); call it, then resolve again")
    retrieval = None
    if role in ("worker", "verifier") and _index_gated(reg, role, cls["categories"]):
        retrieval, problem = retrieval_status(d, f"{role}-a{n}")
        if problem:
            blocked_by.append(f"codebase-memory: {problem}")
    manifest_errors = cfcaps.check_agent_file(agents, agent, bundle)
    blocked_by += manifest_errors
    for e in caps_out:
        e["evidence"]["configured"] = not manifest_errors and e.get("kind") == "skill" and e["state"] == "resolved"
        e["evidence"]["status"] = cfcaps.LOAD_STATUS if e["evidence"]["configured"] else \
            cfcaps.NO_PRELOAD_STATUS if e.get("kind") in ("builtin", "requirement") and e["state"] == "resolved" else "not_configured"
    if role == "planner" and facts.get("adhd_trigger"):
        nest = cfcaps.nested_agents_possible(agents, agent)
        if not nest["ok"]:
            blocked_by += [f"adhd: {x}" for x in nest["errors"]]
    cats = cfcaps.expand(cls["categories"]) | set(cls["categories"])
    infra = [{"id": c["id"], "name": c["name"], "kind": "infrastructure", "mandatory": c["mandatory"],
              "resolved": bool(fresh_pf.get(c["id"], {}).get("applicable") and fresh_pf.get(c["id"], {}).get("ok"))}
             for c in reg["capabilities"] if c["type"] == "infrastructure" and role in c.get("roles", []) and cats & set(c["categories"])]
    rec = {"schema": "cf-bundle-1", "task_id": base["task_id"], "role": role, "attempt": n, "categories": cls["categories"],
           "registry_sha256": reg["_sha256"], "agent": agent, "preload_manifest": cfcaps.preload_names(bundle),
           "requirements": [e["requirement"] for e in caps_out if e.get("requirement")],
           "capabilities": caps_out, "infrastructure": infra, **({"retrieval": retrieval} if retrieval else {}),
           "blocked": bool(blocked_by), "blocked_by": blocked_by, "ts": round(time.time(), 3)}
    out = d / (f"bundle-{role}.json" if role == "planner" else f"bundle-{role}-a{n}.json")
    first = _first_ts(_try(out) or {})
    rec["first_ts"] = rec["ts"] if first is None else first
    _write_json(out, rec)
    return rec


def record_model(d: Path, role: str, attempt: int, effective: str, source: str, packet: dict,
                 source_kind: str = "lead_claim", effort: str | None = None, extra: dict | None = None) -> dict:
    """model-<role>-aN.json. `source_kind` says who produced the evidence: the host (debug log, subagent transcript) or
    the Lead's own claim. Only host evidence can satisfy the Verifier gate (stage3_errors)."""
    tier = _tier(packet, role) if role in ("worker", "verifier") else {"model": "sonnet", "effort": None}
    intended = tier["model"]
    routed = (packet.get("route") or {}).get("route")
    if not effective or effective == "unverified":
        status = "unverified"
    else:
        status = "match" if intended.lower() in effective.lower() else "mismatch"  # alias `sonnet` vs id `claude-sonnet-5-5`
        if status == "match" and effort is not None and tier["effort"] and effort != tier["effort"]:
            status = "mismatch"
    rec = {"schema": "cf-model-1", "task_id": packet["task_id"], "role": role, "attempt": attempt, "intended": intended,
           "intended_effort": tier["effort"], "router_route": routed, "floor_route": (packet.get("route") or {}).get("floor_route"),
           "effective": effective or "unverified", "effective_effort": effort or "unknown", "source": source,
           "source_kind": source_kind, "status": status, **(extra or {})}
    old = _load_or_empty(d / f"model-{role}-a{attempt}.json")
    if old.get("status") == "mismatch" and (status != "mismatch" or old.get("effective") != rec["effective"]):
        # once a role is seen on the wrong model, a later "unverified" or "match" claim cannot replace it (reviewer B, F2)
        raise ValueError(f"a recorded model mismatch stays: the {role} of attempt {attempt} ran on {old.get('effective')}, "
                         f"not {old.get('intended')}; that attempt cannot be verified (retry it on the intended model)")
    _write_json(d / f"model-{role}-a{attempt}.json", rec)
    return rec


def find_transcript(agent_id: str, home: Path | None = None) -> Path:
    """The host's transcript of one subagent: <claude home>/projects/*/*/subagents/agent-<id>.jsonl."""
    if not re.fullmatch(r"[A-Za-z0-9_-]{6,64}", agent_id or ""):
        raise ValueError(f"agent id {agent_id!r} is not a host agent id")
    hits = sorted((Path(home) if home else cfcaps.claude_home()).glob(f"projects/*/*/subagents/agent-{agent_id}.jsonl"))
    if len(hits) != 1:
        raise ValueError(f"expected one host transcript for agent {agent_id}, found {len(hits)}")
    return hits[0]


def transcript_evidence(d: Path, role: str, attempt: int, transcript: Path, plugin: str = "councilflow") -> dict:
    """Model, effort, tokens and time of one dispatch, read from the transcript Claude Code wrote for that subagent
    (`agent-<id>.jsonl`, with `agent-<id>.meta.json` naming the agent type). Host-written, but a plain local file: it shows
    which model the API reported, not that nobody edited the file afterwards."""
    transcript = Path(transcript)
    bundle = _load(d / f"bundle-{role}-a{attempt}.json")
    want = f"{plugin}:{bundle['agent']}"
    meta = _load(transcript.with_name(transcript.name[:-len(".jsonl")] + ".meta.json"))
    if meta.get("agentType") != want:
        raise ValueError(f"the transcript is of {meta.get('agentType')!r}, not {want!r}")
    models, efforts, ids, stamps, requests = set(), set(), set(), [], {}
    for line in transcript.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if not isinstance(e, dict):
            continue
        if isinstance(e.get("timestamp"), str):
            stamps.append(e["timestamp"])
        if e.get("type") != "assistant" or not isinstance(e.get("message"), dict):
            continue
        m = e["message"]
        if isinstance(m.get("model"), str) and m["model"] != "<synthetic>":
            models.add(m["model"])
        if isinstance(e.get("effort"), str):
            efforts.add(e["effort"])
        if isinstance(e.get("agentId"), str):
            ids.add(e["agentId"])
        u = m.get("usage")
        if isinstance(u, dict):  # one API request can span several lines; its last usage counts once
            requests[e.get("requestId") or id(e)] = u
    if not models:
        raise ValueError("the transcript has no assistant message with a model")
    agent_id = ids.pop() if len(ids) == 1 else None
    for f in d.glob(f"model-{role}-a*.json"):
        if f.name != f"model-{role}-a{attempt}.json" and agent_id and _load_or_empty(f).get("agent_id") == agent_id:
            raise ValueError(f"agent {agent_id} is already recorded in {f.name}; every attempt needs its own dispatch")
    tok = {k: sum(int(u.get(k) or 0) for u in requests.values())
           for k in ("input_tokens", "output_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")} if requests else None
    seconds = None
    with contextlib.suppress(ValueError, IndexError):
        t = sorted(time.mktime(time.strptime(s[:19], "%Y-%m-%dT%H:%M:%S")) for s in stamps)
        seconds = t[-1] - t[0]
    model = models.pop() if len(models) == 1 else "mixed:" + ",".join(sorted(models))
    effort = efforts.pop() if len(efforts) == 1 else ("mixed:" + ",".join(sorted(efforts)) if efforts else None)
    return record_model(d, role, attempt, model, f"host transcript {transcript.name}", _load(_paths(d, attempt)["packet"]),
                        source_kind="host_transcript", effort=effort,
                        extra={"agent_id": agent_id, "tokens": tok, "seconds": seconds, "api_requests": len(requests)})


def host_evidence(d: Path, role: str, attempt: int, log_text: str, occurrence: int | None = None, plugin: str = "councilflow") -> dict:
    """Read a Claude Code debug log: which skills the host preloaded into this role's subagent and which model it ran on.

    This is host-produced evidence (not the agent's word). It exists only when the session ran with a debug log.
    """
    bundle_file = d / f"bundle-{role}-a{attempt}.json" if role != "planner" else d / "bundle-planner.json"
    bundle = _load(bundle_file)
    agent = f"{plugin}:{bundle['agent']}"
    runs = [r for r in cfcaps.parse_host_log(log_text) if r["agent"] == agent]
    if not runs:
        raise ValueError(f"the debug log shows no dispatch of {agent}")
    # a dispatch already recorded for another attempt of this role is that attempt's evidence, never this one's
    # the same dispatch: equal agent ids when both are known; otherwise the same opening log line (the id appears only once
    # a dispatch completes). Across different log files a line number alone can collide: that is refused, never guessed.
    records = [(f.name, h) for f in d.glob(f"host-evidence-{role}-a*.json")
               if f.name != f"host-evidence-{role}-a{attempt}.json" and (h := _load_or_empty(f))]

    def claimed_by(r):
        for name, h in records:
            ids = (r.get("agent_id"), h.get("agent_id"))
            if (ids[0] == ids[1]) if all(ids) else r["line"] == h.get("log_line"):
                return name
        return None
    if occurrence:
        run_ = runs[occurrence - 1]
        if claimed_by(run_):  # a line match without ids cannot be told from reuse: fail closed
            raise ValueError(f"dispatch {occurrence} of {agent} is already recorded in {claimed_by(run_)}; if that "
                             "was another log file, re-record the earlier attempt from a log that shows its agent id")
    else:
        free = [r for r in runs if not claimed_by(r)]
        if not free:
            raise ValueError(f"every dispatch of {agent} in the debug log is already recorded for another attempt "
                             f"({', '.join(sorted({n for n, _ in records}))}); attempt {attempt} has no dispatch in this log")
        if len(free) > 1:  # picking one would guess which attempt it belongs to
            raise ValueError(f"the debug log shows {len(free)} unrecorded dispatches of {agent} (occurrences "
                             f"{', '.join(str(runs.index(r) + 1) for r in free)}); pass --occurrence N for attempt {attempt}")
        run_ = free[0]
        occurrence = runs.index(run_) + 1
    want = sorted(bundle["preload_manifest"])
    seen = sorted(run_["skills"])
    rec = {"schema": "cf-host-evidence-1", "task_id": bundle["task_id"], "role": role, "attempt": attempt, "agent": agent,
           "dispatches_seen": len(runs), "occurrence": occurrence, "log_line": run_["line"],
           "expected_preload": want, "preloaded_by_host": seen, "missing": sorted(set(want) - set(seen)),
           "unexpected": sorted(set(seen) - set(want)), "effective_model": run_["model"], "agent_id": run_["agent_id"],
           "source": "claude --debug-file: '[Agent: ...] Preloaded skill' and 'dispatching to ... model='"}
    rec["preload_ok"] = not rec["missing"] and not rec["unexpected"]
    for c in bundle["capabilities"]:
        if c.get("kind") == "skill" and c.get("preload_name"):
            c["evidence"]["loaded"] = "observed_in_host_debug_log" if c["preload_name"] in seen else "not_observed"
    _write_json(bundle_file, bundle)
    _write_json(d / f"host-evidence-{role}-a{attempt}.json", rec)
    if role != "planner" and run_["model"]:
        record_model(d, role, attempt, run_["model"], f"host debug log line {run_['line']}", _load(_paths(d, attempt)["packet"]),
                     source_kind="host_debug_log", extra={"agent_id": run_["agent_id"]})
    return rec


def _stage3_files(n: int) -> list[str]:
    """The capability evidence files of attempt n that must exist, unchanged, before its Verifier is dispatched."""
    return ["classification.json", "adhd.json", "adhd-result.json", "preflight.json", "planner-gate.json",
            "bundle-planner.json", f"bundle-worker-a{n}.json", f"bundle-verifier-a{n}.json", f"model-worker-a{n}.json"]


def _late_evidence(d: Path, n: int) -> list[str]:
    """Capability evidence created or changed after attempt n's Verifier dispatch (records from before 2.4: none)."""
    seen = _load_or_empty(_paths(d, n)["dispatch"]).get("stage3_sha256")
    if not isinstance(seen, dict):
        return []
    out = []
    for f, old in seen.items():
        now = file_sha(d / f) if (d / f).is_file() else None
        if now != old:
            out.append(f"{f} was created after the Verifier was dispatched" if old is None else
                       f"{f} was deleted after the Verifier was dispatched" if now is None else
                       f"{f} changed after the Verifier was dispatched")
    return [f"{x}: capability evidence must exist before the Verifier is dispatched, so this attempt cannot be "
            "verified with it" for x in out]


def _category_growth(d: Path, n: int) -> list[str]:
    """The categories of the files the Worker reported (attempts 1..n) must already be in classification.json: the
    bundles and the Verifier were chosen from it, so a frontend change under a backend classification is refused."""
    try:
        cls, base = load_classification(d), load_baseline(d)
    except (OSError, ValueError):
        return []  # a missing or invalid classification is reported on its own
    files = _reported_files(d, n)
    new = cfcaps.classify(base["criteria"], sorted(set(cls.get("files", [])) | set(files)), cls.get("declared", []))
    if set(cfcaps.expand(new["categories"])) | set(new["categories"]) <= set(cfcaps.expand(cls["categories"])) | set(cls["categories"]):
        return []
    unseen = [f for f in files if f not in cls.get("files", [])]
    return [f"the Worker's report lists files the classification never saw ({', '.join(unseen[:10])}): with them the "
            f"task is {'+'.join(new['categories'])}, not {'+'.join(cls['categories'])}; classify with these files, then "
            f"`cf.py retry {_paths(d, n)['packet']} {_paths(d, n)['report']}` so a Worker of that category does the work "
            "as a new attempt"]


def _worker_changed(d: Path, n: int, bundle_too: bool = True) -> list[str]:
    """Attempt n's Worker was chosen from the classification and bundle recorded at its `cf.py dispatch --role worker`.
    A classification that grew, or a Worker bundle re-resolved, after that dispatch does not describe the Worker that
    ran, so the attempt cannot be verified: the way on is a new attempt (`cf.py retry` from the report)."""
    log = Path(d).parent / "runs.jsonl"
    if not log.is_file():
        return []
    evs = [e for e in _events(log) if e.get("task_id") == Path(d).name and e.get("source") == "cf"
           and e.get("event") == "dispatch" and e.get("role") == "worker" and e.get("attempt") == n]
    if not evs or not evs[-1].get("categories"):
        return []  # no dispatch (reported elsewhere), none recorded before this rule, or no classification at the time
    ev, out = evs[-1], []
    cls = _try(d / "classification.json") or {}
    was, now = set(ev["categories"]), set(cls.get("categories") or [])
    if not now <= was | set(cfcaps.expand(sorted(was))) and not set(cfcaps.expand(sorted(now))) <= set(cfcaps.expand(sorted(was))):
        out.append(f"the classification grew after the Worker of attempt {n} was dispatched "
                   f"({'+'.join(sorted(was)) or 'none'} -> {'+'.join(sorted(now))})")
    bundle = d / f"bundle-worker-a{n}.json"
    if bundle_too and ev.get("bundle_sha256") and (file_sha(bundle) if bundle.is_file() else None) != ev["bundle_sha256"]:
        out.append(f"{bundle.name} changed after the Worker of attempt {n} was dispatched")
    return [f"{x}: the Worker that ran was not chosen for it, so attempt {n} cannot be verified; "
            f"`cf.py retry {_paths(d, n)['packet']} {_paths(d, n)['report']}` starts a new attempt with a Worker of the "
            "right category" for x in out]


def _worker_dispatches(d: Path, n: int, first: int = 1) -> list[str]:
    """Attempts first..n (completion checks the verified attempt; an earlier one without a Worker counts as blocked and
    was retried) each need a Worker dispatch that cf.py recorded (`cf.py dispatch --role worker`), in runs started by
    a cf.py that writes its own start event; older runs are not held to it."""
    log = Path(d).parent / "runs.jsonl"
    if not log.is_file():
        return []
    evs = [e for e in _events(log) if e.get("task_id") == Path(d).name and e.get("source") == "cf"]
    if not any(e.get("event") == "start" for e in evs):
        return []
    have = {e.get("attempt") for e in evs if e.get("event") == "dispatch" and e.get("role") == "worker"}
    return [f"no Worker dispatch recorded for attempt {k} (`cf.py dispatch --role worker` before the Worker runs): "
            "a report without a dispatched Worker cannot complete a task" for k in range(first, n + 1) if k not in have]


def stage3_errors(d: Path, n: int, packet: dict, verdict: dict, registry=None) -> list[str]:
    """Completion requires the capability evidence too, as it stood at the Verifier dispatch, a cf-recorded Worker
    dispatch for every attempt and a classification that covers the reported files. Planner skipping removes the
    Planner bundle, nothing else."""
    errors = _late_evidence(d, n) + _worker_dispatches(d, n, first=n) + _category_growth(d, n) + _worker_changed(d, n)
    try:
        reg = _registry(registry)
        cls = load_classification(d)
    except (OSError, ValueError) as exc:
        return [f"capability evidence: {exc}"]
    try:
        pf = _load(d / "preflight.json")
        if not pf.get("ok") or pf.get("registry_sha256") != reg["_sha256"] or pf.get("categories") != cls["categories"]:
            errors.append("preflight.json is missing a pass, or was made for another registry or classification")
    except (OSError, ValueError):
        errors.append("no preflight.json")
    try:
        gate = _load(d / "planner-gate.json")
        if gate.get("skipped"):
            first = _load(_paths(d, 1)["packet"])
            if not (all_commands(first) and len(first.get("files", [])) <= 3):
                errors.append("the Planner was skipped but the size gate (every criterion has a command, at most 3 files) does not hold")
        else:
            pb = _load(d / "bundle-planner.json")
            if pb.get("blocked") or pb.get("registry_sha256") != reg["_sha256"]:
                errors.append("the Planner ran without a passing, current bundle-planner.json")
    except (OSError, ValueError) as exc:
        errors.append(f"planner gate evidence: {exc}")
    try:
        adhd_rec = _load(d / "adhd.json")
        if adhd_rec.get("trigger"):
            try:
                res = _load(d / "adhd-result.json")
            except (OSError, ValueError):
                res = {}
            if len(res.get("candidates", [])) < 2 or not str(res.get("selected", "")).strip() or not res.get("parallel_evidence"):
                errors.append("ADHD was triggered but adhd-result.json lacks 2+ candidates, a selection, or parallel-execution evidence")
    except (OSError, ValueError) as exc:
        errors.append(f"adhd evidence: {exc}")
    for role in ("worker", "verifier"):
        f = d / f"bundle-{role}-a{n}.json"
        try:
            b = _load(f)
        except (OSError, ValueError):
            errors.append(f"no {f.name}: the {role} bundle was never resolved for attempt {n}")
            continue
        base = load_baseline(d)
        want = cfcaps.agent_for(role, cls["categories"], variants=cfcaps.variants_of(
            cfcaps.required_bundle(reg, role, cls["categories"], haystack(d, base, cls))))
        if b.get("blocked") or b.get("registry_sha256") != reg["_sha256"] or b.get("categories") != cls["categories"] \
                or b.get("attempt") != n or b.get("agent") != want:
            errors.append(f"{f.name} is blocked, stale, or for another category/agent (expected agent {want})")
        if role == "verifier" and "rendered_evidence" in b.get("requirements", []) and not (verdict.get("rendered_evidence") or []):
            errors.append("the frontend Verifier bundle requires rendered_evidence in the verdict")
        m = d / f"model-{role}-a{n}.json"
        if m.is_file():
            mrec = _load(m)
            if mrec.get("status") == "mismatch":
                errors.append(f"{role} ran on a different model than intended; the dispatch is invalid")
            elif role == "verifier" and not (mrec.get("status") == "match" and mrec.get("source_kind") in HOST_SOURCES
                                             and mrec.get("intended") == VERIFIER_TIER["model"]
                                             and mrec.get("effective_effort") == VERIFIER_TIER["effort"]):
                errors.append(f"{m.name}: the Verifier needs host-observed {VERIFIER_TIER['model']}/{VERIFIER_TIER['effort']} "
                              f"evidence (got status {mrec.get('status')!r}, source {mrec.get('source_kind', 'lead_claim')!r}, "
                              f"effort {mrec.get('effective_effort', 'unknown')!r}); record it with "
                              "`cf.py model-evidence --agent-id ID` from the host transcript")
        else:
            errors.append(f"no {m.name}: record the effective model" + (" from the host transcript (`--agent-id`)"
                          if role == "verifier" else " (status may be `unverified` for the Worker, never absent)"))
    ids = [(_load(f).get("agent_id"), f.name) for f in sorted(d.glob("host-evidence-worker-a*.json"))]
    seen_ids = [i for i, _ in ids if i]
    if len(seen_ids) != len(set(seen_ids)):
        errors.append("the host log shows the same Worker agent id on two attempts; every attempt needs a fresh Worker")
    return errors


def capability_rows(reg: dict, home: Path) -> list[dict]:
    """Every registry capability's real state on this machine, as `cf.py capabilities` and `doctor` both report it."""
    rows = []
    for c in reg["capabilities"]:
        if c.get("kind") == "skill":
            r = cfcaps.check_skill(c, home)
            rows.append({"id": c["id"], "state": r["state"], "mandatory": c["mandatory"], "errors": r["errors"]})
        elif c["type"] == "infrastructure":  # only probes show a service is there (reviewer C, F10)
            rows.append({"id": c["id"], "state": "registered" if c["status"] == "resolved" else c["status"],
                         "mandatory": c["mandatory"], "kind": c.get("kind", c["type"]),
                         "note": "listed in the registry; `cf.py doctor` and `cf.py preflight` probe whether it is running"})
        else:
            rows.append({"id": c["id"], "state": c["status"], "mandatory": c["mandatory"], "kind": c.get("kind", c["type"])})
    return rows


READY = ("resolved", "registered")


def _machine_checks(add, registry=None, home=None, memory_status=None) -> None:
    """doctor's checks of this machine (task 3.4): the mandatory capabilities `cf.py capabilities` reports and the
    infrastructure probes `cf.py preflight` runs, so a machine without them is not reported healthy."""
    try:
        reg = cfcaps.load_registry(registry)
    except Exception as exc:
        add("mandatory capabilities resolve on this machine (cf.py capabilities)", False, f"{type(exc).__name__}: {exc}")
        return
    src = {c["id"]: c.get("source") for c in reg["capabilities"]}
    bad = [f"{r['id']}: {r['state']}" + (f" (source: {src[r['id']]})" if r["state"] == "missing" and src.get(r["id"]) else "")
           for r in capability_rows(reg, Path(home) if home else cfcaps.claude_home())
           if r["mandatory"] and r["state"] not in READY]
    add("mandatory capabilities resolve on this machine (cf.py capabilities)", not bad,
        "; ".join(bad) + ("; pin installed skills with `cf.py capabilities --pin`" if any("unpinned" in b for b in bad) else ""))
    ctx = {"repo_root": Path.cwd().resolve(), "memory_status": memory_status}
    for c in reg["capabilities"]:
        if c["type"] != "infrastructure" or not c["mandatory"]:
            continue
        rows, skipped = [], []
        for p in c["probes"]:
            if p.get("kind") == "index_state":
                skipped.append(f"{p.get('name')}: per-run evidence, checked by `cf.py preflight` (or pass --memory-status)")
                continue
            rows.append(cfcaps.probe(p, ctx))
        failed = [r for r in rows if r["required"] and not r["ok"]]
        add(f"preflight probe: {c['id']}", not failed,
            "; ".join([f"{r['name']}: {r['detail']}" for r in failed] + [f"not run: {x}" for x in skipped]))


def doctor(agents_dir: Path = HERE.parents[2] / "agents", config_path: Path = HERE.parent / "routes.json",
           machine: bool = True, registry=None, home=None, memory_status=None) -> list[dict]:
    """Plugin files (agents, routes, registry) and, unless `machine` is False (`doctor --static`), this machine."""
    out = []

    def add(check, ok, detail=""):
        out.append({"check": check, "ok": bool(ok), "detail": detail})
    add("python >= 3.10", sys.version_info >= (3, 10), sys.version.split()[0])
    try:
        cfg = json.loads(Path(config_path).read_text(encoding="utf-8"))
        routes = cfg.get("routes") if isinstance(cfg, dict) else None
        if not isinstance(routes, list) or not routes:
            raise ValueError("top-level `routes` must be a non-empty list")
        names = []
        for r in routes:
            if not isinstance(r, dict) or not isinstance(r.get("name"), str) or not r["name"].strip():
                raise ValueError("every route needs a non-empty string `name`")
            names.append(r["name"])
            if not _strings(r.get("tags")) or not r["tags"]:
                raise ValueError(f"route {r['name']!r}: `tags` must be a non-empty list of non-blank strings")
            meta = r.get("metadata")
            for k in ("worker_model", "worker_effort"):
                if not isinstance(meta, dict) or not isinstance(meta.get(k), str) or not meta[k].strip():
                    raise ValueError(f"route {r['name']!r}: metadata.{k} must be a non-empty string")
            if (meta["worker_model"], meta["worker_effort"]) not in WORKER_TIERS:
                raise ValueError(f"route {r['name']!r}: worker tier {meta['worker_model']}/{meta['worker_effort']} is not one of {sorted(WORKER_TIERS)}")
        if len(set(names)) != len(names):
            raise ValueError("duplicate route names")
        tags = [t for r in routes for t in r["tags"]]
        if len(set(tags)) != len(tags):
            raise ValueError("a route tag maps to two routes")
        if errs := _rule_errors(cfg.get("risk_rules", []), set(names)):
            raise ValueError("; ".join(errs))
        add("routes.json valid", True)
    except Exception as exc:  # any failure means routing is unusable
        add("routes.json valid", False, f"{type(exc).__name__}: {exc}")
    try:
        reg = cfcaps.load_registry()
        texts = cfcaps.render_all(reg)
        drift = [n for n, t in texts.items() if not (Path(agents_dir) / n).is_file() or (Path(agents_dir) / n).read_text(encoding="utf-8") != t]
        add("capability registry loads and every agent file matches it (gen-agents --check)", not drift, ", ".join(drift))
    except Exception as exc:  # a broken registry means no enforcement
        add("capability registry loads and every agent file matches it (gen-agents --check)", False, f"{type(exc).__name__}: {exc}")
    for role in ("planner", "worker", "verifier"):
        f = Path(agents_dir) / f"flow-{role}.md"
        if not f.is_file():
            add(f"flow-{role}.md present", False, str(f))
            continue
        add(f"flow-{role}.md present", True)
        m = re.search(r"^tools:[ \t]*(.*)$", f.read_text(encoding="utf-8"), re.M)
        tools = {t.strip() for t in m.group(1).split(",")} if m else None
        add(f"flow-{role} edit tools", tools is not None and (("Edit" in tools or "Write" in tools) == (role == "worker")),
            "no tools: line (inherits all tools)" if tools is None else "")
        add(f"flow-{role} has no Agent tool", tools is not None and "Agent" not in tools)
    if machine:
        _machine_checks(add, registry, home, memory_status)
    return out


def capability_report(d: Path, attempt: int | None = None) -> dict:
    """Read-only. CONFIGURED (resolved for the role), PRELOADED (in the agent's preload manifest), OBSERVED (host debug log
    bound to this attempt's dispatch; the router's packet record is only `declared`) and APPLIED (a capability_application
    entry of a verdict that passes check_independent_verdict) are recorded separately; none is inferred from another, and
    missing telemetry stays `unknown`. Writes nothing."""
    from cfgates import check_independent_verdict  # gates sit above this module
    d = Path(d)
    n = attempt if attempt is not None else (_latest(d) or 1)
    skipped = bool((_try(d / "planner-gate.json") or {}).get("skipped"))
    roles, notes = {}, []
    for role in ("planner", "worker", "verifier"):
        bname = "bundle-planner.json" if role == "planner" else f"bundle-{role}-a{n}.json"
        if role == "planner" and (skipped or not (d / bname).is_file()):
            continue
        b = _try(d / bname)
        if b is None:
            notes.append(f"{bname} is missing or unreadable")
            continue
        hf = d / f"host-evidence-{role}-a{n}.json"
        if role == "planner":
            hf = d / "host-evidence-planner-a0.json"
            hf = hf if hf.is_file() else next(iter(sorted(d.glob("host-evidence-planner-a*.json"))), hf)
        host = _try(hf)
        pname = "packet-a1.json" if role == "planner" else f"packet-a{n}.json"
        route = (_try(d / pname) or {}).get("route")
        route = route if isinstance(route, dict) else {}
        cited, why_unknown = {}, "no Verifier-cited capability_application entry for this Worker capability"
        if role == "worker":  # only Worker capabilities can be cited; the first well-formed entry per id counts
            verdict = _try(d / f"verdict-a{n}.json")
            if verdict is not None:  # held to the same check as `end verified`: nonce, dispatch binding, structure
                try:
                    verr = check_independent_verdict(d, n, _load(_paths(d, n)["packet"]), verdict)[0]
                except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
                    verr = [str(exc)]
                if verr:
                    why_unknown = f"verdict-a{n}.json is not a valid verdict for this attempt: {verr[0]}"
                    notes.append(f"{why_unknown} (it evidences no application)")
                    verdict = None
            for e in (verdict or {}).get("capability_application") or []:
                if isinstance(e, dict) and _text(e.get("id")) and _text(e.get("evidence")):
                    cited.setdefault(e["id"], e["evidence"])
        infra = b.get("infrastructure")
        if not isinstance(infra, list):
            notes.append(f"{bname}: bundle predates infrastructure rows")
            infra = []
        rows = []
        for c, in_bundle in [(c, True) for c in b.get("capabilities") or []] + [(c, False) for c in infra]:
            if not isinstance(c, dict):
                continue
            cid, kind = c.get("id"), c.get("kind")
            ev = c.get("evidence") if isinstance(c.get("evidence"), dict) else {}
            if kind == "skill" and c.get("preload_name"):
                if host is None:
                    obs = {"state": "unknown", "source": f"no {hf.name} recorded"}
                else:
                    seen = host.get("preloaded_by_host")
                    got = isinstance(seen, list) and c["preload_name"] in seen
                    obs = {"state": "observed" if got else "not_observed", "source": f"{hf.name} preloaded_by_host"}
            elif cid == "codebase-memory" and (b.get("retrieval") or {}).get("mode") == "fallback":
                obs = {"state": "fallback", "source": f"{bname} retrieval: Grep/Read fallback ({b['retrieval'].get('reason')}); "
                                                      "no graph retrieval is claimed"}
            elif cid in MCP_SERVERS:
                calls = _tool_calls(d, role, n, b)
                hits = sorted({e["tool"] for e in calls or [] if e.get("ok") is True and e["tool"].startswith("mcp__")
                               and MCP_SERVERS[cid](e["tool"].split("__")[1])})
                if hits:
                    obs = {"state": "observed", "source": "tool-log.jsonl (hook-written, editable file): " + ", ".join(hits)}
                else:
                    obs = {"state": "unknown", "source": "no tool-log.jsonl recorded (preflight probe shows availability only)"
                           if calls is None else "tool-log.jsonl has no successful call by this role in this attempt"}
            else:
                obs = {"state": "unknown", "source": "no retrieval/compression/event is recorded (preflight probe shows availability only)"
                       if not in_bundle else "not a preloadable skill; no host event"}
            if in_bundle and cid in cited:
                app = {"state": "evidenced", "source": f"verdict-a{n}.json", "evidence": cited[cid]}
            else:
                app = {"state": "unknown", "source": why_unknown if role == "worker" and in_bundle
                       else "capability_application can only cite Worker capabilities"}
            rows.append({"task_id": b.get("task_id"), "attempt": n, "role": role, "capability": cid, "kind": kind,
                         "mandatory": bool(c.get("mandatory")), "sha256": c.get("sha256"), "bundle_ts": b.get("ts"), "source_file": bname,
                         "configured": bool(ev.get("resolved") if in_bundle else c.get("resolved")),
                         "preloaded": bool(ev.get("configured")) if kind == "skill" else None, "observed": obs, "applied": app})
        roles[role] = {"agent": b.get("agent"), "bundle_file": bname, "bundle_ts": b.get("ts"),
                       "registry_sha256": b.get("registry_sha256"), "rows": rows}
    if not roles:
        raise ValueError(f"no readable capability bundle in {d}")
    return {"attempt": n, "roles": roles, "notes": notes}


def issue_dispatch(run_dir) -> tuple[dict | None, list[str]]:
    from cfgates import next_action  # gates sit above this module
    d = Path(run_dir)
    act = next_action(d)
    n = _latest(d)
    claimed = None
    if act["action"] == "fix_invalid" and n and act.get("file") == str(_paths(d, n)["verdict"]):
        # an invalid verdict is kept as evidence and re-dispatched; a valid FAIL or PASS can never be re-rolled
        claimed = _claimed(_paths(d, n)["verdict"])
        _set_aside(d, _paths(d, n)["verdict"], "verdict", n)
        act = next_action(d)
    if act["action"] != "dispatch_verifier":
        return None, [f"cannot record a Verifier dispatch now: next action is {act['action']}"] + list(act.get("errors", []))
    n = act["attempt"]
    p = _paths(d, n)
    packet = _load(p["packet"])
    grown = _category_growth(d, n) + _worker_changed(d, n)
    if (d / "classification.json").is_file() and not (d / f"model-worker-a{n}.json").is_file():
        # recorded after the Verifier it would be late evidence for good (task 2.4), so it is asked for here (reviewer C, F3)
        grown.append(f"no model-worker-a{n}.json: record the Worker's model first (`cf.py model-evidence {d} --role worker "
                     f"--attempt {n} --effective <model or unverified>`, or `cf.py host-evidence`), then dispatch")
    if grown:
        return None, grown
    root = _run_root(d)
    tree = _tree_state(root)
    ignore = list(_load_or_empty(p["check"]).get("outputs") or []) if any_command(packet) else []
    if any_command(packet) and tree is not None:
        # the check and the mutation describe the tree they ran on: the Verifier must be sent to that same tree
        stale = []
        for kind, label in (("check", "check"), ("mutation", "mutate")):
            old = _load_or_empty(p[kind]).get("tree")
            moved = _tree_diff(old, tree, ignore) if isinstance(old, dict) else []
            if moved:
                stale.append(f"the working tree changed after `cf.py {label}` ran: {', '.join(moved[:10])}; run "
                             f"`cf.py {label} {d} --again` so its evidence describes the tree the Verifier will see")
        if stale:
            return None, stale
    # a superseded record is kept under rejected/ so the number of Verifier dispatches stays visible
    old = _load_or_empty(p["dispatch"])
    if p["dispatch"].exists():
        _set_aside(d, p["dispatch"], "dispatch", n)
    rec = {"schema": "cf-dispatch-1", "task_id": packet["task_id"], "attempt": n, "role": "verifier",
           "nonce": secrets.token_hex(16), "packet_sha256": file_sha(p["packet"]), "report_sha256": file_sha(p["report"]),
           "check_sha256": file_sha(p["check"]) if any_command(packet) and p["check"].is_file() else None,
           "mutation_sha256": file_sha(p["mutation"]) if any_command(packet) and p["mutation"].is_file() else None,
           "issued_ts": round(time.time(), 3), "verdict_schema": VERDICT_SCHEMA}
    rec["root"] = root
    rec["files_sha256"] = _tree_hashes(rec["root"], _reported_files(d, n))
    rec["tree"] = tree  # the whole tree, so an unreported edit after dispatch is caught too (task 1.3)
    rec["ignore"] = ignore  # files the command criteria rewrite themselves; a Verifier that reruns them may change these
    # the capability evidence as it stood when the Verifier was sent: end verified accepts only this (plan task 2.4)
    rec["stage3_sha256"] = {f: file_sha(d / f) if (d / f).is_file() else None for f in _stage3_files(n)}
    if claimed == "FAIL" or old.get("locked_outcome") == "FAIL" or any(_claimed(f) == "FAIL" for f in _rejected(d, n, "verdict")):
        rec["locked_outcome"] = "FAIL"
    with open(p["dispatch"], "x", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(rec, indent=2) + "\n")
    _cf_event(d, {"event": "dispatch", "role": "verifier", "attempt": n, "nonce_sha256": _sha(rec["nonce"].encode()),
                  **{k: v for k, v in _tier(packet, "verifier").items() if k in ("model", "effort")}})
    return rec, []


def role_dispatch(run_dir, role: str) -> int:
    """`cf.py dispatch DIR --role planner|worker`: record in the runs log, with "source": "cf", that the Lead is about to
    dispatch that role, so the dashboard and `end` read the dispatch from cf.py and not from the Lead's own log line."""
    from cfgates import next_action  # gates sit above this module
    d = Path(run_dir)
    act = next_action(d)
    want = {"planner": "plan", "worker": "dispatch_worker"}.get(role)
    if want is None:
        return _fail(["--role must be planner, worker or verifier"])
    if act["action"] != want:
        return _fail([f"cannot record a {role} dispatch now: next action is {act['action']}"] + list(act.get("errors", [])))
    event = {"event": "dispatch", "role": role, "attempt": act.get("attempt", 0)}
    if role == "worker":
        if (d / "classification.json").is_file() and not (d / f"bundle-worker-a{act['attempt']}.json").is_file():
            return _fail([f"no bundle-worker-a{act['attempt']}.json: run `cf.py resolve {d} --role worker` first, so the "
                          "Worker is dispatched with the bundle chosen for this task"])
        event.update(_tier(_load(_paths(d, act["attempt"])["packet"]), "worker"))
        # what the Worker was chosen for: a later re-classification or re-resolve cannot rewrite it (reviewer B, F1)
        cls = _try(d / "classification.json") or {}
        bundle = d / f"bundle-worker-a{act['attempt']}.json"
        event["categories"] = sorted(cls.get("categories") or [])
        event["bundle_sha256"] = file_sha(bundle) if bundle.is_file() else None
    _cf_event(d, event)
    print(json.dumps({"recorded": event}))
    return 0
