"""CouncilFlow lessons: what finished runs cost and what they teach.

Token cost per run, metrics across the decision log, and lessons drawn from repeated failures. Reads finished runs
only; imports cfcore and cfgates (to replay each recorded packet and verdict)."""
from __future__ import annotations

import json
from pathlib import Path, PureWindowsPath
import re

import cfmutation  # noqa: E402
from cfcore import (  # noqa: E402
    PACKET_FIELDS, VERIFIER_TIER, _events, _key, _latest, _load, _paths, _tier, _try, all_commands,
)
from cfgates import (  # noqa: E402
    check_packet, check_verdict, next_action,
)


def _usage(e: dict) -> bool:
    """An event that carries the Lead's own figures: a `usage` event, or a dispatch logged by the Lead before cf.py
    wrote dispatch events (no "source")."""
    return e.get("event") == "usage" or (e.get("event") == "dispatch" and e.get("source") != "cf")


def telemetry(d: Path, runs: Path | None = None) -> dict:
    """Read-only: one row per attempt from the run files. A value nobody recorded is "unknown", never 0."""
    d = Path(d)
    U = "unknown"

    def model_row(role, k):
        m = _try(d / f"model-{role}-a{k}.json")
        if m is None:
            return {"model": U, "effort": U, "status": U, "source": U, "tokens": U, "seconds": U}
        return {"model": m.get("effective", U), "effort": m.get("effective_effort", U), "status": m.get("status", U),
                "source": m.get("source_kind", "lead_claim"), "tokens": m.get("tokens") or U,
                "seconds": U if m.get("seconds") is None else m["seconds"]}
    rows = []
    for k in range(1, (_latest(d) or 0) + 1):
        p = _paths(d, k)
        packet = _try(p["packet"]) or {}
        retry = packet.get("retry") if isinstance(packet.get("retry"), dict) else {}
        try:
            wt = _tier(packet, "worker")
        except (KeyError, TypeError):
            wt = U
        rows.append({"attempt": k, "worker_tier": wt, "verifier_tier": dict(VERIFIER_TIER),
                     "retry_cause": retry.get("cause", U if k > 1 else None), "retry_cause_source": retry.get("source", U if k > 1 else None),
                     "worker": model_row("worker", k), "verifier": model_row("verifier", k),
                     "worker_outcome": (_try(p["report"]) or {}).get("status", U),
                     "check": (_try(p["check"]) or {}).get("result", U if all_commands(packet) else "not_applicable") if packet.get("criteria") else U,
                     "verdict": (_try(p["verdict"]) or {}).get("verdict", U),
                     "retrieval": ((_try(d / f"bundle-worker-a{k}.json") or {}).get("retrieval") or {}).get("mode", U)})
    final = U
    runs = Path(runs) if runs else d.parent / "runs.jsonl"
    if runs.is_file():
        ends = [e for e in _events(runs) if e.get("task_id") == d.name and e.get("event") == "end"]
        final = ends[-1].get("outcome", U) if ends else "open"
    return {"task_id": d.name, "final_outcome": final, "attempts": rows}


def cost(runs, task_id) -> dict:
    """Token and time figures per role. They are the Lead's own claims (`usage` events), never measured by cf.py."""
    seen: set = set()
    by_role = {r: {"tokens": 0, "seconds": 0} for r in ("planner", "worker", "verifier")}
    warnings = []
    events = [e for e in _events(runs) if e.get("task_id") == task_id]
    claimed = {(e.get("role"), e.get("attempt")) for e in events if _usage(e)}
    for e in events:
        if e.get("event") == "dispatch" and e.get("source") == "cf" and (e.get("role"), e.get("attempt")) not in claimed:
            warnings.append(f"dispatch role={e.get('role')} attempt={e.get('attempt')} has no usage event; excluded from totals")
    for e in events:
        if not _usage(e) or _key(e) in seen:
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


