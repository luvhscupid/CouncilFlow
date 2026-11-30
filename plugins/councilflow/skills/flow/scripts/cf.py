"""CouncilFlow 2.0 helper: route, check handoffs, log runs, compute metrics. Standard library only.

  cf.py route "<planner route tags>"                 Worker floor + Verifier tier (semantic router)
  cf.py check-packet PACKET [--original FIRST]       Lead -> Worker packet; retries keep criteria identical
  cf.py check-report PACKET REPORT                   Worker -> Verifier report
  cf.py check-verdict PACKET VERDICT [--max-attempts N]   Verifier -> Lead; prints next: done|retry|escalate
  cf.py log RUNS.jsonl '<event json>'                append one run event
  cf.py metrics RUNS.jsonl                           cost/time per verified result and pass rates

Exit 0 = valid, 2 = invalid (errors on stderr as JSON). Checks are structural; they do not prove the work.
"""
from __future__ import annotations

import json
from pathlib import Path
import re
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


def metrics(path) -> dict:
    events = [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines() if line.strip()]
    tasks: dict = {}
    for e in events:
        t = tasks.setdefault(e["task_id"], {"verdicts": [], "dispatches": [], "end": None})
        kind = e.get("event")
        if kind == "verdict":
            t["verdicts"].append(e["verdict"])
        elif kind == "dispatch":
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
            roles.setdefault(d["role"], []).append(d.get("packet_chars", 0))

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
            orig = _load(rest[rest.index("--original") + 1]) if "--original" in rest else None
            errors = check_packet(_load(rest[0]), orig)
            if errors:
                return _fail(errors)
            print(json.dumps({"valid": True, "packet_chars": len(Path(rest[0]).read_text(encoding="utf-8"))}))
            return 0
        if cmd == "check-report":
            errors = check_report(_load(rest[0]), _load(rest[1]))
            return _fail(errors) if errors else (print('{"valid": true}') or 0)
        if cmd == "check-verdict":
            n = int(rest[rest.index("--max-attempts") + 1]) if "--max-attempts" in rest else 3
            errors, nxt = check_verdict(_load(rest[0]), _load(rest[1]), n)
            if errors:
                return _fail(errors)
            print(json.dumps({"valid": True, "next": nxt}))
            return 0
        if cmd == "log":
            event = json.loads(rest[1])
            if not isinstance(event, dict) or "task_id" not in event or "event" not in event:
                return _fail(["event needs task_id and event"])
            event.setdefault("ts", round(time.time(), 3))
            Path(rest[0]).parent.mkdir(parents=True, exist_ok=True)
            with open(rest[0], "a", encoding="utf-8", newline="\n") as f:
                f.write(json.dumps(event, sort_keys=True) + "\n")
            return 0
        if cmd == "metrics":
            print(json.dumps(metrics(rest[0]), indent=2))
            return 0
    except (OSError, ValueError, KeyError, IndexError, json.JSONDecodeError) as exc:
        return _fail([str(exc)])
    return _fail([f"unknown command {cmd}"])


if __name__ == "__main__":
    raise SystemExit(main())
