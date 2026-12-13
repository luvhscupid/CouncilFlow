"""CouncilFlow gates: what a packet, report, verdict and mutation probe must hold, and what comes next.

Packet and report checks, the command-check and mutation-evidence validators, the independent-verdict check, attempt
evaluation, next_action and verify_completion. Imports cfcore, cfexec and cfevidence only."""
from __future__ import annotations

import copy
import hmac
import json
from pathlib import Path, PureWindowsPath
import secrets
import time

import cfmutation  # noqa: E402
from cfmutation import has_cmd as _has_cmd, summary as mutation_summary  # noqa: E402
from cfcore import (  # noqa: E402
    BASES, CAUSE_CAP, CAUSES, COMPRESSED, CRITERION_KEYS, MAX_ATTEMPTS, NO_PASS_BASES, PACKET_FIELDS, TIER_RANK,
    VERBATIM, VERDICT_REQUIREMENT_FIELDS, VERDICT_SCHEMA, VERIFIER_REDISPATCHES, WORKER_CAUSES, WORKER_TIERS, _claimed,
    _latest, _load, _load_or_empty, _norm, _paths, _sha, _strings, _text, _tier, _try, any_command, criteria_diff,
    file_sha, load_baseline, max_attempts, packet_floor, pin_criteria,
)
from cfevidence import (  # noqa: E402
    _category_growth, _erased_checks, _erased_fails, _note_fail, _rejected, _worker_changed, _worker_dispatches,
    capability_report, capability_summary, stage3_errors,
)
from cfexec import (  # noqa: E402
    _changed_file_errors, _tree_diff, _tree_hashes, _tree_state, scope_errors,
)


def check_packet(packet: dict, original: dict | None = None, baseline: dict | None = None, cwd=None) -> list[str]:
    errors = [f"missing field: {f}" for f in PACKET_FIELDS if f not in packet]
    if errors:
        return errors
    if not isinstance(packet["attempt"], int) or isinstance(packet["attempt"], bool) or packet["attempt"] < 1:
        errors.append("attempt must be an integer >= 1")
    for f in ("instructions", "files", "writes", "constraints", "tests", "decisions"):
        if not isinstance(packet[f], list) or (packet[f] and not _strings(packet[f])):
            errors.append(f"{f} must be a list of nonempty strings")
    if _strings(packet["writes"]) and packet["writes"]:
        errors += [f"writes: {e}" for e in _changed_file_errors(packet["writes"])]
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
        errors += [f"criterion {c.get('id')} has unsupported keys {sorted(set(c) - CRITERION_KEYS)}" for c in crit
                   if isinstance(c, dict) and set(c) - CRITERION_KEYS]
    for f in VERBATIM:
        if COMPRESSED.search(json.dumps(packet[f])):
            errors.append(f"{f} contains a compression marker; only 'context' may be compressed")
    w = packet["worker"]
    if not isinstance(w, dict) or (w.get("model"), w.get("effort")) not in WORKER_TIERS:
        errors.append(f"worker model/effort must be one of {sorted(WORKER_TIERS)}")
    elif not str(w.get("reason", "")).strip():
        errors.append("worker.reason is required (why this tier)")
    elif _strings(packet["writes"]) or packet["writes"] == []:
        try:
            floor = packet_floor(packet, cwd)["worker_floor"]
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
            errors.append(f"the risk floor cannot be computed: {exc}")
        else:
            if TIER_RANK[(w["model"], w["effort"])] < TIER_RANK[(floor["model"], floor["effort"])]:
                errors.append(f"worker tier is below the risk floor {floor['model']}/{floor['effort']}; raise it "
                              "(no packet field lowers a floor; only the owner changes risk rules)")
    if baseline is not None:
        if packet.get("task_id") != baseline.get("task_id"):
            errors.append("packet task_id differs from the pinned baseline")
        try:
            got = pin_criteria(packet["criteria"])
        except ValueError as exc:
            errors.append(f"criteria cannot be compared with the pinned baseline: {exc}")
        else:
            if got != baseline["criteria"]:
                errors.append(criteria_diff(baseline["criteria"], got))
    if original is not None:
        if packet["criteria"] != original.get("criteria"):
            errors.append("retry changed the acceptance criteria; criteria are fixed for the task")
        if packet["task_id"] != original.get("task_id"):
            errors.append("retry task_id differs from the original packet")
        if packet["attempt"] <= original.get("attempt", 0):
            errors.append("retry attempt must be greater than the original attempt")
        if packet["attempt"] > 1 and not packet.get("prior_failure"):
            errors.append("retry packet must carry prior_failure (the Verifier's failure report)")
        w, ow = packet.get("worker") or {}, original.get("worker") or {}
        if (w.get("model"), w.get("effort")) in TIER_RANK and (ow.get("model"), ow.get("effort")) in TIER_RANK \
                and TIER_RANK[(w["model"], w["effort"])] < TIER_RANK[(ow["model"], ow["effort"])]:
            errors.append("a retry never lowers the Worker tier")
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
    elif status == "done" and any_command(packet):  # the mutation check reverts exactly these files
        errors += _changed_file_errors(report["changed_files"])
    cmds = report.get("commands")
    if not isinstance(cmds, list) or any(not isinstance(c, dict) or "cmd" not in c or not isinstance(c.get("exit"), int) for c in cmds):
        errors.append("commands must be a list of {cmd, exit:int}")
    for banned in ("verdict", "approved", "self_review", "skills_loaded", "loaded_skills", "capabilities_loaded"):
        if banned in report:
            errors.append(f"Worker may not self-evaluate ({banned})")
    return errors