def metrics(path) -> dict:
    seen: set = set()
    tasks: dict = {}
    for e in _events(path):
        t = tasks.setdefault(e["task_id"], {"verdicts": [], "dispatches": [], "end": None})
        kind = e.get("event")
        if kind == "verdict":
            t["verdicts"].append(e["verdict"])
        elif _usage(e) and _key(e) not in seen:  # a re-logged dispatch is not a second one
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
        "retries_per_task": round(sum(max(len(t["verdicts"]) - 1, 0) for t in tasks.values()) / n, 3) if n else None,
        "regression_tasks": sum(1 for t in tasks.values() if t["end"] and t["end"].get("regressions")),
        "seconds_per_verified_result": round(sum(t["end"].get("seconds", 0) for t in tasks.values() if t["end"]) / len(done), 1) if done else None,
        "tokens_per_verified_result": per_success("tokens"),
        "usd_per_verified_result": per_success("usd"),
        "avg_packet_chars_by_role": {r: round(sum(v) / len(v)) for r, v in roles.items()},
        "rediscovery_reads_per_task": round(sum(d.get("repo_scans", 0) for t in tasks.values() for d in t["dispatches"]) / n, 2) if n else None,
    }


# ---- lessons: a read-only look back over finished runs. It reports; it never edits code, templates, the registry or
# the gates (a role must not rewrite the gates that check it). Turning a lesson into a change is a reviewed human PR.
LESSON_HINTS = {
    "run_escalated": "read each escalated task's last verdict, check and `state_at_end`; a cause shared by several runs may point at "
                     "the criteria guidance (SKILL.md section 1) or the Loop (section 3)",
    "verdict_fail_criterion": "the same criterion keeps failing; check whether the Planner/Worker templates (templates/) or the "
                              "packet instructions explain how to meet it",
    "verdict_fail_correction": "the Verifier keeps asking for the same correction; the Worker template (templates/) may be missing "
                               "that instruction",
    "rejected_verdict": "Verifiers keep returning verdicts that fail this check; the Verifier template or the verdict shape in "
                        "SKILL.md (dispatch_verifier) may be unclear",
    "rejected_draft": "Planner drafts keep failing this packet check; the Planner template or SKILL.md section 2 may be unclear",
    "command_not_meaningful": "criterion commands like this are judged unable to test their criterion; the criteria guidance in "
                              "SKILL.md section 1 may need an example of a command that fails when the criterion is unmet",
    "mutation_not_discriminating": "this command also passes with the change reverted; the criteria guidance (SKILL.md section 1) "
                                   "may need to steer away from it, or it is an honest regression guard",
    "mutation_unavailable": "the mutation check keeps being unavailable for this reason; see SKILL.md run_mutation (--base) or "
                            "mutation_probe's preconditions in cf.py",
    "bundle_blocked": "a mandatory capability keeps blocking this role; check its capabilities.json entry and the local install "
                      "with `cf.py capabilities` and `cf.py doctor`",
    "retried_task": "tasks needing several attempts; compare their FAIL corrections for a gap in the packet or Worker template",
    "dispatch_tokens_missing": "dispatch events are logged without token counts; the logging step after each dispatch in "
                               "SKILL.md section 3 may be skipped or unclear",
    "model_mismatch": "a role ran on another model than intended; check how the Lead passes model/effort (SKILL.md 'When something "
                      "is missing') and routes.json",
    "host_preload_mismatch": "the host preloaded a different skill set than the bundle; check `cf.py gen-agents --check` and the "
                             "installed plugin version",
    "fix_invalid": "a run stopped on this invalid file; the role that wrote it may need a clearer template or SKILL.md step",
}


def _sig(text) -> str:
    """Normalize free text so the same cause groups together: quotes, paths, hex ids and numbers are masked."""
    t = str(text).lower()
    t = re.sub(r"'[^']*'|\"[^\"]*\"", "'_'", t)
    t = re.sub(r"\S*[\\/]\S*", "<path>", t)
    t = re.sub(r"\b(?=[0-9a-f]*\d)[0-9a-f]{8,}\b", "<hex>", t)
    t = re.sub(r"\d+", "N", t)
    return " ".join(t.split())[:160]


