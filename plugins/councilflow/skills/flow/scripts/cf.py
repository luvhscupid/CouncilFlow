"""CouncilFlow helper: build packets, drive the run, check handoffs, log runs. Standard library only.

  cf.py version                                      the plugin version (plugin.json is its only source)

  cf.py start TASK_ID --runs RUNS.jsonl --criteria FILE [--max-attempts N]   pin the criteria and the attempt limit (default 3)
                                                     (baseline.json + hash in the log), create the run dir
  cf.py packet DRAFT --task-id ID --dir RUNDIR       Planner draft -> RUNDIR/packet-a1.json (+ risks.json)
  cf.py next RUNDIR                                  the one next action for the Lead
  cf.py retry PACKET VERDICT_OR_REPORT [--note TEXT]   write packet-a<N+1>.json (refused past the pinned limit)
  cf.py check RUNDIR                                 run every criterion `command` on the real tree (mixed packets too), write
                                                     check-a<N>.json (a command check, NOT a verdict); a FAIL blocks every PASS
  cf.py mutate RUNDIR [--repo ROOT] [--base REF]     run each criterion `command` on a copy (control), then again with the changed files
                                                     reverted to REF (default HEAD) -> mutation-a<N>.json: can the command fail without the change?
                                                     check and mutate run commands through the shell, unsandboxed; a timeout kills the shell's
                                                     process group (POSIX) or its process tree via taskkill /T (Windows), but descendants
                                                     that detach can survive; secret-named environment values are redacted from recorded output
                                                     (changed_files must be repo-relative; the files of every attempt are reverted)
  cf.py dispatch RUNDIR                              record the Verifier dispatch (dispatch-a<N>.json) and print its nonce; running it
                                                     again keeps the old record under rejected/dispatch-a<N>-<ms>.json
  cf.py classify RUNDIR [--files F...] [--declare CAT...]   deterministic task categories -> classification.json
  cf.py adhd RUNDIR --facts FILE                     apply ADHD's fixed trigger rule -> adhd.json
  cf.py preflight RUNDIR [--memory-status FILE]      probe the mandatory infrastructure -> preflight.json (exit 2 = blocked)
  cf.py resolve RUNDIR --role planner|worker|verifier   resolve + validate the role's mandatory bundle -> bundle-*.json (exit 2 = blocked)
  cf.py model-evidence RUNDIR --role R --attempt N --effective MODEL [--source TEXT]   record the model that really ran
  cf.py gen-agents [--check]                         (re)generate every role/category agent file from the registry
  cf.py host-evidence RUNDIR --role R --attempt N --debug-log FILE [--occurrence K]   what the host's debug log says was preloaded and which model ran
  cf.py capability-report RUNDIR [--attempt N]       read-only: per role and capability, separate CONFIGURED / PRELOADED / OBSERVED / APPLIED evidence with its source
  cf.py save-json SRC DEST                          save a role's JSON answer verbatim (repairs lone backslashes only); never overwrites
  cf.py capabilities [--pin]                         show every registry capability's real state (--pin records this machine's
                                                     skill hashes in <Claude config>/councilflow/capabilities.lock.json)
  cf.py end TASK_ID OUTCOME --runs RUNS.jsonl        log the end; `verified` is refused unless the run directory proves completion
  cf.py doctor [--static] [--memory-status FILE]     setup health check: plugin files, then this machine's mandatory
                                                     capabilities and preflight probes (--static: plugin files only)
  cf.py route "<planner route tags>"                 Worker floor + Verifier tier (semantic router)
  cf.py check-packet PACKET [--original FIRST]       Lead -> Worker packet; retries keep criteria identical
  cf.py check-report PACKET REPORT                   Worker -> Verifier report
  cf.py check-verdict PACKET VERDICT                 Verifier -> Lead; prints next: done|retry|escalate
  cf.py log RUNS.jsonl '<event json>'                append one run event (exact duplicates are skipped)
  cf.py metrics RUNS.jsonl                           cost/time per verified result and pass rates
  cf.py lessons [--runs RUNS.jsonl] [--dir RUNS_DIR] [--out FILE] [--min-count N]   optional, read-only: recurring failure
                                                     signals across past runs with evidence paths; suggestions are hypotheses,
                                                     never applied (defaults .councilflow/v2/runs.jsonl, .councilflow/v2, 2)

Exit 0 = valid, 2 = invalid (errors on stderr as JSON). Checks are structural; they do not prove the work.
"""
from __future__ import annotations