def check_verdict(packet: dict, verdict: dict, limit: int = MAX_ATTEMPTS) -> tuple[list[str], str]:
    """Structural check only: it cannot tell who wrote the verdict. See check_independent_verdict for the gate, which
    passes the limit pinned in the run's baseline.json; `limit` here defaults to 3 only for standalone checks."""
    if not isinstance(verdict, dict):
        return ["verdict must be a JSON object"], "invalid"
    errors = []
    if verdict.get("task_id") != packet.get("task_id") or verdict.get("attempt") != packet.get("attempt"):
        errors.append("verdict task_id/attempt must match the packet")
    if verdict.get("verified_by") == "cf.py check":
        errors.append("a command check is not a Verifier verdict")
    v = verdict.get("verdict")
    if v not in ("PASS", "FAIL"):
        errors.append("verdict must be PASS or FAIL")
    raw = verdict.get("criteria")
    if not isinstance(raw, list):
        errors.append("criteria must be a list of results")
        raw = []
    results = {}
    for r in raw:
        if not isinstance(r, dict) or not isinstance(r.get("id"), str):
            errors.append("every criterion result needs an id")
        elif r["id"] in results:
            errors.append(f"duplicate result for criterion {r['id']}")
        else:
            results[r["id"]] = r
    ids = [c["id"] for c in packet.get("criteria", [])]
    errors += [f"result for unknown criterion {i}" for i in sorted(set(results) - set(ids))]
    for cid in ids:
        r = results.get(cid)
        if r is None:
            errors.append(f"criterion {cid} has no result")
        elif r.get("result") not in ("pass", "fail", "unverified"):
            errors.append(f"criterion {cid} result must be pass|fail|unverified")
        elif not str(r.get("evidence", "")).strip():
            errors.append(f"criterion {cid} has no evidence")
        elif "basis" in r and not (isinstance(r["basis"], str) and r["basis"] in BASES):
            errors.append(f"criterion {cid} basis must be one of {', '.join(BASES)}")
        elif r["result"] == "pass" and r.get("basis") in NO_PASS_BASES:
            errors.append(f"criterion {cid}: a pass cannot rest on basis {r['basis']}")
    all_pass = bool(ids) and all(results.get(i, {}).get("result") == "pass" for i in ids)
    regressions = verdict.get("regressions") or []
    if not isinstance(regressions, list):
        errors.append("regressions must be a list")
        regressions = [regressions]
    if "capability_application" in verdict:
        capp, seen_cap = verdict["capability_application"], set()
        if not isinstance(capp, list):
            errors.append("capability_application must be a list of {id, evidence}")
        else:
            for e in capp:
                if not isinstance(e, dict) or not _text(e.get("id")) or not _text(e.get("evidence")):
                    errors.append("each capability_application entry needs a non-empty string id and evidence")
                elif e["id"] in seen_cap:
                    errors.append(f"duplicate capability_application id {e['id']}")
                else:
                    seen_cap.add(e["id"])
    if v == "PASS" and (not all_pass or regressions):
        errors.append("PASS requires every criterion pass with evidence and no regressions")
    if v == "FAIL" and not (isinstance(verdict.get("corrections"), list) and verdict["corrections"]):
        errors.append("FAIL requires corrections (what to fix, where)")
    if errors:
        return errors, "invalid"
    if v == "PASS":
        return [], "done"
    return [], "retry" if packet.get("attempt", 1) < limit else "escalate"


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


