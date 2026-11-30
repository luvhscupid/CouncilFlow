"""CouncilFlow 2.1 helper: build packets, drive the run, check handoffs, log runs. Standard library only.

  cf.py start TASK_ID --runs RUNS.jsonl              log the start, create the run dir next to RUNS.jsonl
  cf.py packet DRAFT --task-id ID --dir RUNDIR       Planner draft -> RUNDIR/packet-a1.json (+ risks.json)
  cf.py next RUNDIR [--max-attempts N]               read-only: the one next action for the Lead
  cf.py retry PACKET VERDICT_OR_REPORT [--max-attempts N] [--note TEXT]   write packet-a<N+1>.json
  cf.py check RUNDIR                                 run every criterion `command`, write verdict-a<N>.json (no model Verifier)
  cf.py end TASK_ID OUTCOME --runs RUNS.jsonl        log the end (verified|escalated|abandoned) with seconds; prints per-role cost
  cf.py doctor [--agents DIR] [--config FILE]        setup health check
  cf.py route "<planner route tags>"                 Worker floor + Verifier tier (semantic router)
  cf.py check-packet PACKET [--original FIRST]       Lead -> Worker packet; retries keep criteria identical
  cf.py check-report PACKET REPORT                   Worker -> Verifier report
  cf.py check-verdict PACKET VERDICT [--max-attempts N]   Verifier -> Lead; prints next: done|retry|escalate
  cf.py log RUNS.jsonl '<event json>'                append one run event (exact duplicates are skipped)
  cf.py metrics RUNS.jsonl                           cost/time per verified result and pass rates

Exit 0 = valid, 2 = invalid (errors on stderr as JSON). Checks are structural; they do not prove the work.
"""
from __future__ import annotations

import copy
import json
from pathlib import Path
import re
import subprocess
import sys
import time

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
# Reuse v1's semantic router (plugins/councilflow/skills/run/scripts/routing) instead of copying it.
sys.path.insert(0, str(HERE.parents[1] / "run" / "scripts"))

WORKER_TIERS = {("opus", "high"), ("opus", "medium"), ("sonnet", "high"), ("sonnet", "medium")}
TIER_RANK = {("sonnet", "medium"): 0, ("sonnet", "high"): 1, ("opus", "medium"): 2, ("opus", "high"): 3}
# Headroom leaves markers like "[N items compressed ... hash=abc]"; criteria must never be compressed.
COMPRESSED = re.compile(r"compressed[^\]\n]*hash=|hash=[0-9a-f]{8,}", re.I)
PACKET_FIELDS = ("task_id", "attempt", "objective", "context", "instructions", "files", "constraints",
                 "criteria", "expected_output", "tests", "decisions", "worker")
VERBATIM = ("objective", "instructions", "files", "constraints", "criteria", "tests")


def _load(path) -> dict:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"{path}: top level must be a JSON object")
    return data


def _strings(value) -> bool:
    return isinstance(value, list) and all(isinstance(v, str) and v.strip() for v in value)


def route(tags: str, config_path: Path = HERE.parent / "routes.json") -> dict:
    from routing.contract import validate_route_config
    from routing.core import LexicalRouter
    config = validate_route_config(json.loads(config_path.read_text(encoding="utf-8")))
    d = LexicalRouter(config).classify(tags)
    out = {"status": d.status.value, "route": d.route, "confidence": round(d.confidence, 4),
           "route_config_sha256": d.route_config_sha256, "input_sha256": d.input_sha256,
           "worker_floor": None, "verifier": None}
    if d.status.value == "MATCHED":
        meta = next(r.metadata for r in config.routes if r.name == d.route)
        out["worker_floor"] = {"model": meta["worker_model"], "effort": meta["worker_effort"]}
        out["verifier"] = {"model": meta["verifier_model"], "effort": meta["verifier_effort"]}
    return out