def lessons(runs, root, min_count: int = 2) -> dict:
    """Recurring signals across past runs, each with evidence pointers and a hypothesis. Reads files only."""
    runs, root = Path(runs), Path(root)
    hits: dict = {}
    warnings: list[str] = []

    def rel(f) -> str:
        f = Path(f)
        try:
            return f.relative_to(root).as_posix()
        except ValueError:
            return f.as_posix()

    def hit(kind, key, task, f, detail=""):
        hits.setdefault((kind, _sig(key) if key else ""), []).append(
            {"task_id": task, "file": f if isinstance(f, str) else rel(f), "detail": str(detail)[:300]})

    def load(f):
        try:
            return _load(f)
        except (OSError, ValueError) as exc:  # corrupt or unreadable: skip it, never crash
            warnings.append(f"skipped {rel(f)}: {type(exc).__name__}: {str(exc)[:200]}")
            return None

    escalated, seen, n_events = {}, set(), 0
    if runs.is_file():
        for i, line in enumerate(runs.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            if not line.strip():
                continue
            try:
                e = json.loads(line)
                if not isinstance(e, dict):
                    raise ValueError("not a JSON object")
            except ValueError as exc:
                warnings.append(f"skipped {rel(runs)}:{i}: {str(exc)[:200]}")
                continue
            n_events += 1
            where = f"{rel(runs)}:{i}"
            if e.get("event") == "end" and e.get("outcome") == "escalated":
                escalated.setdefault(str(e.get("task_id")), where)
            elif _usage(e) and _key(e) not in seen:
                seen.add(_key(e))
                t = e.get("tokens")
                if not (isinstance(t, (int, float)) and not isinstance(t, bool) and t > 0):
                    hit("dispatch_tokens_missing", str(e.get("role")), str(e.get("task_id")), where, f"attempt {e.get('attempt')}")
    else:
        warnings.append(f"no runs log at {runs.as_posix()}")

    dirs = sorted(p for p in root.iterdir() if p.is_dir()) if root.is_dir() else []
    if not root.is_dir():
        warnings.append(f"no run directory at {root.as_posix()}")
    states = {}

    def items(obj, k) -> list:
        return obj[k] if isinstance(obj.get(k), list) else []

    def scan(d: Path, task: str) -> None:
        base = load(d / "baseline.json") if (d / "baseline.json").exists() else None
        crit = {c.get("id"): c for c in items(base or {}, "criteria") if isinstance(c, dict)}
        packets = {}
        for f in sorted(d.glob("packet-a*.json")):
            if (m := re.fullmatch(r"packet-a(\d+)\.json", f.name)) and (p := load(f)) is not None:
                packets[int(m.group(1))] = p
        if packets and max(packets) > 1:
            hit("retried_task", "", task, d / f"packet-a{max(packets)}.json", f"{max(packets)} attempts")
        for f in sorted(d.glob("verdict-a*.json")):
            v = load(f)
            if v is None:
                continue
            if v.get("verdict") == "FAIL":
                for r in items(v, "criteria"):
                    if isinstance(r, dict) and r.get("result") == "fail":
                        hit("verdict_fail_criterion", (crit.get(r.get("id")) or {}).get("text") or r.get("id"), task, f, r.get("evidence", ""))
                for c in items(v, "corrections"):
                    fix = c.get("fix") if isinstance(c, dict) else c
                    hit("verdict_fail_correction", fix or json.dumps(c, sort_keys=True), task, f, json.dumps(c, sort_keys=True))
            for a in items(v, "command_assessments"):
                if isinstance(a, dict) and a.get("meaningful") is False:
                    hit("command_not_meaningful", (crit.get(a.get("id")) or {}).get("command") or a.get("id"), task, f, a.get("reason", ""))
        for f in sorted(d.glob("rejected/verdict-a*.json")):
            v, m = load(f), re.match(r"verdict-a(\d+)", f.name)
            if v is None:
                continue
            packet = packets.get(int(m.group(1))) if m else None
            errs = check_verdict(packet, v)[0] if packet else []
            for err in errs or ["no structural error; rejected for provenance (nonce or file hashes), not re-checkable after re-dispatch"]:
                hit("rejected_verdict", err, task, f, err)
        for f in sorted(d.glob("rejected/draft-*.json")):
            draft = load(f)
            if draft is None:
                continue
            errs = check_packet({**{k: draft[k] for k in PACKET_FIELDS if k in draft}, "task_id": task, "attempt": 1}, baseline=base) \
                if base else []
            for err in errs or ["no packet error reproducible offline (router floor or Planner size gate)"]:
                hit("rejected_draft", err, task, f, err)
        for f in sorted(d.glob("mutation-a*.json")):
            mu = load(f)
            if mu is None:
                continue
            if mu.get("status") == "unavailable":
                hit("mutation_unavailable", mu.get("reason", ""), task, f, mu.get("reason", ""))
            for r in items(mu, "criteria"):
                if isinstance(r, dict) and cfmutation.classify(r) == "non_discriminating":
                    hit("mutation_not_discriminating", r.get("command") or r.get("id"), task, f, f"criterion {r.get('id')}")
        for f in sorted(d.glob("bundle-*.json")):
            b = load(f)
            if b is not None and b.get("blocked"):
                for why in items(b, "blocked_by") or ["blocked without a reason"]:
                    hit("bundle_blocked", f"{b.get('role')}: {why}", task, f, why)
        for f in sorted(d.glob("model-*.json")):
            mo = load(f)
            if mo is not None and mo.get("status") == "mismatch":
                hit("model_mismatch", f"{mo.get('role')}: intended {mo.get('intended')}, ran {mo.get('effective')}", task, f)
        for f in sorted(d.glob("host-evidence-*.json")):
            h = load(f)
            if h is not None and h.get("preload_ok") is False:
                hit("host_preload_mismatch", f"{h.get('role')}: missing {h.get('missing')}, unexpected {h.get('unexpected')}", task, f)
        try:
            act = next_action(d)  # read-only; derives the state from the files
        except Exception as exc:  # a malformed run must not crash the report
            act = {"action": "unknown"}
            warnings.append(f"could not derive the state of {task}: {type(exc).__name__}: {str(exc)[:200]}")
        states[task] = act["action"]
        if act["action"] == "fix_invalid":
            for err in act.get("errors", []):
                hit("fix_invalid", err, task, Path(act.get("file", d)), err)
    for d in dirs:
        try:
            scan(d, d.name)
        except Exception as exc:  # a malformed file shape must not crash the report
            warnings.append(f"stopped scanning {d.name}: {type(exc).__name__}: {str(exc)[:200]}")
    for task, where in escalated.items():
        notes = [rel(f) for f in sorted((root / task).glob("escalat*"))] if (root / task).is_dir() else []
        hit("run_escalated", "", task, where, f"state_at_end: {states.get(task, 'no run directory')}"
            + (f"; notes: {', '.join(notes)}" if notes else ""))

    patterns, hidden = [], 0
    for (kind, key), ev in hits.items():
        if len(ev) < min_count and kind != "run_escalated":  # escalations are always listed
            hidden += 1
            continue
        ev = sorted(ev, key=lambda x: (x["task_id"], x["file"], x["detail"]))
        patterns.append({"signature": f"{kind}: {key}" if key else kind, "kind": kind, "count": len(ev),
                         "tasks": sorted({x["task_id"] for x in ev}), "evidence": ev[:5],
                         "suggestion": "hypothesis, not a fix: " + LESSON_HINTS[kind]})
    patterns.sort(key=lambda p: (p["kind"] != "run_escalated", -p["count"], p["signature"]))
    return {"schema": "cf-lessons-1", "read_only": True,
            "note": "Suggestions are hypotheses pointing at where to look, not fixes. Nothing was changed. "
                    "Small samples prove nothing; turn a recurring lesson into a reviewed PR with a regression test.",
            "runs": runs.as_posix(), "dir": root.as_posix(), "min_count": min_count,
            "scanned": {"tasks": len(dirs), "events": n_events}, "patterns": patterns,
            "hidden_below_min_count": hidden, "warnings": sorted(warnings)}