# ---- command check (Result A) and Verifier dispatch record
def validate_check(d: Path, n: int, packet: dict) -> tuple[list[str], str | None]:
    f = _paths(d, n)["check"]
    try:
        c = _load(f)
    except (OSError, ValueError) as exc:
        return [f"{f.name}: {exc}"], None
    errors = []
    if c.get("schema") != "cf-check-1" or c.get("verified_by") != "cf.py check" or c.get("independent") is not False:
        errors.append("check result is malformed (schema/verified_by/independent)")
    if c.get("task_id") != packet["task_id"] or c.get("attempt") != n:
        errors.append("check result task_id/attempt must match the packet")
    if c.get("result") not in ("PASS", "FAIL"):
        errors.append("check result must be PASS or FAIL")
    pf, rf = _paths(d, n)["packet"], _paths(d, n)["report"]
    if c.get("packet_sha256") != file_sha(pf) or c.get("report_sha256") != file_sha(rf):
        errors.append("check result is stale: the packet or report changed after the check ran")
    rows = c.get("criteria")
    ids = [x["id"] for x in packet["criteria"] if _has_cmd(x)]
    if not isinstance(rows, list) or [r.get("id") if isinstance(r, dict) else None for r in rows] != ids:
        errors.append("check result must list every command criterion once, in packet order")
    elif c.get("result") == "PASS" and any(r.get("result") != "pass" or r.get("exit") != 0 for r in rows):
        errors.append("check result PASS contradicts its criterion rows")
    elif c.get("result") == "FAIL" and not c.get("corrections"):
        errors.append("check result FAIL needs corrections")
    return errors, (c.get("result") if not errors else None)


def mutation_evidence(d: Path, n: int, packet: dict) -> cfmutation.Evidence:
    """Read attempt n's mutation file and hand it to cfmutation with the current packet and report hashes."""
    p = _paths(d, n)
    try:
        m, why = _load(p["mutation"]), ""
    except (OSError, ValueError) as exc:
        m, why = None, f"{p['mutation'].name}: {exc}"
    shas = [file_sha(p[k]) if p[k].is_file() else None for k in ("packet", "report")]
    return cfmutation.evaluate(m, packet, n, *shas, why)


def validate_mutation(d: Path, n: int, packet: dict) -> list[str]:
    return mutation_evidence(d, n, packet).errors