def check_packet(packet: dict, original: dict | None = None) -> list[str]:
    errors = [f"missing field: {f}" for f in PACKET_FIELDS if f not in packet]
    if errors:
        return errors
    if not isinstance(packet["attempt"], int) or packet["attempt"] < 1:
        errors.append("attempt must be an integer >= 1")
    for f in ("instructions", "files", "constraints", "tests", "decisions"):
        if not isinstance(packet[f], list) or (packet[f] and not _strings(packet[f])):
            errors.append(f"{f} must be a list of nonempty strings")
    crit = packet["criteria"]
    if not isinstance(crit, list) or not crit:
        errors.append("criteria must be a nonempty list")
    else:
        ids = [c.get("id") if isinstance(c, dict) else None for c in crit]
        if None in ids or len(set(ids)) != len(ids):
            errors.append("every criterion needs a unique id")
        if any(not isinstance(c, dict) or not str(c.get("text", "")).strip() for c in crit):
            errors.append("every criterion needs text")
        errors += [f"criterion {c['id']} command must be a non-empty string" for c in crit
                   if isinstance(c, dict) and "command" in c and not (isinstance(c["command"], str) and c["command"].strip())]
    for f in VERBATIM:
        if COMPRESSED.search(json.dumps(packet[f])):
            errors.append(f"{f} contains a compression marker; only 'context' may be compressed")
    w = packet["worker"]
    if not isinstance(w, dict) or (w.get("model"), w.get("effort")) not in WORKER_TIERS:
        errors.append(f"worker model/effort must be one of {sorted(WORKER_TIERS)}")
    elif not str(w.get("reason", "")).strip():
        errors.append("worker.reason is required (why this tier)")
    else:
        floor = (packet.get("route") or {}).get("worker_floor")
        below = floor and TIER_RANK[(w["model"], w["effort"])] < TIER_RANK.get((floor["model"], floor["effort"]), 0)
        if below and not str(w.get("override_reason", "")).strip():
            errors.append("worker tier is below the router floor; raise it or give worker.override_reason")
    if original is not None:
        if packet["criteria"] != original.get("criteria"):
            errors.append("retry changed the acceptance criteria; criteria are fixed for the task")
        if packet["task_id"] != original.get("task_id"):
            errors.append("retry task_id differs from the original packet")
        if packet["attempt"] <= original.get("attempt", 0):
            errors.append("retry attempt must be greater than the original attempt")
        if packet["attempt"] > 1 and not packet.get("prior_failure"):
            errors.append("retry packet must carry prior_failure (the Verifier's failure report)")
    return errors


def check_report(packet: dict, report: dict) -> list[str]:
    errors = []
    if report.get("task_id") != packet.get("task_id") or report.get("attempt") != packet.get("attempt"):
        errors.append("report task_id/attempt must match the packet")
    status = report.get("status")
    if status not in ("done", "blocked"):
        errors.append("status must be done or blocked")
    if status == "blocked" and not str(report.get("blocker", "")).strip():
        errors.append("blocked report must state the blocker")
    if not isinstance(report.get("changed_files"), list):
        errors.append("changed_files must be a list")
    cmds = report.get("commands")
    if not isinstance(cmds, list) or any(not isinstance(c, dict) or "cmd" not in c or not isinstance(c.get("exit"), int) for c in cmds):
        errors.append("commands must be a list of {cmd, exit:int}")
    for banned in ("verdict", "approved", "self_review"):
        if banned in report:
            errors.append(f"Worker may not self-evaluate ({banned})")
    return errors


def check_verdict(packet: dict, verdict: dict, max_attempts: int = 3) -> tuple[list[str], str]:
    errors = []
    if verdict.get("task_id") != packet.get("task_id") or verdict.get("attempt") != packet.get("attempt"):
        errors.append("verdict task_id/attempt must match the packet")
    v = verdict.get("verdict")
    if v not in ("PASS", "FAIL"):
        errors.append("verdict must be PASS or FAIL")
    results = {r.get("id"): r for r in verdict.get("criteria", []) if isinstance(r, dict)}
    for c in packet.get("criteria", []):
        r = results.get(c["id"])
        if r is None:
            errors.append(f"criterion {c['id']} has no result")
        elif r.get("result") not in ("pass", "fail", "unverified"):
            errors.append(f"criterion {c['id']} result must be pass|fail|unverified")
        elif not str(r.get("evidence", "")).strip():
            errors.append(f"criterion {c['id']} has no evidence")
    all_pass = bool(results) and all(r.get("result") == "pass" for r in results.values())
    regressions = verdict.get("regressions") or []
    if v == "PASS" and (not all_pass or regressions):
        errors.append("PASS requires every criterion pass with evidence and no regressions")
    if v == "FAIL" and not verdict.get("corrections"):
        errors.append("FAIL requires corrections (what to fix, where)")
    if errors:
        return errors, "invalid"
    if v == "PASS":
        return [], "done"
    return [], "retry" if packet.get("attempt", 1) < max_attempts else "escalate"