import argparse
import contextlib
import copy
import hashlib
import hmac
import json
import os
from pathlib import Path, PureWindowsPath
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import time

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import cfcaps  # noqa: E402  (registry, classification, bundles, probes)
import cfmutation  # noqa: E402  (what mutation evidence means)
from cfmutation import has_cmd as _has_cmd, summary as mutation_summary  # noqa: E402
import cfcore  # noqa: E402
from cfcore import (  # noqa: E402,F401
    BASES, CF_EVENTS, COMPRESSED, CRITERION_KEYS, LEDGER, MAX_ATTEMPTS,
    NO_PASS_BASES, PACKET_FIELDS, TASK_ID, TIER_RANK, VERBATIM, VERDICT_REQUIREMENT_FIELDS,
    VERDICT_SCHEMA, WORKER_TIERS, _append_event, _cf_event, _claimed, _ended,
    _events, _fail, _key, _latest, _ledger, _ledger_append,
    _load, _load_or_empty, _locked, _norm, _paths, _registry,
    _run_root, _set_aside, _sha, _strings, _text, _tier,
    _try, _write_json, all_commands, any_command, canonical_criteria, criteria_diff,
    criteria_sha256, file_sha, load_baseline, max_attempts, pin_criteria, route,
    write_baseline,
)
import cfexec  # noqa: E402
from cfexec import (  # noqa: E402,F401
    COPY_SKIP, EXEC_TIMEOUT, GIT_LOCATORS, MIN_SECRET_LEN, RUNNER_FILES, RUNNER_PATTERN, SECRET_NAME, START_FILES,
    START_FILES_CAP, START_FILE_CAP, START_NOTICE, TEST_DIRS, _ASSIGNMENT, _PROVIDER_TOKEN, _URL_USERINFO, _again,
    _changed_file_errors, _copy_env, _copy_into, _exact_name, _fresh_run, _git, _is_test_file, _output_shape,
    _probe_copy, _redact, _reported_files, _revert, _run_shell, _snapshot_for, _start_content, _tree_diff,
    _tree_files, _tree_files_moved, _tree_hashes, _tree_state, _unreported, mutation_probe, run_check, run_mutation,
    start_snapshot, store_start_files,
)
import cfevidence  # noqa: E402
from cfevidence import (  # noqa: E402,F401
    MCP_SERVERS, READY, _category_growth, _erased_checks, _erased_fails, _first_ts, _late_evidence, _lead_called,
    _machine_checks, _note_fail, _rejected, _stage3_files, _tool_calls, _worker_changed, _worker_dispatches,
    adhd_run, capability_report, capability_rows, capability_summary, classify_run, doctor, haystack, host_evidence,
    issue_dispatch, load_classification, preflight_run, record_model, resolve_run, role_dispatch, stage3_errors,
)
import cfgates  # noqa: E402
from cfgates import (  # noqa: E402,F401
    check_independent_verdict, check_packet, check_report, check_verdict, evaluate_attempt, mutation_evidence,
    next_action, packet_warnings, report_warnings, validate_check, validate_mutation, verify_completion,
)