def check_independent_verdict(d: Path, n: int, packet: dict, verdict: dict) -> tuple[list[str], str]:
    """check_verdict plus provenance: the verdict must answer this attempt's recorded Verifier dispatch.

    This proves the verdict is bound to the exact packet/report/check files and was produced by a holder of the
    dispatch nonce. It does not prove an independent model wrote it (the nonce is readable by anyone who can read
    the run directory); see docs/councilflow-2.0.md, Trust boundaries.
    """
    errors, nxt = check_verdict(packet, verdict, max_attempts(load_baseline(d)))
    paths = _paths(d, n)
    rec0 = _load_or_empty(paths["dispatch"])
    if rec0.get("verdict_schema") == VERDICT_SCHEMA and isinstance(verdict, dict) and isinstance(verdict.get("criteria"), list):
        # a dispatch issued by this version requires a basis on every result; older dispatch records keep it optional
        errors += [f"criterion {r.get('id')} has no basis (one of {', '.join(BASES)}); every result must say what it rests on"
                   for r in verdict["criteria"] if isinstance(r, dict) and "basis" not in r]
    needs_check = any_command(packet)  # every command runs on the real tree, mixed packets too (plan task 1.2)
    try:
        rec = _load(paths["dispatch"])
    except (OSError, ValueError):
        return errors + ["no recorded Verifier dispatch (dispatch-a%d.json); run `cf.py dispatch`" % n], "invalid"
    if rec.get("schema") != "cf-dispatch-1" or rec.get("role") != "verifier" or rec.get("task_id") != packet["task_id"] \
            or rec.get("attempt") != n or not _text(rec.get("nonce")):  # a nonce-less record would match any default
        errors.append("dispatch record is malformed or belongs to another task/attempt")
    elif "locked_outcome" in rec and rec["locked_outcome"] != "FAIL":
        errors.append("dispatch record is malformed or belongs to another task/attempt")
    if rec.get("packet_sha256") != file_sha(paths["packet"]) or rec.get("report_sha256") != file_sha(paths["report"]):
        errors.append("the packet or report changed after the Verifier was dispatched")
    if needs_check and rec.get("check_sha256") != (file_sha(paths["check"]) if paths["check"].is_file() else None):
        errors.append("the command check changed after the Verifier was dispatched")
    if needs_check and paths["check"].is_file() and isinstance(verdict, dict) and verdict.get("verdict") == "PASS"             and _load(paths["check"]).get("result") != "PASS":
        errors.append("a PASS verdict cannot stand against a failing command check")
    if any_command(packet) and rec.get("mutation_sha256") != (file_sha(paths["mutation"]) if paths["mutation"].is_file() else None):
        errors.append("the mutation check changed after the Verifier was dispatched")
    seen = rec.get("files_sha256")
    if isinstance(seen, dict) and isinstance(verdict, dict) and verdict.get("verdict") == "PASS":
        now = _tree_hashes(rec.get("root", "."), seen)
        changed = sorted(f for f in seen if now[f] != seen[f])
        if changed:
            errors.append(f"source files changed after the Verifier was dispatched: {', '.join(changed)}; "
                          "restore them, or run `cf.py dispatch` and verify again")
        elif isinstance(rec.get("tree"), dict):
            moved = _tree_diff(rec["tree"], _tree_state(rec.get("root", ".")), rec.get("ignore") or ())
            if moved:
                errors.append(f"the working tree changed after the Verifier was dispatched: {', '.join(moved[:10])}; "
                              "restore it, or run `cf.py dispatch` and verify again")
    if not isinstance(verdict, dict) or not hmac.compare_digest(str(verdict.get("nonce", "")), str(rec.get("nonce") or secrets.token_hex(16))):
        old = [_load_or_empty(f).get("nonce") for f in _rejected(d, n, "dispatch")]
        stale = isinstance(verdict, dict) and str(verdict.get("nonce", "")) in [o for o in old if isinstance(o, str) and o]
        errors.append("verdict nonce does not match the Verifier dispatch record"
                      + (" (it echoes a superseded dispatch)" if stale else ""))
    # An earlier invalid verdict that claimed FAIL locks the attempt to FAIL, so a rejected FAIL cannot be re-rolled into a
    # PASS. The lock is also derived from rejected/, so deleting the field from the dispatch file does not lift it.
    # Tamper-evidence against mistakes and other roles, not authentication: whoever can edit the run directory can bypass it.
    locked = rec.get("locked_outcome") == "FAIL" or any(_claimed(f) == "FAIL" for f in _rejected(d, n, "verdict"))
    if locked and isinstance(verdict, dict) and verdict.get("verdict") == "PASS":
        errors.append("this dispatch is locked to FAIL (an earlier invalid verdict for this attempt claimed FAIL); "
                      "only a valid FAIL is accepted")
    assess = verdict.get("command_assessments", []) if isinstance(verdict, dict) else []
    by_id = {}
    if not isinstance(assess, list):
        errors.append("command_assessments must be a list")
        assess = []
    for a in assess:
        if not isinstance(a, dict) or not isinstance(a.get("id"), str) or not isinstance(a.get("meaningful"), bool) \
                or not str(a.get("reason", "")).strip() or not isinstance(a.get("regression_guard", False), bool):
            errors.append("each command assessment needs id, meaningful (bool) and a reason; regression_guard, if given, is a bool")
        else:
            by_id[a["id"]] = a
    results = {r.get("id"): r for r in verdict.get("criteria", []) if isinstance(r, dict)} if isinstance(verdict, dict) else {}
    if isinstance(verdict, dict) and verdict.get("verdict") == "PASS":
        guarded = {i for i, a in by_id.items() if a.get("regression_guard") is True}
        refused = cfmutation.blocked(mutation_evidence(d, n, packet), guarded, paths["mutation"].name) \
            if any_command(packet) else {}
        for c in packet["criteria"]:
            if not str(c.get("command", "")).strip():
                continue
            a = by_id.get(c["id"])
            if a is None:
                errors.append(f"criterion {c['id']} has a command, so the Verifier must assess whether it tests the criterion")
            elif not a["meaningful"] and results.get(c["id"], {}).get("result") == "pass":
                errors.append(f"criterion {c['id']}: a command judged not meaningful cannot support a pass")
            elif c["id"] in refused:
                errors.append(refused[c["id"]])
    capp = verdict.get("capability_application") if isinstance(verdict, dict) else None
    cited = [e["id"] for e in capp if isinstance(e, dict) and isinstance(e.get("id"), str)] if isinstance(capp, list) else []
    if cited:
        try:
            have = {c.get("id") for c in _load(d / f"bundle-worker-a{n}.json")["capabilities"]}
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            errors.append(f"capability_application needs a readable bundle-worker-a{n}.json to check its ids against")
        else:
            errors += [f"capability_application id {i} is not in bundle-worker-a{n}.json" for i in sorted(set(cited) - have)]
    if isinstance(verdict, dict):
        try:  # a missing bundle adds no error here: stage3_errors reports it at end time
            wanted = _load(d / f"bundle-verifier-a{n}.json")["requirements"]
        except (OSError, ValueError, KeyError, TypeError):
            wanted = []
        errors += [f"the Verifier bundle requires {f} (a non-empty list) in the verdict" for f in VERDICT_REQUIREMENT_FIELDS
                   if isinstance(wanted, list) and f in wanted and not (isinstance(verdict.get(f), list) and verdict[f])]
    return errors, ("invalid" if errors else nxt)