def _opt(rest, name, *default):
    if name in rest:
        return rest[rest.index(name) + 1]
    if default:
        return default[0]
    raise ValueError(f"missing required option {name}")


def _key(e: dict) -> str:
    return json.dumps({k: v for k, v in e.items() if k != "ts"}, sort_keys=True)


def _events(path) -> list[dict]:
    return [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines() if line.strip()]


def _append_event(path, event: dict) -> bool:
    """Append unless an identical event (ignoring ts) is already there; False means skipped."""
    path = Path(path)
    if path.exists() and _key(event) in {_key(e) for e in _events(path)}:
        return False
    event.setdefault("ts", round(time.time(), 3))
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(event, sort_keys=True) + "\n")
    return True


def _norm(p) -> str:
    p = str(p).replace("\\", "/")
    while p.startswith("./"):
        p = p[2:]
    return p


def report_warnings(packet: dict, report: dict) -> list[str]:
    listed = [_norm(f).rstrip("/") for f in packet.get("files", [])]
    return [f"changed file not listed in packet files: {f}" for f in map(_norm, report.get("changed_files", []))
            if not any(f == p or f.startswith(p + "/") for p in listed)]


def packet_warnings(packet: dict, chars: int) -> list[str]:
    if chars <= 12000:
        return []
    size = {k: len(json.dumps(v)) for k, v in packet.items()}
    top = sorted(size, key=size.get, reverse=True)[:3]
    return [f"packet is {chars} chars (>12000); largest fields: " + ", ".join(f"{k} ({size[k]})" for k in top)]


def _tier(packet: dict, role: str) -> dict:
    t = ((packet.get("route") or {}).get("verifier") if role == "verifier" else None) or packet["worker"]
    return {"model": t["model"], "effort": t["effort"]}


def build_packet(draft: dict, task_id: str) -> tuple[dict, bool]:
    """Draft -> Worker packet; a below-floor worker tier is raised to the router floor. Returns (packet, raised)."""
    packet = {f: draft[f] for f in PACKET_FIELDS if f in draft}
    packet.update(task_id=task_id, attempt=1, route=route(str(draft.get("route_tags", ""))))
    w, floor, raised = packet.get("worker"), packet["route"]["worker_floor"], False
    if isinstance(w, dict) and floor and (w.get("model"), w.get("effort")) in TIER_RANK and not str(w.get("override_reason", "")).strip():
        if TIER_RANK[(w["model"], w["effort"])] < TIER_RANK.get((floor["model"], floor["effort"]), 0):
            packet["worker"] = dict(w, model=floor["model"], effort=floor["effort"])
            raised = True
    return packet, raised


def all_commands(packet: dict) -> bool:
    return all(isinstance(c.get("command"), str) and c["command"].strip() for c in packet["criteria"])


def _latest(d: Path) -> int | None:
    nums = [int(m.group(1)) for p in d.glob("packet-a*.json") if (m := re.fullmatch(r"packet-a(\d+)\.json", p.name))]
    return max(nums) if nums else None


def next_action(run_dir, max_attempts: int = 3) -> dict:
    """Read-only: derive the Lead's single next action from the files in run_dir."""
    d = Path(run_dir)
    n = _latest(d)
    if n is None:
        return {"action": "plan"}
    pf, rf, vf = (d / f"{k}-a{n}.json" for k in ("packet", "report", "verdict"))

    def bad(f, errors):
        return {"action": "fix_invalid", "file": str(f), "errors": errors}
    cur = pf
    try:
        packet = _load(pf)
        errors = check_packet(packet)
        if errors:
            return bad(pf, errors)
        if not rf.exists():
            return {"action": "dispatch_worker", "attempt": n, "packet": str(pf), **_tier(packet, "worker")}
        cur = rf
        report = _load(rf)
        errors = check_report(packet, report)
        if errors:
            return bad(rf, errors)
        if report["status"] == "blocked":
            return {"action": "blocked", "blocker": report["blocker"], "command": f"cf.py retry {pf} {rf}"}
        if not vf.exists():
            if all_commands(packet):
                return {"action": "run_check", "attempt": n, "command": f"cf.py check {d}"}
            risks = d / "risks.json"
            return {"action": "dispatch_verifier", "attempt": n, "packet": str(pf), "report": str(rf),
                    "risks": str(risks) if risks.exists() else None, **_tier(packet, "verifier")}
        cur = vf
        errors, nxt = check_verdict(packet, _load(vf), max_attempts)
    except (OSError, ValueError) as exc:
        return bad(cur, [str(exc)])
    if errors:
        return bad(vf, errors)
    if nxt == "retry":
        return {"action": "retry", "packet": str(pf), "verdict": str(vf), "command": f"cf.py retry {pf} {vf}"}
    return {"action": nxt, "attempt": n}