def build_packet(draft: dict, task_id: str, engine: str = "aurelio") -> tuple[dict, bool]:
    """Draft -> Worker packet; a below-floor worker tier is raised to the router floor. Returns (packet, raised)."""
    packet = {f: draft[f] for f in PACKET_FIELDS if f in draft}
    packet.update(task_id=task_id, attempt=1, route=route(str(draft.get("route_tags", "")), engine=engine))
    w, floor, raised = packet.get("worker"), packet["route"]["worker_floor"], False
    if isinstance(w, dict) and floor and (w.get("model"), w.get("effort")) in TIER_RANK and not str(w.get("override_reason", "")).strip():
        if TIER_RANK[(w["model"], w["effort"])] < TIER_RANK.get((floor["model"], floor["effort"]), 0):
            packet["worker"] = dict(w, model=floor["model"], effort=floor["effort"])
            raised = True
    return packet, raised


# (plan task 1.4), and of every command check `cf.py check` wrote (kind "check")


def _usage(e: dict) -> bool:
    """An event that carries the Lead's own figures: a `usage` event, or a dispatch logged by the Lead before cf.py
    wrote dispatch events (no "source")."""
    return e.get("event") == "usage" or (e.get("event") == "dispatch" and e.get("source") != "cf")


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


class _ArgError(ValueError):
    """A command-line mistake, reported in cf.py's own JSON error format (exit 2), never argparse's usage text."""


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise _ArgError(f"{self.prog}: {message}")


def _parser() -> argparse.ArgumentParser:
    """One subcommand per cf.py command (plan 7.3). Options a command does not take are refused, not ignored."""
    top = _Parser(prog="cf.py", add_help=False, allow_abbrev=False)
    sub = top.add_subparsers(dest="cmd", parser_class=_Parser, metavar="COMMAND")
    sub.required = True

    def cmd(name, *positional, **options):
        p = sub.add_parser(name, prog=f"cf.py {name}", allow_abbrev=False)
        for x in positional:
            p.add_argument(x)
        for flag, spec in options.items():
            p.add_argument("--" + flag.replace("_", "-"), **spec)
        return p
    opt, req, flag = {}, {"required": True}, {"action": "store_true"}
    cmd("version")
    cmd("route", engine={"default": "aurelio"}).add_argument("words", nargs="*")
    cmd("check-packet", "packet", original=opt)
    cmd("check-report", "packet", "report")
    cmd("check-verdict", "packet", "verdict")
    cmd("log", "runs", "event")
    cmd("start", "task", runs=req, criteria=req, max_attempts={"default": str(MAX_ATTEMPTS)})
    cmd("end", "task", "outcome", runs=req, registry=opt)
    cmd("packet", "draft", dir=req, task_id=req, planner={"default": "ran"}, engine={"default": "aurelio"})
    cmd("retry", "packet", "source", note={"default": ""})
    cmd("dispatch", "run_dir", role={"default": "verifier"})
    cmd("check", "run_dir", again=flag)
    cmd("mutate", "run_dir", repo={"default": "."}, base={"default": "HEAD"}, again=flag)
    cmd("next", "run_dir")
    cmd("classify", "run_dir", files={"nargs": "*", "default": []}, declare={"nargs": "*", "default": []})
    cmd("adhd", "run_dir", facts=req)
    cmd("preflight", "run_dir", registry=opt, memory_status=opt, repo_root={"default": "."})
    cmd("resolve", "run_dir", role=req, registry=opt, home=opt, agents=opt)
    cmd("model-evidence", "run_dir", role=req, attempt={"required": True, "type": int}, effective=req, source={"default": ""})
    cmd("save-json", "source", "dest")
    cmd("capability-report", "run_dir", attempt={"type": int})
    cmd("host-evidence", "run_dir", role=req, attempt={"type": int, "default": 0}, occurrence={"type": int, "default": 0},
        debug_log=req)
    cmd("capabilities", registry=opt, pin=flag)
    cmd("gen-agents", agents=opt, registry=opt, check=flag)
    cmd("doctor", agents=opt, config=opt, registry=opt, memory_status=opt, static=flag)
    cmd("metrics", "runs")
    cmd("lessons", runs=opt, dir=opt, out=opt, min_count={"type": int, "default": 2})
    return top