def retry_counts(d: Path, upto: int) -> dict:
    """Retries per cause in packet-a2..a<upto>. A retry packet without a cause (made before causes existed) counts as
    an implementation retry."""
    counts = {}
    for k in range(2, upto + 1):
        cause = ((_try(Path(d) / f"packet-a{k}.json") or {}).get("retry") or {}).get("cause", "implementation")
        counts[cause] = counts.get(cause, 0) + 1
    return counts


def worker_attempts(d: Path, upto: int) -> int:
    """Worker attempts consumed by the work itself: the first one plus implementation and out-of-scope retries.
    Environment, missing-context and bad-packet retries are not the Worker's failure and have their own cap."""
    return 1 + sum(v for c, v in retry_counts(d, upto).items() if c in WORKER_CAUSES)


def escalation_trigger(d: Path, n: int, verdict: dict) -> str | None:
    """Why the next implementation attempt runs one tier higher: a reported regression, a criterion failing on two
    attempts in a row, or a criterion that passed on the previous attempt failing now. None: retry at the same tier."""
    res = lambda v: {c["id"]: c.get("result") for c in (v or {}).get("criteria", []) if isinstance(c, dict) and "id" in c}
    now, prev = res(verdict), res(_try(Path(d) / f"verdict-a{n - 1}.json") if n > 1 else None)
    failed = {i for i, r in now.items() if r != "pass"}
    if verdict.get("regressions"):
        return "the Verifier reported a regression"
    if twice := sorted(i for i in failed if prev.get(i, "pass") != "pass"):
        return f"criterion {', '.join(twice)} failed on two attempts in a row"
    if broke := sorted(i for i in failed if prev.get(i) == "pass"):
        return f"previously passing criterion {', '.join(broke)} now fails"
    return None