def run_check(run_dir) -> int:
    d = Path(run_dir)
    n = _latest(d)
    if n is None:
        return _fail([f"no packet in {d}"])
    pf, rf, vf = (d / f"{k}-a{n}.json" for k in ("packet", "report", "verdict"))
    packet, rep = _load(pf), _load(rf)
    errors = check_packet(packet) or check_report(packet, rep)
    if not errors and rep["status"] == "blocked":
        errors = [f"report is blocked: {rep['blocker']}"]
    if errors:
        return _fail(errors)
    # shortcut: a mixed packet (some criteria lack a command) goes entirely to the Verifier, not partially; upgrade to partial verification only if mixed packets are common and Verifier cost still dominates
    if not all_commands(packet):
        print(json.dumps({"needs_verifier": True, "criteria": [c["id"] for c in packet["criteria"] if not str(c.get("command", "")).strip()]}))
        return 0
    results, corrections = [], []
    for c in packet["criteria"]:
        try:
            p = subprocess.run(c["command"], shell=True, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
            tail = ((p.stdout or "") + (p.stderr or "")).strip()[-300:]
            ok, evidence = p.returncode == 0, f"exit {p.returncode}: {tail}"
        except subprocess.TimeoutExpired:
            ok, tail, evidence = False, "timeout after 120s", "timeout after 120s"
        results.append({"id": c["id"], "result": "pass" if ok else "fail", "evidence": evidence})
        if not ok:
            corrections.append({"criterion": c["id"], "command": c["command"], "output": tail})
    v = {"task_id": packet["task_id"], "attempt": n, "verdict": "FAIL" if corrections else "PASS",
         "criteria": results, "corrections": corrections, "verified_by": "cf.py check"}
    errors, _ = check_verdict(packet, v)
    if errors:
        return _fail(errors)
    vf.write_text(json.dumps(v, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({"verdict": v["verdict"], "verdict_file": str(vf), "criteria": [{"id": r["id"], "result": r["result"]} for r in results]}))
    return 0


def cost(runs, task_id) -> dict:
    seen: set = set()
    by_role = {r: {"tokens": 0, "seconds": 0} for r in ("planner", "worker", "verifier")}
    warnings = []
    for e in _events(runs):
        if e.get("task_id") != task_id or e.get("event") != "dispatch" or _key(e) in seen:
            continue
        seen.add(_key(e))
        r = by_role.setdefault(e.get("role"), {"tokens": 0, "seconds": 0})
        t, s = e.get("tokens"), e.get("seconds")
        if isinstance(t, (int, float)) and not isinstance(t, bool) and t > 0:
            r["tokens"] += t
        else:
            warnings.append(f"dispatch role={e.get('role')} attempt={e.get('attempt')} has missing or 0 tokens; excluded from totals")
        if isinstance(s, (int, float)) and not isinstance(s, bool):
            r["seconds"] += s
    return {"by_role": by_role, "total_tokens": sum(r["tokens"] for r in by_role.values()), "warnings": warnings}


def doctor(agents_dir: Path = HERE.parents[2] / "agents", config_path: Path = HERE.parent / "routes.json") -> list[dict]:
    out = []

    def add(check, ok, detail=""):
        out.append({"check": check, "ok": bool(ok), "detail": detail})
    add("python >= 3.10", sys.version_info >= (3, 10), sys.version.split()[0])
    try:
        from routing.contract import validate_route_config
        from routing.core import LexicalRouter  # noqa: F401
        validate_route_config(json.loads(Path(config_path).read_text(encoding="utf-8")))
        add("routes.json valid and v1 router importable", True)
    except Exception as exc:  # any failure means the router is unusable
        add("routes.json valid and v1 router importable", False, f"{type(exc).__name__}: {exc}")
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
    return out


def metrics(path) -> dict:
    seen: set = set()
    tasks: dict = {}
    for e in _events(path):
        t = tasks.setdefault(e["task_id"], {"verdicts": [], "dispatches": [], "end": None})
        kind = e.get("event")
        if kind == "verdict":
            t["verdicts"].append(e["verdict"])
        elif kind == "dispatch" and _key(e) not in seen:  # a re-logged dispatch is not a second one
            seen.add(_key(e))
            t["dispatches"].append(e)
        elif kind == "end":
            t["end"] = e
    n = len(tasks)
    done = [t for t in tasks.values() if t["end"] and t["end"].get("outcome") == "verified"]
    first = [t for t in tasks.values() if t["verdicts"][:1] == ["PASS"]]
    verdicts = [v for t in tasks.values() for v in t["verdicts"]]
    roles: dict = {}
    for t in tasks.values():
        for d in t["dispatches"]:
            if "packet_chars" in d:
                roles.setdefault(d["role"], []).append(d["packet_chars"])

    def per_success(key):
        if not done or not any(key in d for t in tasks.values() for d in t["dispatches"]):
            return None  # not recorded is not zero
        return round(sum(d.get(key, 0) for t in tasks.values() for d in t["dispatches"]) / len(done), 1)
    return {
        "tasks": n,
        "completion_rate": round(len(done) / n, 3) if n else None,
        "first_pass_rate": round(len(first) / n, 3) if n else None,
        "verification_pass_rate": round(verdicts.count("PASS") / len(verdicts), 3) if verdicts else None,
        "retries_per_task": round((len(verdicts) - n) / n, 3) if n else None,
        "regression_tasks": sum(1 for t in tasks.values() if t["end"] and t["end"].get("regressions")),
        "seconds_per_verified_result": round(sum(t["end"].get("seconds", 0) for t in tasks.values() if t["end"]) / len(done), 1) if done else None,
        "tokens_per_verified_result": per_success("tokens"),
        "usd_per_verified_result": per_success("usd"),
        "avg_packet_chars_by_role": {r: round(sum(v) / len(v)) for r, v in roles.items()},
        "rediscovery_reads_per_task": round(sum(d.get("repo_scans", 0) for t in tasks.values() for d in t["dispatches"]) / n, 2) if n else None,
    }


def _fail(errors) -> int:
    print(json.dumps({"valid": False, "errors": errors}, indent=2), file=sys.stderr)
    return 2


def main(argv=None) -> int:
    a = list(sys.argv[1:] if argv is None else argv)
    if not a or a[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    cmd, rest = a[0], a[1:]
    try:
        if cmd == "route":
            print(json.dumps(route(" ".join(rest))))
            return 0
        if cmd == "check-packet":
            orig = _load(_opt(rest, "--original")) if "--original" in rest else None
            packet = _load(rest[0])
            errors = check_packet(packet, orig)
            if errors:
                return _fail(errors)
            chars = len(Path(rest[0]).read_text(encoding="utf-8"))
            print(json.dumps({"valid": True, "packet_chars": chars, "warnings": packet_warnings(packet, chars)}))
            return 0
        if cmd == "check-report":
            packet, report = _load(rest[0]), _load(rest[1])
            errors = check_report(packet, report)
            if errors:
                return _fail(errors)
            print(json.dumps({"valid": True, "warnings": report_warnings(packet, report)}))
            return 0
        if cmd == "check-verdict":
            n = int(_opt(rest, "--max-attempts", 3))
            errors, nxt = check_verdict(_load(rest[0]), _load(rest[1]), n)
            if errors:
                return _fail(errors)
            print(json.dumps({"valid": True, "next": nxt}))
            return 0
        if cmd == "log":
            event = json.loads(rest[1])
            if not isinstance(event, dict) or "task_id" not in event or "event" not in event:
                return _fail(["event needs task_id and event"])
            if not _append_event(rest[0], event):
                print(json.dumps({"skipped": "duplicate event"}))
            return 0
        if cmd == "start":
            runs = Path(_opt(rest, "--runs"))
            added = _append_event(runs, {"task_id": rest[0], "event": "start"})
            (runs.parent / rest[0]).mkdir(parents=True, exist_ok=True)
            print(json.dumps({"task_id": rest[0], "dir": str(runs.parent / rest[0]), "runs": str(runs),
                              **({} if added else {"skipped": "start already logged"})}))
            return 0
        if cmd == "end":
            runs, outcome = Path(_opt(rest, "--runs")), rest[1]
            if outcome not in ("verified", "escalated", "abandoned"):
                return _fail(["outcome must be verified|escalated|abandoned"])
            starts = [e["ts"] for e in _events(runs) if e.get("task_id") == rest[0] and e.get("event") == "start"] if runs.exists() else []
            event = {"task_id": rest[0], "event": "end", "outcome": outcome, "regressions": []}
            out = {"task_id": rest[0], "outcome": outcome, "warnings": []}
            if starts:
                event["seconds"] = out["seconds"] = round(time.time() - min(starts), 1)
            else:
                out["warnings"].append("no start event for this task; seconds omitted")
            if not _append_event(runs, event):
                out["skipped"] = "duplicate event"
            if runs.exists():
                out["cost"] = cost(runs, rest[0])
                out["warnings"] += out["cost"]["warnings"]
            print(json.dumps(out))
            return 0
        if cmd == "packet":
            draft, run_dir = _load(rest[0]), Path(_opt(rest, "--dir"))
            packet, raised = build_packet(draft, _opt(rest, "--task-id"))
            errors = check_packet(packet)
            if errors:
                return _fail(errors)
            text = json.dumps(packet, indent=2, ensure_ascii=False) + "\n"
            run_dir.mkdir(parents=True, exist_ok=True)
            (run_dir / "packet-a1.json").write_text(text, encoding="utf-8", newline="\n")
            (run_dir / "risks.json").write_text(json.dumps(draft.get("risks", []), indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
            print(json.dumps({"packet": str(run_dir / "packet-a1.json"), "risks": str(run_dir / "risks.json"),
                              "worker": _tier(packet, "worker"), "verifier": _tier(packet, "verifier"), "packet_chars": len(text),
                              "warnings": packet_warnings(packet, len(text)), "questions": draft.get("questions", []),
                              "criteria_ids": [c["id"] for c in packet["criteria"]], "raised_to_floor": raised}))
            return 0
        if cmd == "retry":
            pf, packet, second = Path(rest[0]), _load(rest[0]), _load(rest[1])
            limit = int(_opt(rest, "--max-attempts", 3))
            if "status" in second:  # a Worker report, not a verdict
                errors = check_report(packet, second)
                if not errors and second["status"] != "blocked":
                    errors = ["report is not blocked; retry needs a FAIL verdict or a blocked report"]
                failure, nxt = [{"blocker": second.get("blocker")}], "retry" if packet["attempt"] < limit else "escalate"
            else:
                errors, nxt = check_verdict(packet, second, limit)
                failure = second.get("corrections")
                if nxt == "done":
                    errors = ["verdict is PASS; nothing to retry"]
            if errors:
                return _fail(errors)
            if nxt == "escalate":
                print(json.dumps({"next": "escalate"}))
                return 2
            new = copy.deepcopy(packet)
            new.update(attempt=packet["attempt"] + 1, prior_failure=failure)
            if _opt(rest, "--note", ""):
                new["decisions"] = list(new["decisions"]) + [_opt(rest, "--note", "")]
            errors = check_packet(new, original=packet)
            if errors:
                return _fail(errors)
            out = pf.with_name(f"packet-a{new['attempt']}.json")
            out.write_text(json.dumps(new, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
            print(json.dumps({"packet": str(out), "attempt": new["attempt"], "worker": _tier(new, "worker"), "verifier": _tier(new, "verifier")}))
            return 0
        if cmd == "check":
            if not Path(rest[0]).is_dir():
                return _fail([f"{rest[0]} is not a directory"])
            return run_check(rest[0])
        if cmd == "next":
            if not Path(rest[0]).is_dir():
                return _fail([f"{rest[0]} is not a directory"])
            print(json.dumps(next_action(rest[0], int(_opt(rest, "--max-attempts", 3)))))
            return 0
        if cmd == "doctor":
            kw = {k: Path(v) for k, v in (("agents_dir", _opt(rest, "--agents", "")), ("config_path", _opt(rest, "--config", ""))) if v}
            results = doctor(**kw)
            print(json.dumps(results, indent=2))
            return 0 if all(r["ok"] for r in results) else 2
        if cmd == "metrics":
            print(json.dumps(metrics(rest[0]), indent=2))
            return 0
    except (OSError, ValueError, KeyError, IndexError, json.JSONDecodeError) as exc:
        return _fail([str(exc)])
    return _fail([f"unknown command {cmd}"])


if __name__ == "__main__":
    raise SystemExit(main())