def _need_dir(path) -> list[str]:
    return [] if Path(path).is_dir() else [f"{path} is not a directory"]


def _cmd_version(a):
    print(cfcaps.plugin_version())
    return 0


def _cmd_route(a):
    print(json.dumps(route(" ".join(a.words), engine=a.engine)))
    return 0


def _cmd_check_packet(a):
    orig = _load(a.original) if a.original else None
    packet = _load(a.packet)
    errors = check_packet(packet, orig)
    if errors:
        return _fail(errors)
    chars = len(Path(a.packet).read_text(encoding="utf-8"))
    print(json.dumps({"valid": True, "packet_chars": chars, "warnings": packet_warnings(packet, chars)}))
    return 0


def _cmd_check_report(a):
    packet, report = _load(a.packet), _load(a.report)
    errors = check_report(packet, report)
    if errors:
        return _fail(errors)
    print(json.dumps({"valid": True, "warnings": report_warnings(packet, report)}))
    return 0


def _cmd_check_verdict(a):
    run_dir = Path(a.packet).parent
    n = max_attempts(_load(run_dir / "baseline.json")) if (run_dir / "baseline.json").is_file() else MAX_ATTEMPTS
    errors, nxt = check_verdict(_load(a.packet), _load(a.verdict), n)
    if errors:
        return _fail(errors)
    print(json.dumps({"valid": True, "next": nxt, "structural_only": True}))
    return 0


def _cmd_log(a):
    event = json.loads(a.event)
    if not isinstance(event, dict) or "task_id" not in event or "event" not in event:
        return _fail(["event needs task_id and event"])
    if event["event"] in CF_EVENTS or event.get("source") == "cf":
        return _fail([f"{event['event']} events are written only by cf.py (start, dispatch, save-json, end) and "
                      "carry \"source\": \"cf\"; log the Lead's own figures as a `usage` event: "
                      '{"task_id","event":"usage","role","attempt","model","effort","tokens","seconds","repo_scans"}'])
    if not _append_event(a.runs, event):
        print(json.dumps({"skipped": "duplicate event"}))
    return 0


def _cmd_start(a):
    runs, task = Path(a.runs), a.task
    if not TASK_ID.fullmatch(task):
        return _fail(["task id must match [A-Za-z0-9][A-Za-z0-9._-]{0,63}"])
    criteria = json.loads(Path(a.criteria).read_text(encoding="utf-8"))
    d = runs.parent / task
    ended = _ended(runs, task)
    if ended:  # the hooks and the dashboard read the task as closed: a restart would run unlogged (reviewer B, F6)
        return _fail([f"task {task} already ended ({ended}); start the new run under a new task id"])
    ignore = runs.parent / ".gitignore"
    if runs.parent.parent.name == ".councilflow" and not ignore.exists():  # never "*" in any other directory
        runs.parent.mkdir(parents=True, exist_ok=True)
        ignore.write_text("*\n", encoding="utf-8", newline="\n")
    if not re.fullmatch(r"[1-9]|10", str(a.max_attempts)):
        return _fail(["--max-attempts must be a whole number from 1 to 10"])
    base, created = write_baseline(d, task, criteria, int(a.max_attempts))
    snap = start_snapshot(Path.cwd())
    if created and snap:
        _write_json(d / "start-snapshot.json", snap)
        store_start_files(snap, d)
    warnings = []  # said up front, before any Worker is paid for (reviewer C, F5)
    if any(_has_cmd(c) for c in base["criteria"]) and snap is None:
        warnings.append("not a git repository: the mutation check cannot run here, so a command criterion can pass "
                        "only as a regression guard; `git init` and commit the current state first")
    elif any(_has_cmd(c) for c in base["criteria"]) and not snap.get("head"):
        warnings.append("no commit yet: the mutation check needs a base commit; commit the current state first")
    added = _append_event(runs, {"task_id": task, "event": "start", "criteria_sha256": base["criteria_sha256"],
                                 "max_attempts": max_attempts(base), "source": "cf"})
    print(json.dumps({"task_id": task, "dir": str(d), "runs": str(runs), "criteria_sha256": base["criteria_sha256"],
                      "commands": [{"id": c["id"], "command": c["command"]} for c in base["criteria"] if _has_cmd(c)],
                      "notice": START_NOTICE, **({"warnings": warnings} if warnings else {}),
                      **({} if added else {"skipped": "start already logged"})}))
    return 0