def retry(pf: Path, src: Path, opts: dict) -> tuple[dict, list[str]]:
    """Next packet for a failed, blocked or out-of-scope attempt, according to its cause. Returns ({"packet": ...}, [])
    for a new attempt, ({"next": "ask_owner" | "escalate", ...}, []) when the owner must decide, or ({}, errors)."""
    packet, d = _load(pf), pf.parent
    cause = opts.get("cause")
    if cause is not None and cause not in CAUSES:
        return {}, [f"--cause must be one of {', '.join(CAUSES)}"]
    base = load_baseline(d)
    limit = max_attempts(base)
    errors = check_packet(packet, baseline=base)
    n = packet.get("attempt")
    if not errors and (pf.name != f"packet-a{n}.json" or n != _latest(d)):
        errors = ["retry must start from the latest packet-a<N>.json of the run directory"]
    if errors:
        return {}, errors
    p, second, trigger, outside = _paths(d, n), _load(src), None, []
    if src.resolve() == p["report"].resolve():
        errors = check_report(packet, second)
        if errors:
            return {}, errors
        outgrown = _category_growth(d, n) + _worker_changed(d, n, bundle_too=False) + _worker_dispatches(d, n, first=n)
        if second["status"] == "blocked":
            kind = second.get("blocker_kind")
            cause = cause or (kind if kind in CAUSES and kind != "implementation" else "unknown")
            failure = [{"blocker": second.get("blocker"), "blocker_kind": kind}]
        elif cause == "out_of_scope":
            serr, outside = scope_errors(d, packet)
            if not outside:
                return {}, serr or ["nothing changed outside the declared writes; out_of_scope needs a scope violation"]
            failure = [{"scope_violation": outside}]
        elif outgrown:  # no dispatched Worker of the right category: a new attempt, counted like an implementation retry
            cause = cause or "implementation"
            failure = [{"blocker": "the report has no dispatched Worker of the right category: " + "; ".join(outgrown)}]
        else:
            return {}, ["report is not blocked; retry needs a FAIL verdict, a blocked report, a report with no dispatched Worker "
                        "of the right category, or a scope violation (--cause out_of_scope)"]
    elif src.resolve() == p["check"].resolve():
        return {}, ["a command check is not a retry source: the Verifier must confirm the failure first (cf.py next)"]
    elif src.resolve() == p["verdict"].resolve():  # a FAIL verdict from the recorded Verifier dispatch
        errors, nxt = check_independent_verdict(d, n, packet, second)
        if errors:
            return {}, errors
        if nxt == "done":
            return {}, ["verdict is PASS; nothing to retry"]
        cause, failure = cause or "implementation", second.get("corrections")
        if cause == "implementation":
            trigger = escalation_trigger(d, n, second)
    else:
        return {}, [f"retry source must be {p['report'].name} (blocked or out of scope) or {p['verdict'].name} of attempt {n}"]
    counts = retry_counts(d, n)
    if cause in ("wrong_criteria", "unknown"):
        return {"next": "ask_owner", "cause": cause, "reason": "criteria are fixed and a stronger model cannot repair them"
                if cause == "wrong_criteria" else "the cause cannot be established; never guess it"}, []
    if cause in WORKER_CAUSES and worker_attempts(d, n) >= limit:
        return {"next": "escalate", "cause": cause, "reason": f"attempt {n} was the last of the {limit} attempts pinned at "
                f"`cf.py start`; no retry: end the task with `cf.py end {packet['task_id']} escalated`"}, []
    if cause not in WORKER_CAUSES and counts.get(cause, 0) >= CAUSE_CAP:
        return {"next": "ask_owner", "cause": cause, "reason": f"{CAUSE_CAP} {cause} retries already; the owner decides"}, []
    note, auth, new = opts.get("note") or "", opts.get("owner_authorized") or "", copy.deepcopy(packet)
    new.update(attempt=n + 1, prior_failure=failure)
    if cause == "implementation":
        action = "same tier, with the Verifier's reproduction"
        if trigger:
            rank = TIER_RANK[(new["worker"]["model"], new["worker"]["effort"])]
            if rank == max(TIER_RANK.values()):
                return {"next": "escalate", "cause": cause, "reason": f"{trigger}; already at the top Worker tier"}, []
            up = next(t for t, r in TIER_RANK.items() if r == rank + 1)
            new["worker"] = dict(new["worker"], model=up[0], effort=up[1])
            action = f"raised one tier to {up[0]}/{up[1]}: {trigger}"
    elif cause == "missing_context":
        ctx = opts.get("context") or ""
        if not ctx.strip():
            return {}, ["missing_context needs --context TEXT: the context the Worker lacked"]
        new["context"] = f"{packet['context']}\n\nAdded for attempt {n + 1}: {ctx}"
        action = "context supplied"
    elif cause == "environment":
        if not note.strip():
            return {}, ["environment needs --note TEXT: what was repaired"]
        action = f"environment repaired: {note}"
    elif cause == "bad_packet":
        draft = _load(opts["replan"]) if opts.get("replan") else None
        if not isinstance(draft, dict):
            return {}, ["bad_packet needs --replan DRAFT: a corrected Planner draft (criteria stay as pinned)"]
        new.update({f: draft[f] for f in ("objective", "context", "instructions", "files", "writes", "constraints",
                                          "expected_output", "tests", "decisions") if f in draft})
        if draft.get("route_tags"):
            new["route"] = dict(new.get("route") or {}, tags=[t for t in (" ".join(x.lower().split()) for x in str(draft["route_tags"]).split("|")) if t])
        action = "packet re-planned"
    else:  # out_of_scope: only an explicit owner decision widens the write set
        adds = [_norm(w) for w in opts.get("writes_add") or []]
        if not adds or not auth.strip():
            return {}, ["out_of_scope needs --writes-add PATH... and --owner-authorized TEXT (the owner's decision); "
                        "otherwise the owner restores the files"]
        if missing := sorted(set(outside) - set(adds)):
            return {}, [f"still outside the writes after --writes-add: {', '.join(missing)}; the owner restores them or adds them"]
        new["writes"] = sorted({_norm(w) for w in new["writes"]} | set(adds))
        action = f"writes amended by the owner ({auth}): {', '.join(adds)}"
    if note and cause != "environment":
        new["decisions"] = list(new["decisions"]) + [note]
    try:  # the floor follows the new writes and scope; it only ever raises the tier
        new["route"] = packet_floor(new)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        return {}, [f"the risk floor cannot be computed: {exc}"]
    floor = new["route"]["worker_floor"]
    if TIER_RANK[(new["worker"]["model"], new["worker"]["effort"])] < TIER_RANK[(floor["model"], floor["effort"])]:
        new["worker"] = dict(new["worker"], model=floor["model"], effort=floor["effort"])
        action += f"; raised to the recomputed risk floor {floor['model']}/{floor['effort']}"
    new["retry"] = {"cause": cause, "source": src.name, "action": action, "note": note or None,
                    "owner_authorization": auth or None, "ts": round(time.time(), 3)}
    errors = check_packet(new, original=packet, baseline=base)
    if errors:
        return {}, errors
    out = pf.with_name(f"packet-a{new['attempt']}.json")
    with open(out, "x", encoding="utf-8", newline="\n") as fh:  # never overwrite: numbering stays contiguous
        fh.write(json.dumps(new, indent=2, ensure_ascii=False) + "\n")
    return {"packet": str(out), "attempt": new["attempt"], "cause": cause, "action": action,
            "worker": _tier(new, "worker"), "verifier": _tier(new, "verifier")}, []


def evaluate_attempt(d: Path, k: int, base: dict, latest: bool = False) -> dict:
    """The Lead's next action for attempt k, derived only from the files in the run directory (and, for the latest
    attempt, the repository: its actual changes must stay inside the packet's `writes`)."""
    p = _paths(d, k)
    cur = p["packet"]

    def bad(f, errors):
        return {"action": "fix_invalid", "file": str(f), "errors": errors}
    try:
        packet = _load(p["packet"])
        errors = check_packet(packet, baseline=base)
        if packet.get("attempt") != k:
            errors.append(f"{p['packet'].name} declares attempt {packet.get('attempt')}")
        if k > 1 and not packet.get("prior_failure"):
            errors.append("retry packet must carry prior_failure (the failure report)")
        if errors:
            return bad(p["packet"], errors)
        bundle = d / f"bundle-worker-a{k}.json"
        if bundle.is_file() and _load(bundle).get("blocked"):
            return {"action": "blocked_capability", "role": "worker", "attempt": k, "file": str(bundle), "errors": _load(bundle)["blocked_by"]}
        if not p["report"].exists():
            return {"action": "dispatch_worker", "attempt": k, "packet": str(p["packet"]), "prepare": f"cf.py resolve {d} --role worker",
                    **_tier(packet, "worker")}
        cur = p["report"]
        report = _load(p["report"])
        errors = check_report(packet, report)
        if errors:
            return bad(p["report"], errors)
        if report["status"] == "blocked":
            return {"action": "blocked", "blocker": report["blocker"], "blocker_kind": report.get("blocker_kind"),
                    "command": f"cf.py retry {p['packet']} {p['report']} --cause CAUSE"}
        outgrown = _category_growth(d, k) + _worker_changed(d, k, bundle_too=False) + _worker_dispatches(d, k, first=k)
        if outgrown:  # no Worker, or not one chosen for this change: it counts as blocked before a Verifier is paid for;
            # the way on is a retry (reviewer B F1, reviewer C F3)
            return {"action": "blocked", "blocker": "the report has no dispatched Worker of the right category",
                    "command": f"cf.py retry {p['packet']} {p['report']}", "errors": outgrown}
        if latest:  # the tree now, against the start snapshot; never the Worker's word, never auto-reverted
            serr, outside = scope_errors(d, packet)
            if serr:
                return {"action": "scope_violation", "attempt": k, "paths": outside, "errors": serr,
                        "instruction": "stop and tell the owner; never revert anything yourself. The owner either restores "
                                       "these files, or authorizes adding them: cf.py retry ... --cause out_of_scope "
                                       "--writes-add PATH --owner-authorized TEXT"}
        fail_source = None
        if any_command(packet):
            erased = [f"a command check recorded for attempt {k} (verdicts.jsonl, sha256 {e[:12]}) is missing: a command "
                      "check cannot be deleted or rewritten; restore it (to check a changed tree, `cf.py check --again` "
                      "keeps the old result)" for e in _erased_checks(d, k)][:1]
            if not p["check"].exists():
                if erased:
                    return bad(p["check"], erased)
                return {"action": "run_check", "attempt": k, "command": f"cf.py check {d}"}
            cur = p["check"]
            errors, result = validate_check(d, k, packet)
            if errors or erased:
                return bad(p["check"], errors or erased)
            # a failing check still goes to the Verifier: it confirms the failure is real and not a broken command
        if any_command(packet):
            if not p["mutation"].exists():
                return {"action": "run_mutation", "attempt": k, "command": f"cf.py mutate {d}"}
            cur = p["mutation"]
            errors = validate_mutation(d, k, packet)
            if errors:
                return bad(p["mutation"], errors)
        if fail_source is None:
            erased = _erased_fails(d, k)
            if erased:
                return bad(p["verdict"], [f"a FAIL verdict saved for attempt {k} (verdicts.jsonl, sha256 {erased[0][:12]}) is "
                                          "missing: a FAIL cannot be deleted or overwritten; restore it, then retry"])
            if not p["verdict"].exists():
                risks = d / "risks.json"
                return {"action": "dispatch_verifier", "attempt": k, "packet": str(p["packet"]), "report": str(p["report"]),
                        "risks": str(risks) if risks.exists() else None, "prepare": f"cf.py dispatch {d}",
                        "check": str(p["check"]) if any_command(packet) else None,
                        "mutation": str(p["mutation"]) if any_command(packet) else None, **_tier(packet, "verifier")}
            cur = p["verdict"]
            _note_fail(d, k)
            errors, nxt = check_independent_verdict(d, k, packet, _load(p["verdict"]))
            if errors and len(_rejected(d, k, "verdict")) >= VERIFIER_REDISPATCHES:
                return {"action": "ask_owner", "attempt": k, "errors": errors,
                        "reason": f"{VERIFIER_REDISPATCHES} invalid Verifier verdicts already for attempt {k}; no more Verifier "
                                  "dispatches until the owner decides (the Worker tier is unchanged)"}
            if errors:
                return bad(p["verdict"], errors)
            if nxt == "done":
                return {"action": "done", "attempt": k}
            fail_source = p["verdict"]
        if worker_attempts(d, k) < max_attempts(base):
            return {"action": "retry", "packet": str(p["packet"]), "verdict": str(fail_source),
                    "command": f"cf.py retry {p['packet']} {fail_source} [--cause CAUSE]"}
        return {"action": "escalate", "attempt": k}
    except (OSError, ValueError) as exc:
        return bad(cur, [str(exc)])