def _cmd_end(a):
    runs, outcome, task = Path(a.runs), a.outcome, a.task
    if outcome not in ("verified", "escalated", "abandoned"):
        return _fail(["outcome must be verified|escalated|abandoned"])
    if not TASK_ID.fullmatch(task):
        return _fail(["task id must match [A-Za-z0-9][A-Za-z0-9._-]{0,63}"])
    ended = _ended(runs, task)
    if ended and ended != outcome:
        return _fail([f"task {task} already ended ({ended}); a task ends once"])
    evidence = None
    if outcome == "verified":
        errors, evidence = verify_completion(runs.parent / task, runs, a.registry)
        if errors:
            return _fail(["refusing `end verified`: completion is derived from the run directory, not from a claim"] + errors)
    starts = [e["ts"] for e in _events(runs) if e.get("task_id") == task and e.get("event") == "start"] if runs.exists() else []
    event = {"task_id": task, "event": "end", "outcome": outcome, "regressions": [], "source": "cf"}
    if evidence:
        event["evidence"] = evidence
    out = {"task_id": task, "outcome": outcome, "warnings": []}
    if evidence:
        out.update({k: evidence[k] for k in ("verifier_dispatches", "rejected_verdicts", "mutation", "capability_summary")})
    if starts:
        event["seconds"] = out["seconds"] = round(time.time() - min(starts), 1)
    else:
        out["warnings"].append("no start event for this task; seconds omitted")
    if ended:
        out["skipped"] = "already ended with this outcome"
    elif not _append_event(runs, event):
        out["skipped"] = "duplicate event"
    if runs.exists():
        out["cost"] = cost(runs, task)
        out["warnings"] += out["cost"]["warnings"]
    print(json.dumps(out))
    return 0