def next_action(run_dir) -> dict:
    """Derive the Lead's single next action from the files in run_dir. Its only write: a verdict file that claims FAIL
    and is not yet in verdicts.jsonl is recorded there, so it cannot be deleted unseen."""
    d = Path(run_dir)
    try:
        base = load_baseline(d)
    except (OSError, ValueError) as exc:
        return {"action": "fix_invalid", "file": str(d / "baseline.json"), "errors": [str(exc)]}
    n = _latest(d)
    if n is None:
        return {"action": "plan"}
    for k in range(1, n + 1):
        if not _paths(d, k)["packet"].is_file():
            return {"action": "fix_invalid", "file": str(_paths(d, k)["packet"]),
                    "errors": [f"attempts must be contiguous: packet-a{k}.json is missing but packet-a{n}.json exists"]}
    for k in range(1, n):
        act = evaluate_attempt(d, k, base)
        if act["action"] == "fix_invalid":
            return act
        if act["action"] not in ("retry", "blocked"):
            return {"action": "fix_invalid", "file": str(_paths(d, n)["packet"]),
                    "errors": [f"packet-a{n}.json exists but attempt {k} was never failed (state: {act['action']})"]}
    if worker_attempts(d, n) > max_attempts(base):  # retries for other causes have their own cap (CAUSE_CAP)
        return {"action": "fix_invalid", "file": str(_paths(d, n)["packet"]),
                "errors": [f"packet-a{n}.json is past the {max_attempts(base)} Worker attempts pinned at `cf.py start`"]}
    return evaluate_attempt(d, n, base, latest=True)


def verify_completion(d: Path, runs: Path | None = None, registry=None) -> tuple[list[str], dict]:
    """Everything `end verified` requires, derived from the run directory alone. Returns (errors, evidence)."""
    d = Path(d)
    try:
        load_baseline(d, runs)
    except (OSError, ValueError) as exc:
        return [str(exc)], {}
    act = next_action(d)
    if act["action"] != "done":
        return [f"the run is not complete: next action is {act['action']}"] + list(act.get("errors", [])), {}
    n = act["attempt"]
    p = _paths(d, n)
    s3 = stage3_errors(d, n, _load(p["packet"]), _load(p["verdict"]), registry)
    if s3:
        return ["mandatory capability evidence is incomplete"] + s3, {}
    evidence = {"attempt": n, "criteria_sha256": _load(d / "baseline.json")["criteria_sha256"],
                "packet_sha256": file_sha(p["packet"]), "report_sha256": file_sha(p["report"]),
                "dispatch_sha256": file_sha(p["dispatch"]), "verdict_sha256": file_sha(p["verdict"]),
                "check_sha256": file_sha(p["check"]) if p["check"].is_file() else None,
                "mutation_sha256": file_sha(p["mutation"]) if p["mutation"].is_file() else None,
                "mutation": mutation_summary(_load(p["mutation"]), _load(p["verdict"]), _load(p["packet"])) if p["mutation"].is_file() else None,
                "tree_sha256": _sha(json.dumps(_load(p["dispatch"]).get("tree"), sort_keys=True).encode()),
                "verifier_dispatches": len(_rejected(d, n, "dispatch")) + 1,
                "rejected_verdicts": [{"file": f.name, "verdict": _claimed(f)} for f in _rejected(d, n, "verdict")],
                "registry_sha256": _load(d / "preflight.json")["registry_sha256"],
                "route": {k: _load(p["packet"]).get("route", {}).get(k) for k in ("engine", "route", "floor_route")}}
    try:  # reporting only: absent host or application evidence is never an error
        evidence["capability_summary"] = capability_summary(capability_report(d, n))
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        evidence["capability_summary"] = {"error": str(exc)}
    return [], evidence