def _cmd_packet(a):
    draft, run_dir = _load(a.draft), Path(a.dir)
    base = load_baseline(run_dir)
    if (run_dir / "report-a1.json").exists():
        return _fail(["attempt 1 already has a Worker report; a new packet-a1 would rewrite history"])
    gate = a.planner
    if gate not in ("ran", "skipped"):
        return _fail(["--planner must be ran or skipped"])
    packet, raised = build_packet(draft, a.task_id, a.engine)
    errors = check_packet(packet, baseline=base)
    if gate == "skipped" and not (all_commands(packet) and len(packet["files"]) <= 3):
        errors.append("the Planner may be skipped only when every criterion has a command and the packet names at most 3 files")
    if errors:
        df = Path(a.draft)
        if df.is_file() and df.resolve() == (run_dir / "draft.json").resolve():
            # a rejected draft is kept as evidence, never edited; a fresh Planner draft may then be saved in its place
            (run_dir / "rejected").mkdir(exist_ok=True)
            df.replace(run_dir / "rejected" / f"draft-{int(time.time() * 1000)}.json")
            errors.append("draft.json was moved to rejected/; re-dispatch the Planner with these errors, save its new draft and run packet again")
        return _fail(errors)
    run_dir.mkdir(parents=True, exist_ok=True)
    if isinstance(draft.get("adhd_result"), dict):
        _write_json(run_dir / "adhd-result.json", draft["adhd_result"])
    _write_json(run_dir / "planner-gate.json", {"schema": "cf-planner-gate-1", "task_id": base["task_id"], "skipped": gate == "skipped",
                                                 "rule": "skip only when every criterion has a command and files <= 3",
                                                 "all_commands": all_commands(packet), "files": len(packet["files"])})
    text = json.dumps(packet, indent=2, ensure_ascii=False) + "\n"
    (run_dir / "packet-a1.json").write_text(text, encoding="utf-8", newline="\n")
    (run_dir / "risks.json").write_text(json.dumps(draft.get("risks", []), indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({"packet": str(run_dir / "packet-a1.json"), "risks": str(run_dir / "risks.json"),
                      "worker": _tier(packet, "worker"), "verifier": _tier(packet, "verifier"), "packet_chars": len(text),
                      "warnings": packet_warnings(packet, len(text)), "questions": draft.get("questions", []),
                      "criteria_ids": [c["id"] for c in packet["criteria"]], "raised_to_floor": raised}))
    return 0


def _cmd_retry(a):
    pf, packet = Path(a.packet), _load(a.packet)
    d, second_path = pf.parent, Path(a.source)
    base = load_baseline(d)
    limit = max_attempts(base)
    errors = check_packet(packet, baseline=base)
    n = packet.get("attempt")
    if not errors and (pf.name != f"packet-a{n}.json" or n != _latest(d)):
        errors = ["retry must start from the latest packet-a<N>.json of the run directory"]
    if not errors:
        p = _paths(d, n)
        second = _load(second_path)
        if second_path.resolve() == p["report"].resolve():  # a blocked Worker report
            errors = check_report(packet, second)
            outgrown = _category_growth(d, n) + _worker_changed(d, n, bundle_too=False) + _worker_dispatches(d, n, first=n)
            if not errors and second["status"] != "blocked" and not outgrown:
                errors = ["report is not blocked; retry needs a failed attempt, a blocked report or a report "
                          "with no dispatched Worker of the right category"]
            blocker = second.get("blocker") if second.get("status") == "blocked" else (
                "the report has no dispatched Worker of the right category: " + "; ".join(outgrown))
            failure, nxt = [{"blocker": blocker}], "retry" if n < limit else "escalate"
        elif second_path.resolve() == p["check"].resolve():
            errors = ["a command check is not a retry source: the Verifier must confirm the failure first (cf.py next)"]
        elif second_path.resolve() == p["verdict"].resolve():  # a FAIL verdict from the recorded Verifier dispatch
            errors, nxt = check_independent_verdict(d, n, packet, second)
            failure = second.get("corrections")
            if nxt == "done":
                errors = ["verdict is PASS; nothing to retry"]
        else:
            errors = [f"retry source must be {p['report'].name} (blocked) or {p['verdict'].name} of attempt {n}"]
    if errors:
        return _fail(errors)
    if nxt == "escalate":
        print(json.dumps({"next": "escalate"}))
        return _fail([f"attempt {n} was the last of the {limit} attempts pinned at `cf.py start`; no retry: "
                      f"end the task with `cf.py end {packet['task_id']} escalated`"])
    new = copy.deepcopy(packet)
    new.update(attempt=packet["attempt"] + 1, prior_failure=failure)
    if a.note:
        new["decisions"] = list(new["decisions"]) + [a.note]
    errors = check_packet(new, original=packet, baseline=base)
    if errors:
        return _fail(errors)
    out = pf.with_name(f"packet-a{new['attempt']}.json")
    out.write_text(json.dumps(new, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({"packet": str(out), "attempt": new["attempt"], "worker": _tier(new, "worker"), "verifier": _tier(new, "verifier")}))
    return 0


def _cmd_dispatch(a):
    if a.role != "verifier":
        return role_dispatch(a.run_dir, a.role)
    rec, errors = issue_dispatch(a.run_dir)
    if errors:
        return _fail(errors)
    print(json.dumps({"dispatch_file": str(_paths(Path(a.run_dir), rec["attempt"])["dispatch"]), "attempt": rec["attempt"],
                      "nonce": rec["nonce"], **({"locked_outcome": rec["locked_outcome"]} if "locked_outcome" in rec else {}),
                      "instruction": "pass this nonce to the Verifier; it must echo it as `nonce` in its verdict"}))
    return 0


def _cmd_check(a):
    return run_check(a.run_dir, a.again)


def _cmd_mutate(a):
    return run_mutation(a.run_dir, a.repo, a.base, a.again)


def _cmd_next(a):
    print(json.dumps(next_action(a.run_dir)))
    return 0


def _cmd_classify(a):
    rec = classify_run(Path(a.run_dir), a.files, a.declare)
    print(json.dumps({k: rec[k] for k in ("categories", "components", "signals")}))
    return 0


def _cmd_adhd(a):
    rec = adhd_run(Path(a.run_dir), _load(a.facts))
    print(json.dumps({"trigger": rec["trigger"], "reason": rec["reason"]}))
    return 0


def _cmd_preflight(a):
    rec = preflight_run(Path(a.run_dir), a.registry, a.memory_status, a.repo_root)
    print(json.dumps({"ok": rec["ok"], "blocked_by": rec["blocked_by"],
                      "components": [{"id": r["id"], "applicable": r["applicable"], "ok": r.get("ok")} for r in rec["results"]]}))
    return 0 if rec["ok"] else 2


def _cmd_resolve(a):
    if a.role not in cfcaps.ROLES:
        return _fail([f"--role must be one of {cfcaps.ROLES}"])
    rec = resolve_run(Path(a.run_dir), a.role, a.registry, a.home, a.agents)
    print(json.dumps({"blocked": rec["blocked"], "blocked_by": rec["blocked_by"], "agent": rec["agent"],
                      "preload_manifest": rec["preload_manifest"],
                      "capabilities": [{"id": c["id"], "state": c["state"], "status": c["evidence"].get("status")} for c in rec["capabilities"]]}))
    return 2 if rec["blocked"] else 0


def _cmd_model_evidence(a):
    d = Path(a.run_dir)
    rec = record_model(d, a.role, a.attempt, a.effective, a.source, _load(_paths(d, a.attempt)["packet"]))
    print(json.dumps(rec))
    return 2 if rec["status"] == "mismatch" else 0


def _cmd_save_json(a):
    src, dest = Path(a.source), Path(a.dest)
    if dest.exists():
        return _fail([f"{dest} exists; role outputs are written once (an invalid verdict is replaced through `cf.py dispatch`)"])
    text = src.read_text(encoding="utf-8")
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < start:
        return _fail(["no JSON object in the source text"])
    raw = text[start:end + 1]
    # transcription repair only: a lone backslash before a non-escape character becomes a literal backslash
    fixed = re.sub(r'\\(["\\/bfnrtu]?)', lambda m: m.group(0) if m.group(1) else "\\\\", raw)
    data = json.loads(fixed)
    if not isinstance(data, dict):
        return _fail(["the JSON must be an object"])
    _write_json(dest, data)
    if (m := re.fullmatch(r"verdict-a(\d+)\.json", dest.name)):  # every saved verdict goes in the ledger, FAIL or not
        rec = _load_or_empty(dest.parent / f"dispatch-a{m.group(1)}.json")
        _ledger_append(dest.parent, {"attempt": int(m.group(1)), "sha256": file_sha(dest), "verdict": _claimed(dest),
                                     "dispatch_nonce_sha256": _sha(str(rec.get("nonce", "")).encode()),
                                     "ts": round(time.time(), 3)})
        _cf_event(dest.parent, {"event": "verdict", "attempt": int(m.group(1)), "verdict": _claimed(dest),
                                "sha256": file_sha(dest)})
    print(json.dumps({"saved": str(dest), "repaired_escapes": fixed != raw}))
    return 0


def _cmd_capability_report(a):
    print(json.dumps(capability_report(Path(a.run_dir), a.attempt), indent=2))
    return 0


def _cmd_host_evidence(a):
    rec = host_evidence(Path(a.run_dir), a.role, a.attempt, Path(a.debug_log).read_text(encoding="utf-8", errors="replace"),
                        a.occurrence or None)
    print(json.dumps({k: rec[k] for k in ("agent", "expected_preload", "preloaded_by_host", "missing", "unexpected", "effective_model", "preload_ok")}))
    return 0 if rec["preload_ok"] else 2


def _cmd_capabilities(a):
    reg = _registry(a.registry)
    home = cfcaps.claude_home()
    if a.pin:  # this machine's lock, never the plugin's registry (task 3.1)
        cfcaps.write_lock(reg, home)
        reg = _registry(reg["_path"])
    rows = capability_rows(reg, home)
    print(json.dumps({"registry_sha256": reg["_sha256"], "capabilities": rows}, indent=2))
    return 0 if all(r["state"] in READY for r in rows if r["mandatory"]) else 2


def _cmd_gen_agents(a):
    out_dir = Path(a.agents) if a.agents else cfcaps.AGENTS
    texts = cfcaps.render_all(_registry(a.registry))
    drift = [n for n, t in texts.items() if not (out_dir / n).is_file() or (out_dir / n).read_text(encoding="utf-8") != t]
    if a.check:
        print(json.dumps({"agents": len(texts), "drifted": drift}))
        return 2 if drift else 0
    out_dir.mkdir(parents=True, exist_ok=True)
    for n, t in texts.items():
        (out_dir / n).write_text(t, encoding="utf-8", newline="\n")
    print(json.dumps({"written": sorted(texts), "changed": drift}))
    return 0


def _cmd_doctor(a):
    kw = {k: Path(v) for k, v in (("agents_dir", a.agents), ("config_path", a.config)) if v}
    results = doctor(**kw, machine=not a.static, registry=a.registry, memory_status=a.memory_status)
    print(json.dumps(results, indent=2))
    return 0 if all(r["ok"] for r in results) else 2


def _cmd_metrics(a):
    print(json.dumps(metrics(a.runs), indent=2))
    return 0


def _cmd_lessons(a):
    if a.min_count < 1:
        return _fail(["usage: cf.py lessons [--runs RUNS.jsonl] [--dir RUNS_DIR] [--out FILE] [--min-count N>=1]"])
    root = Path(a.dir or (Path(a.runs).parent if a.runs else ".councilflow/v2"))
    text = json.dumps(lessons(a.runs or root / "runs.jsonl", root, a.min_count), indent=2, ensure_ascii=False) + "\n"
    if a.out:
        with open(a.out, "x", encoding="utf-8", newline="\n") as fh:  # never overwrites
            fh.write(text)
    sys.stdout.write(text)
    return 0


DIR_COMMANDS = ("dispatch", "check", "mutate", "next", "capability-report")  # RUNDIR must already exist


def main(argv=None) -> int:
    a = list(sys.argv[1:] if argv is None else argv)
    if not a or a[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    if "--max-attempts" in a[1:] and a[0] != "start":
        return _fail(["--max-attempts is pinned once, at `cf.py start`; every later command reads it from baseline.json"])
    try:
        args = _parser().parse_args(a)
        if args.cmd in DIR_COMMANDS and _need_dir(args.run_dir):
            return _fail(_need_dir(args.run_dir))
        return globals()["_cmd_" + args.cmd.replace("-", "_")](args)
    except (OSError, ValueError, KeyError, IndexError, json.JSONDecodeError) as exc:
        return _fail([str(exc)])


if __name__ == "__main__":
    raise SystemExit(main())
