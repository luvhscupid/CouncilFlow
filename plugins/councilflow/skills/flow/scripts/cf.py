"""CouncilFlow 2.1 helper: build packets, drive the run, check handoffs, log runs. Standard library only.

  cf.py start TASK_ID --runs RUNS.jsonl --criteria FILE   pin the criteria (baseline.json + hash in the log), create the run dir
  cf.py packet DRAFT --task-id ID --dir RUNDIR       Planner draft -> RUNDIR/packet-a1.json (+ risks.json)
  cf.py next RUNDIR [--max-attempts N]               read-only: the one next action for the Lead
  cf.py retry PACKET VERDICT_OR_REPORT [--cause C] [--note TEXT] [--context TEXT] [--replan DRAFT]
            [--writes-add PATH... --owner-authorized TEXT] [--max-attempts N]   write packet-a<N+1>.json by cause:
            implementation (FAIL default; one tier up when a criterion fails twice or regresses), missing_context,
            bad_packet, environment (own caps, no Worker attempt), out_of_scope (owner-authorized), wrong_criteria|unknown (ask owner)
  cf.py check RUNDIR                                 run every criterion `command`, write check-a<N>.json (a command check, NOT a verdict)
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
  cf.py model-evidence RUNDIR --role R --attempt N --agent-id ID | --transcript FILE   ... from the host's subagent transcript
                                                     (model, effort, tokens, seconds); the Verifier gate accepts only host evidence
  cf.py index RUNDIR begin --point P                 Codebase Memory freshness: capture repository state S1 (P = lead, worker-aN, verifier-aN)
  cf.py index RUNDIR end --point P --memory-status FILE | --unavailable REASON   state S2 + index_status: accept, retry once,
                                                     then record Grep/Read fallback (exit 2 = not decided yet: retry)
  cf.py telemetry RUNDIR [--runs RUNS.jsonl]         read-only: per-attempt tiers, model evidence, tokens, causes, outcomes
  cf.py gen-agents [--check]                         (re)generate every role/category agent file from the registry
  cf.py host-evidence RUNDIR --role R --attempt N --debug-log FILE [--occurrence K]   what the host's debug log says was preloaded and which model ran
  cf.py capability-report RUNDIR [--attempt N]       read-only: per role and capability, separate CONFIGURED / PRELOADED / OBSERVED / APPLIED evidence with its source
  cf.py save-json SRC DEST                          save a role's JSON answer verbatim (repairs lone backslashes only); never overwrites
  cf.py capabilities [--pin]                         show every registry capability's real state (--pin re-pins skill hashes)
  cf.py end TASK_ID OUTCOME --runs RUNS.jsonl        log the end; `verified` is refused unless the run directory proves completion
  cf.py doctor [--agents DIR] [--config FILE]        setup health check
  cf.py route "<planner route tags>"                 deterministic Worker floor for the tags (risk rules need a packet)
  cf.py check-packet PACKET [--original FIRST]       Lead -> Worker packet; retries keep criteria identical
  cf.py check-report PACKET REPORT                   Worker -> Verifier report
  cf.py check-verdict PACKET VERDICT [--max-attempts N]   Verifier -> Lead; prints next: done|retry|escalate
  cf.py log RUNS.jsonl '<event json>'                append one run event (exact duplicates are skipped)
  cf.py metrics RUNS.jsonl                           cost/time per verified result and pass rates
  cf.py lessons [--runs RUNS.jsonl] [--dir RUNS_DIR] [--out FILE] [--min-count N]   optional, read-only: recurring failure
                                                     signals across past runs with evidence paths; suggestions are hypotheses,
                                                     never applied (defaults .councilflow/v2/runs.jsonl, .councilflow/v2, 2)

Exit 0 = valid, 2 = invalid (errors on stderr as JSON). Checks are structural; they do not prove the work.
"""
from __future__ import annotations

import contextlib
import copy
import fnmatch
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

WORKER_TIERS = {("opus", "high"), ("opus", "medium"), ("sonnet", "high"), ("sonnet", "medium")}
TIER_RANK = {("sonnet", "medium"): 0, ("sonnet", "high"): 1, ("opus", "medium"): 2, ("opus", "high"): 3}
# Owner decision 2026-12-12: every Verifier dispatch runs on this tier, whatever the route or Planner says.
VERIFIER_TIER = {"model": "opus", "effort": "high"}
HOST_SOURCES = ("host_debug_log", "host_transcript")  # model evidence the host wrote, not the Lead's word
# Why an attempt failed decides the retry (Step 5). Only the Worker's own failures use up its attempts.
CAUSES = ("implementation", "missing_context", "bad_packet", "wrong_criteria", "environment", "out_of_scope", "unknown")
WORKER_CAUSES = ("implementation", "out_of_scope")
WORKER_ATTEMPTS = 3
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
BASES = ("observed", "inference", "missing", "contradictory", "unverified_claim")  # optional per-criterion evidence basis
NO_PASS_BASES = ("missing", "contradictory", "unverified_claim")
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


def _text(v) -> bool:
    return isinstance(v, str) and bool(v.strip())


def check_verdict(packet: dict, verdict: dict, max_attempts: int = 3) -> tuple[list[str], str]:
    """Structural check only: it cannot tell who wrote the verdict. See check_independent_verdict for the gate."""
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
    return [], "retry" if packet.get("attempt", 1) < max_attempts else "escalate"


def _opt(rest, name, *default):
    if name in rest:
        return rest[rest.index(name) + 1]
    if default:
        return default[0]
    raise ValueError(f"missing required option {name}")


def _multi(rest, name) -> list[str]:
    """Values after `name` up to the next --option."""
    if name not in rest:
        return []
    out = []
    for v in rest[rest.index(name) + 1:]:
        if v.startswith("--"):
            break
        out.append(v)
    return out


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
    if role == "verifier":  # fixed: route tags, NO_MATCH and the Planner can neither lower nor pick it
        return dict(VERIFIER_TIER)
    return {"model": packet["worker"]["model"], "effort": packet["worker"]["effort"]}


def build_packet(draft: dict, task_id: str, cwd=None) -> tuple[dict, bool]:
    """Draft -> Worker packet; a below-floor worker tier is always raised to the risk floor. Returns (packet, raised)."""
    packet = {f: draft[f] for f in PACKET_FIELDS if f in draft}
    writes = draft.get("writes") if _strings(draft.get("writes")) else []
    crit = draft.get("criteria") if isinstance(draft.get("criteria"), list) else []
    packet.update(task_id=task_id, attempt=1, route=route(str(draft.get("route_tags", "")), writes=writes, criteria=crit, cwd=cwd))
    w, floor, raised = packet.get("worker"), packet["route"]["worker_floor"], False
    if isinstance(w, dict) and (w.get("model"), w.get("effort")) in TIER_RANK:
        if TIER_RANK[(w["model"], w["effort"])] < TIER_RANK[(floor["model"], floor["effort"])]:
            packet["worker"] = dict(w, model=floor["model"], effort=floor["effort"])
            raised = True
    return packet, raised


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


def retry(pf: Path, src: Path, rest: list) -> tuple[dict, list[str]]:
    """Next packet for a failed, blocked or out-of-scope attempt, according to its cause. Returns ({"packet": ...}, [])
    for a new attempt, ({"next": "ask_owner" | "escalate", ...}, []) when the owner must decide, or ({}, errors)."""
    packet, d = _load(pf), pf.parent
    limit = int(_opt(rest, "--max-attempts", WORKER_ATTEMPTS))
    cause = _opt(rest, "--cause", None)
    if cause is not None and cause not in CAUSES:
        return {}, [f"--cause must be one of {', '.join(CAUSES)}"]
    base = load_baseline(d)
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
        if second["status"] == "blocked":
            kind = second.get("blocker_kind")
            cause = cause or (kind if kind in CAUSES and kind != "implementation" else "unknown")
            failure = [{"blocker": second.get("blocker"), "blocker_kind": kind}]
        elif cause == "out_of_scope":
            serr, outside = scope_errors(d, packet)
            if not outside:
                return {}, serr or ["nothing changed outside the declared writes; out_of_scope needs a scope violation"]
            failure = [{"scope_violation": outside}]
        else:
            return {}, ["report is not blocked; retry needs a FAIL verdict, a blocked report, or a scope violation (--cause out_of_scope)"]
    elif src.resolve() == p["check"].resolve():
        return {}, ["a command check is not a retry source: the Verifier must confirm the failure first (cf.py next)"]
    elif src.resolve() == p["verdict"].resolve():  # a FAIL verdict from the recorded Verifier dispatch
        errors, nxt = check_independent_verdict(d, n, packet, second, limit)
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
        return {"next": "escalate", "cause": cause, "reason": f"{limit} Worker attempts used"}, []
    if cause not in WORKER_CAUSES and counts.get(cause, 0) >= CAUSE_CAP:
        return {"next": "ask_owner", "cause": cause, "reason": f"{CAUSE_CAP} {cause} retries already; the owner decides"}, []
    note, auth, new = _opt(rest, "--note", ""), _opt(rest, "--owner-authorized", ""), copy.deepcopy(packet)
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
        ctx = _opt(rest, "--context", "")
        if not ctx.strip():
            return {}, ["missing_context needs --context TEXT: the context the Worker lacked"]
        new["context"] = f"{packet['context']}\n\nAdded for attempt {n + 1}: {ctx}"
        action = "context supplied"
    elif cause == "environment":
        if not note.strip():
            return {}, ["environment needs --note TEXT: what was repaired"]
        action = f"environment repaired: {note}"
    elif cause == "bad_packet":
        draft = _load(_opt(rest, "--replan", "")) if "--replan" in rest else None
        if not isinstance(draft, dict):
            return {}, ["bad_packet needs --replan DRAFT: a corrected Planner draft (criteria stay as pinned)"]
        new.update({f: draft[f] for f in ("objective", "context", "instructions", "files", "writes", "constraints",
                                          "expected_output", "tests", "decisions") if f in draft})
        if draft.get("route_tags"):
            new["route"] = dict(new.get("route") or {}, tags=[t for t in (" ".join(x.lower().split()) for x in str(draft["route_tags"]).split("|")) if t])
        action = "packet re-planned"
    else:  # out_of_scope: only an explicit owner decision widens the write set
        adds = [_norm(w) for w in _multi(rest, "--writes-add")]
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
def write_baseline(d: Path, task_id: str, criteria) -> tuple[dict, bool]:
    pinned = pin_criteria(criteria)
    base = {"schema": "cf-baseline-1", "task_id": task_id, "criteria": pinned,
            "criteria_sha256": _sha(canonical_criteria(pinned))}
    f = d / "baseline.json"
    if f.exists():
        if _load(f) != base:
            raise ValueError("baseline already pinned with different criteria; criteria are fixed for the task")
        return base, False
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
    return base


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
    ids = [x["id"] for x in packet["criteria"]]
    if not isinstance(rows, list) or [r.get("id") if isinstance(r, dict) else None for r in rows] != ids:
        errors.append("check result must list every criterion once, in packet order")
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


def check_independent_verdict(d: Path, n: int, packet: dict, verdict: dict, max_attempts: int = 3) -> tuple[list[str], str]:
    """check_verdict plus provenance: the verdict must answer this attempt's recorded Verifier dispatch.

    This proves the verdict is bound to the exact packet/report/check files and was produced by a holder of the
    dispatch nonce. It does not prove an independent model wrote it (the nonce is readable by anyone who can read
    the run directory); see docs/councilflow-2.0.md, Trust boundaries.
    """
    errors, nxt = check_verdict(packet, verdict, max_attempts)
    paths = _paths(d, n)
    needs_check = all_commands(packet)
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


# Tool caches that running tests or checks write next to the code; never source the Worker meant to change.
# shortcut: a Worker could in principle plant a stale __pycache__ entry; acceptable against mistakes, not against an
# adversarial Worker (see docs/technical/trust-model.md); narrow the list if that threat model changes.
CACHE_DIRS = {"__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache"}


def scope_changes(d: Path, cwd=".") -> tuple[list[str] | None, str | None, str | None]:
    """Paths changed since `cf.py start` (added, edited, deleted, either side of a rename), from git and the disk, never from
    the Worker's report. Files already dirty at start count only if their content changed again. Returns (paths, None, root),
    or (None, why, None) when the start snapshot or the repository state cannot vouch for the comparison: fail closed.
    Ignored paths are compared by name, and only sensitive ones (risk-rule paths: secrets, keys, .env, ...) count when
    new: caches such as __pycache__ appear on every test run. An edit inside an ignored path that existed at start, or a
    new non-sensitive ignored path, is not seen (hashing every ignored file, e.g. node_modules, is not affordable)."""
    st = repo_state(Path(cwd), ignored=True)
    if st is None:
        return None, "the repository state cannot be determined (no git repository or git failed)", None
    snap = _snapshot_for(d, st["root"])
    if snap is None:
        return None, ("start-snapshot.json is missing, malformed or for another repository root, so owner changes cannot be "
                      "told from the Worker's; `cf.py start` must run in the repository root before the Worker"), None
    committed = set()
    if snap.get("head") and snap["head"] != st["head"]:
        r = _git(Path(st["root"]), "diff", "--name-only", "--no-renames", "-z", snap["head"], "HEAD", "--")
        if r.returncode != 0:
            return None, f"cannot compare HEAD with the start commit {snap['head']}", None
        committed = {n for n in r.stdout.decode("utf-8", "replace").split("\0") if n}
    root = Path(st["root"])
    def disk(f):
        return file_sha(root / f) if (root / f).is_file() and not (root / f).is_symlink() else None
    changed = {f for f in committed | set(st["files"]) if f not in snap["files"]}
    changed |= {f for f, h in snap["files"].items() if disk(f) != h}
    try:
        rules = risk_rules(root)[1]
    except (OSError, ValueError, KeyError, TypeError) as exc:
        return None, f"the risk rules cannot be read to check new ignored files: {exc}", None
    changed |= {f.rstrip("/") for f in set(st["ignored"]) - set(snap["ignored"]) if sensitive(f.rstrip("/"), rules)}
    return sorted(f for f in changed if not CACHE_DIRS & set(f.split("/"))), None, st["root"]


def scope_errors(d: Path, packet: dict, cwd=".") -> tuple[list[str], list[str]]:
    """(errors, out-of-scope paths): every actual change must be a declared write; declared writes must stay inside."""
    changed, why, root = scope_changes(d, cwd)
    if changed is None:
        return [why], []
    root = Path(root)
    writes = {_norm(w) for w in packet.get("writes", [])}
    errors = [f"declared write {w!r} resolves outside the repository (symlink)" for w in sorted(writes)
              if not (root / w).resolve().is_relative_to(root.resolve())]
    outside = [f for f in changed if f not in writes]
    if outside:
        errors.append(f"changed outside the declared writes: {', '.join(outside)}")
    return errors, outside


def evaluate_attempt(d: Path, k: int, base: dict, max_attempts: int, latest: bool = False) -> dict:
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
        if latest:  # the tree now, against the start snapshot; never the Worker's word, never auto-reverted
            serr, outside = scope_errors(d, packet)
            if serr:
                return {"action": "scope_violation", "attempt": k, "paths": outside, "errors": serr,
                        "instruction": "stop and tell the owner; never revert anything yourself. The owner either restores "
                                       "these files, or authorizes adding them: cf.py retry ... --cause out_of_scope "
                                       "--writes-add PATH --owner-authorized TEXT"}
        fail_source = None
        if all_commands(packet):
            if not p["check"].exists():
                return {"action": "run_check", "attempt": k, "command": f"cf.py check {d}"}
            cur = p["check"]
            errors, result = validate_check(d, k, packet)
            if errors:
                return bad(p["check"], errors)
            # a failing check still goes to the Verifier: it confirms the failure is real and not a broken command
        if any_command(packet):
            if not p["mutation"].exists():
                return {"action": "run_mutation", "attempt": k, "command": f"cf.py mutate {d}"}
            cur = p["mutation"]
            errors = validate_mutation(d, k, packet)
            if errors:
                return bad(p["mutation"], errors)
        if fail_source is None:
            if not p["verdict"].exists():
                risks = d / "risks.json"
                return {"action": "dispatch_verifier", "attempt": k, "packet": str(p["packet"]), "report": str(p["report"]),
                        "risks": str(risks) if risks.exists() else None, "prepare": f"cf.py dispatch {d}",
                        "check": str(p["check"]) if all_commands(packet) else None,
                        "mutation": str(p["mutation"]) if any_command(packet) else None, **_tier(packet, "verifier")}
            cur = p["verdict"]
            errors, nxt = check_independent_verdict(d, k, packet, _load(p["verdict"]), max_attempts)
            if errors and len(_rejected(d, k, "verdict")) >= VERIFIER_REDISPATCHES:
                return {"action": "ask_owner", "attempt": k, "errors": errors,
                        "reason": f"{VERIFIER_REDISPATCHES} invalid Verifier verdicts already for attempt {k}; no more Verifier "
                                  "dispatches until the owner decides (the Worker tier is unchanged)"}
            if errors:
                return bad(p["verdict"], errors)
            if nxt == "done":
                return {"action": "done", "attempt": k}
            fail_source = p["verdict"]
        if worker_attempts(d, k) < max_attempts:
            return {"action": "retry", "packet": str(p["packet"]), "verdict": str(fail_source),
                    "command": f"cf.py retry {p['packet']} {fail_source} [--cause CAUSE]"}
        return {"action": "escalate", "attempt": k}
    except (OSError, ValueError) as exc:
        return bad(cur, [str(exc)])


def next_action(run_dir, max_attempts: int = 3) -> dict:
    """Read-only: derive the Lead's single next action from the files in run_dir."""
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
        act = evaluate_attempt(d, k, base, max_attempts)
        if act["action"] == "fix_invalid":
            return act
        if act["action"] not in ("retry", "blocked"):
            return {"action": "fix_invalid", "file": str(_paths(d, n)["packet"]),
                    "errors": [f"packet-a{n}.json exists but attempt {k} was never failed (state: {act['action']})"]}
    return evaluate_attempt(d, n, base, max_attempts, latest=True)


# ---- capability evidence: four separate states per role and capability, read from files that already exist
def _try(path) -> dict | None:
    try:
        return _load(path)
    except (OSError, ValueError):
        return None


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


def capability_report(d: Path, attempt: int | None = None) -> dict:
    """Read-only. CONFIGURED (resolved for the role), PRELOADED (in the agent's preload manifest), OBSERVED (host debug log
    bound to this attempt's dispatch; the router's packet record is only `declared`) and APPLIED (a capability_application
    entry of a verdict that passes check_independent_verdict) are recorded separately; none is inferred from another, and
    missing telemetry stays `unknown`. Writes nothing."""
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


def verify_completion(d: Path, runs: Path | None = None, max_attempts: int = 3, registry=None) -> tuple[list[str], dict]:
    """Everything `end verified` requires, derived from the run directory alone. Returns (errors, evidence)."""
    d = Path(d)
    try:
        load_baseline(d, runs)
    except (OSError, ValueError) as exc:
        return [str(exc)], {}
    act = next_action(d, max_attempts)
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
                "verifier_dispatches": len(_rejected(d, n, "dispatch")) + 1,
                "rejected_verdicts": [{"file": f.name, "verdict": _claimed(f)} for f in _rejected(d, n, "verdict")],
                "registry_sha256": _load(d / "preflight.json")["registry_sha256"],
                "route": {k: _load(p["packet"]).get("route", {}).get(k) for k in ("engine", "route", "floor_route")}}
    try:  # reporting only: absent host or application evidence is never an error
        evidence["capability_summary"] = capability_summary(capability_report(d, n))
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        evidence["capability_summary"] = {"error": str(exc)}
    return [], evidence


START_NOTICE = ("`cf.py check` and `cf.py mutate` run these commands through the shell with your privileges, the full "
                "environment and network access, unsandboxed; the host permission prompt shows only the cf.py call.")
EXEC_TIMEOUT = 120  # seconds per criterion command; read at call time so tests can patch it
# Substrings anywhere in the name, plus short words only as whole `_`/`-` separated parts (PAT not PATH, AUTH not AUTHOR,
# PASS not BYPASS). PWD is left out on purpose: on POSIX it is the working directory.
# TOKENS (MAX_TOKENS, a count) and *_SOCK (a socket path) are not secrets.
SECRET_NAME = re.compile(r"^(?!.*_SOCK$).*(?:TOKEN(?!S(?:$|[_-]))|SECRET|PASSWORD|PASSWD|CREDENTIAL|AUTHORIZATION|API[_-]?KEY|"
                         r"(?:ACCESS|PRIVATE|SIGNING|ENCRYPTION|MASTER|SERVICE[_-]?ACCOUNT)[_-]?KEY|"
                         r"DATABASE[_-]?URL|CONN(?:ECTION)?[_-]?STR(?:ING)?|(?:^|[_-])(?:PASS|PAT|AUTH|DSN)(?:$|[_-]))", re.I)
MIN_SECRET_LEN = 8  # shorter values would redact ordinary words
# NAME=value, as `env` or .env files print it; a quoted value runs to its closing quote (escapes and spaces included,
# bounded so an unterminated quote cannot make the scan quadratic), otherwise to the next space or quote
_ASSIGNMENT = re.compile(r"\b([A-Za-z_][A-Za-z0-9_-]*)(\s*=\s*)(?:([\"'])((?:\\.|(?!\3)[^\\\n]){0,1024})\3|([\"']?)([^\s\"']+))")
# scheme://user:password@host; a raw `/` cannot be in a password (RFC 3986 percent-encodes it), so host:port/path@x stays
_URL_USERINFO = re.compile(r"(\b[a-z][a-z0-9+.-]*://[^\s:/@]*:)([^\s@/]+)(@)", re.I)
_PROVIDER_TOKEN = re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_\w{20,}|glpat-[\w-]{20,}|xox[abprs]-[\w-]{10,}|"
                             r"AKIA[0-9A-Z]{16}|sk-[A-Za-z0-9_-]{20,})")


def _redact(text: str) -> str:
    """Defense in depth, not detection: hide secret-named environment values (exact values only, not encoded ones),
    values assigned to secret-named variables, URL passwords and a few well-known provider token shapes."""
    values = {v for k, v in os.environ.items() if SECRET_NAME.search(k) and len(v) >= MIN_SECRET_LEN}
    for v in sorted(values, key=len, reverse=True):
        text = text.replace(v, "[REDACTED]")
    def assignment(m):
        q, value = (m.group(3), m.group(4)) if m.group(3) else (m.group(5), m.group(6))
        if not SECRET_NAME.search(m.group(1)):  # cmd="export API_TOKEN=..." still hides the inner assignment
            return m.group(1) + m.group(2) + q + _ASSIGNMENT.sub(assignment, value) + q if m.group(3) else m.group(0)
        if value == "[REDACTED]":
            return m.group(0)
        return m.group(1) + m.group(2) + q + "[REDACTED]" + (q if m.group(3) else "")
    text = _ASSIGNMENT.sub(assignment, text)
    text = _URL_USERINFO.sub(r"\1[REDACTED]\3", text)
    return _PROVIDER_TOKEN.sub("[REDACTED]", text)


def _run_shell(command: str, cwd=None, timeout=None, env=None) -> tuple[int | None, str, bool]:
    """Run a criterion command through the shell, unsandboxed. Returns (exit code or None, stdout+stderr, timed_out).

    On timeout the shell's process group is killed (POSIX), or its process tree via taskkill /T (Windows); descendants that
    detach (setsid, re-parented or detached Windows processes) can survive. The call returns without waiting on stragglers.
    """
    timeout = EXEC_TIMEOUT if timeout is None else timeout
    kw = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt" else {"start_new_session": True}
    try:
        proc = subprocess.Popen(command, shell=True, cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                text=True, encoding="utf-8", errors="replace", **kw)
    except OSError as exc:
        return None, f"could not start the command: {exc}", False
    try:
        out, _ = proc.communicate(timeout=timeout)
        return proc.returncode, out or "", False
    except subprocess.TimeoutExpired as exc:
        partial = exc.output or ""
    if os.name == "nt":
        try:
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True, timeout=30)
        except (OSError, subprocess.TimeoutExpired):
            pass
        proc.kill()  # fallback when taskkill is missing or failed
    else:
        import signal
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    try:
        out, _ = proc.communicate(timeout=5)
        return None, out or "", True
    except subprocess.TimeoutExpired:
        # a detached process still holds the pipe; on Windows close() would block on communicate's reader thread
        if os.name != "nt":
            proc.stdout.close()
        return None, partial if isinstance(partial, str) else "", True


def run_check(run_dir) -> int:
    d = Path(run_dir)
    act = next_action(d)
    if act["action"] in ("dispatch_verifier", "run_mutation") and not all_commands(_load(_paths(d, act["attempt"])["packet"])):
        packet = _load(_paths(d, act["attempt"])["packet"])
        print(json.dumps({"needs_verifier": True, "criteria": [c["id"] for c in packet["criteria"] if not str(c.get("command", "")).strip()]}))
        return 0
    if act["action"] != "run_check":
        return _fail([f"cannot run the command check now: next action is {act['action']}"] + list(act.get("errors", [])))
    n = act["attempt"]
    p = _paths(d, n)
    packet = _load(p["packet"])
    results, corrections = [], []
    for c in packet["criteria"]:
        code, output, timed_out = _run_shell(c["command"], timeout=c.get("timeout"))
        code = -1 if code is None else code
        ok = code == 0 and not timed_out
        # redact the whole output before the tail cut so a cut cannot leave part of a secret behind
        tail = f"timeout after {c.get('timeout') or EXEC_TIMEOUT}s" if timed_out else _redact(output).strip()[-300:]
        evidence = tail if timed_out else f"exit {code}: {tail}"
        results.append({"id": c["id"], "command": c["command"], "exit": code, "result": "pass" if ok else "fail", "evidence": evidence})
        if not ok:
            corrections.append({"criterion": c["id"], "command": c["command"], "output": tail})
    out = {"schema": "cf-check-1", "task_id": packet["task_id"], "attempt": n, "kind": "command_check",
           "verified_by": "cf.py check", "independent": False, "result": "FAIL" if corrections else "PASS",
           "cwd": str(Path.cwd().resolve()), "criteria": results, "corrections": corrections,
           "packet_sha256": file_sha(p["packet"]), "report_sha256": file_sha(p["report"])}
    with open(p["check"], "x", encoding="utf-8", newline="\n") as fh:  # one command check per attempt, never overwritten
        fh.write(json.dumps(out, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps({"result": out["result"], "check_file": str(p["check"]), "independent": False,
                      "criteria": [{"id": r["id"], "result": r["result"]} for r in results]}))
    return 0


def _git(root: Path, *args) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True)


def repo_state(cwd: Path, ignored: bool = False) -> dict | None:
    """The repository's working state: canonical root, HEAD, and a sha256 (None if deleted) for every path that differs
    from HEAD: staged, unstaged, deleted and untracked non-ignored files of any type; a rename shows as a deletion plus an
    addition. Ignored files follow git's own exclude rules. None outside a git repository or when git fails.
    Submodule contents are not inspected (a submodule shows only as its gitlink path)."""
    try:
        top = _git(cwd, "rev-parse", "--show-toplevel")
        if top.returncode != 0:
            return None
        root = Path(top.stdout.decode("utf-8", "replace").strip()).resolve()
        head = _git(root, "rev-parse", "--verify", "--quiet", "HEAD^{commit}")
        head = head.stdout.decode().strip() if head.returncode == 0 else None
        runs = [_git(root, "diff", "--name-only", "--no-renames", "-z", "HEAD", "--"),
                _git(root, "diff", "--cached", "--name-only", "--no-renames", "-z", "HEAD", "--")] if head else \
            [_git(root, "ls-files", "--cached", "-z")]  # no commit yet: everything staged differs
        runs.append(_git(root, "ls-files", "--others", "--exclude-standard", "-z"))
        ign = _git(root, "ls-files", "--others", "--ignored", "--exclude-standard", "--directory", "-z") if ignored else None
    except OSError:
        return None
    if any(r.returncode != 0 for r in runs + ([ign] if ign else [])):
        return None
    names = {n for r in runs for n in r.stdout.decode("utf-8", "replace").split("\0") if n}
    files = {n: file_sha(root / n) if (root / n).is_file() and not (root / n).is_symlink() else None for n in sorted(names)}
    out = {"root": str(root), "head": head, "files": files}
    if ign is not None:
        out["ignored"] = sorted(n for n in ign.stdout.decode("utf-8", "replace").split("\0") if n)
    return out


def state_id(state: dict) -> str:
    """One hash for root + HEAD + every differing file's content; equal ids mean the same working state."""
    core = {"root": os.path.normcase(state["root"]), "head": state["head"], "files": state["files"]}
    return _sha(json.dumps(core, sort_keys=True, separators=(",", ":")).encode("utf-8"))


def start_snapshot(cwd: Path) -> dict | None:
    """The working tree as `cf.py start` found it, before any Worker ran (repo_state plus ignored paths by name, ignored
    directories collapsed). Every file not listed equals HEAD, so it costs nothing to record."""
    st = repo_state(cwd, ignored=True)
    return {"schema": "cf-start-snapshot-2", **st} if st else None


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


def _snapshot_for(d: Path, repo) -> dict | None:
    """start-snapshot.json when it describes this repository root, else None (another root's state proves nothing)."""
    snap = _try(d / "start-snapshot.json")
    ok = isinstance(snap, dict) and snap.get("schema") == "cf-start-snapshot-2" and isinstance(snap.get("files"), dict) \
        and isinstance(snap.get("ignored"), list) and all(isinstance(e, str) for e in snap["ignored"]) \
        and os.path.normcase(str(snap.get("root"))) == os.path.normcase(str(Path(repo).resolve()))
    return snap if ok else None


def mutation_probe(root: Path, base: str, changed: list, criteria: list[dict], snapshot: dict | None = None,
                   earlier: list = ()) -> dict:
    """Run each criterion command on a copy of root whose changed files are reverted to `base`.

    A command that still exits 0 there cannot tell the change apart from no change (`discriminates: false`). A row that
    could not show either (`discriminates: null`: a copy could not be prepared, the control run failed or timed out, the
    reverted run timed out, or the command names the repository's absolute path) carries `needs_guard: true`; both block a
    PASS without regression_guard. `invalid_report` means the Worker's changed_files cannot drive the probe.
    `snapshot` is the tree recorded by `cf.py start` (start_snapshot). A listed file unchanged since then is not the Worker's
    change (invalid_report). A listed file whose state at start already differed from base (staged, edited, untracked,
    ignored) is `doubtful`: deleting or reverting it must not be what makes a command fail (see _probe_copy). Without a
    snapshot every listed file absent from base is doubtful.
    `earlier` lists files from earlier attempts' reports: they are reverted too, and one that no longer qualifies is
    skipped instead of invalidating this attempt's report.
    This proves only that a command can fail, not that the Verifier judged the criterion correctly.
    """
    def unavailable(reason):
        return {"status": "unavailable", "reason": reason, "reverted": [], "criteria": []}

    def invalid(reason):
        return {"status": "invalid_report", "reason": reason, "reverted": [], "criteria": []}
    root = Path(root).resolve()
    try:
        if _git(root, "rev-parse", "--show-toplevel").returncode != 0:
            return unavailable(f"{root} is not inside a git repository")
    except OSError:
        return unavailable("git is not installed or not on PATH")
    if _git(root, "rev-parse", "--verify", "--quiet", f"{base}^{{commit}}").returncode != 0:
        # a typo, not an environment: nothing is written, so the Lead can rerun with the right --base
        return {"status": "invalid_base", "reason": f"base {base!r} is not a commit in this repository (pass --base REF)",
                "reverted": [], "criteria": []}
    errors = _changed_file_errors(changed)
    if errors:
        return invalid("; ".join(errors))
    in_base = _git(root, "ls-tree", "-r", "-z", "--full-tree", base).stdout.decode("utf-8", "replace").split("\0")
    staged = _git(root, "ls-files", "-s", "-z").stdout.decode("utf-8", "replace").split("\0")
    gitlinks = {e.split("\t", 1)[1] for e in in_base + staged if e.startswith("160000 ") and "\t" in e}
    base_names = {e.split("\t", 1)[1].casefold(): e.split("\t", 1)[1] for e in in_base if "\t" in e}
    snap_files = snapshot.get("files", {}) if snapshot else {}
    snap_fold = {n.casefold(): n for n in snap_files}
    old, doubtful = {}, set()
    def take(f):
        """Record f's base content in `old`, or return why it cannot be reverted."""
        t = root / f
        if not t.resolve().is_relative_to(root):  # through a symlinked directory or a symlink itself
            return f"changed file {f!r} resolves outside the repository through a symlink"
        if t.is_dir():
            return f"changed entry {f!r} is a directory; list the files the Worker changed"
        if os.path.lexists(t) and not _exact_name(root, f):  # CALC.PY or calc.py. would alias calc.py on Windows/macOS
            return (f"changed file {f!r} does not match the name on disk exactly (letter case, trailing dot or space); "
                           "list each file under its real name")
        if any(f == g or f.startswith(g + "/") for g in gitlinks):
            return f"changed file {f!r} is inside a git submodule; the mutation check reverts only this repository's files"
        r = _git(root, "cat-file", "--filters", f"{base}:./{f}")  # checkout filters, so CRLF checkouts compare equal
        old[f] = r.stdout if r.returncode == 0 else None  # None: the file does not exist in base
        if old[f] is None and base_names.get(f.casefold(), f) != f:
            return (f"changed file {f!r} differs only in letter case from {base_names[f.casefold()]!r} in {base}; a case "
                           "rename would read as a new file, so list the real change")
        now = file_sha(t) if t.is_file() else None
        if (t.read_bytes() if t.is_file() else None) == old[f]:
            return (f"changed file {f!r} does not differ from {base}: it was not changed, does not exist, or the change "
                           "is already committed (then rerun with --base <commit before the change>)")
        base_sha = _sha(old[f]) if old[f] is not None else None
        if snapshot is None:
            if old[f] is None:
                doubtful.add(f)
            return None
        at_start = snap_fold.get(f.casefold())  # a case rename of a pre-existing file is still that file
        if at_start is not None:
            start_sha = snap_files[at_start]
        elif snapshot.get("head"):  # not listed: the file was exactly as in the start HEAD (or absent from it)
            h = _git(root, "cat-file", "--filters", f"{snapshot['head']}:./{f}")
            start_sha = _sha(h.stdout) if h.returncode == 0 else None
        else:
            start_sha = None
        if start_sha == now:  # also a file already deleted (or absent) at start that is still gone
            return (f"changed file {f!r} is unchanged since `cf.py start`, so it is not the Worker's change "
                           f"(if the change was committed before the run started, rerun with --base)")
        if start_sha != base_sha or any(f == e.rstrip("/") or f.startswith(e.rstrip("/") + "/") for e in snapshot["ignored"]):
            doubtful.add(f)  # staged, edited, untracked, ignored or committed differently before the Worker ran
        return None

    own = list(dict.fromkeys(_norm(x) for x in changed))
    for f in own + [e for e in dict.fromkeys(_norm(x) for x in earlier) if e not in own]:
        why = take(f)
        if why:
            old.pop(f, None)
            doubtful.discard(f)
            if f in own:
                return invalid(why)
    try:
        res = _probe_copy(root, old, criteria, doubtful)
    except Exception as exc:  # an ordinary failure is recorded, never counted as a probe that ran; it still needs a guard
        return {"status": "error", "reason": f"{type(exc).__name__}: {exc}", "reverted": [], "criteria": []}
    res["unreported_changes"] = _unreported(root, base, old)
    return res


def _changed_file_errors(files) -> list[str]:
    """Shape rules for a Worker's changed_files when a mutation check depends on them (no filesystem access)."""
    if not isinstance(files, list) or not files:
        return ["changed_files is empty: the mutation check reverts exactly the files the Worker lists"]
    errors, seen = [], set()
    for x in files:
        if not isinstance(x, str) or not x.strip() or x != x.strip() or "\x00" in x:
            errors.append(f"changed file {x!r} must be a non-empty path without surrounding whitespace")
            continue
        f = _norm(x)
        if f.startswith("/") or ":" in f or PureWindowsPath(x).drive:
            errors.append(f"changed file {x!r} must be relative to the repository root (no drive or leading slash)")
        elif any(part in ("", ".", "..") for part in f.split("/")):
            errors.append(f"changed file {x!r} must be a plain path inside the repository (no '..', '.', empty part or trailing slash; list files, not a directory)")
        elif f in seen:
            errors.append(f"changed file {x!r} is listed twice")
        seen.add(f)
    return errors


def _exact_name(root: Path, f: str) -> bool:
    """Every part of f appears byte-for-byte in its parent's listing (case-insensitive file systems resolve aliases)."""
    p = root
    for part in f.split("/"):
        try:
            if part not in os.listdir(p):
                return False
        except OSError:
            return False
        p = p / part
    return True


def _unreported(root: Path, base: str, old: dict) -> list[str]:
    """Files that differ from base but are not in the report: shown to the Verifier, never fatal (the tree may hold the
    user's own unrelated edits). Omitting a changed file only keeps it unreverted, which cannot help a command discriminate."""
    tracked = _git(root, "diff", "--name-only", "--relative", "-z", base, "--")
    untracked = _git(root, "ls-files", "--others", "--exclude-standard", "-z")
    names = {n for r in (tracked, untracked) if r.returncode == 0
             for n in r.stdout.decode("utf-8", "replace").split("\0") if n}
    return sorted(names - set(old))[:50]


GIT_LOCATORS = ("GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE", "GIT_OBJECT_DIRECTORY",
                "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_NAMESPACE", "GIT_DISCOVERY_ACROSS_FILESYSTEM")


def _copy_env(tmp: Path) -> dict:
    """The environment for a command in a probe copy: git may neither be pointed at another repository nor climb out of tmp."""
    env = {k: v for k, v in os.environ.items() if k.upper() not in GIT_LOCATORS}
    env["GIT_CEILING_DIRECTORIES"] = str(tmp)  # the copy is tmp/repo; git stops before entering tmp
    return env


def _revert(work: Path, old: dict) -> None:
    for f, content in old.items():
        t = work / f
        if not t.parent.resolve().is_relative_to(work.resolve()):  # a symlinked directory must not lead outside the copy
            raise ValueError(f"changed file {f!r} resolves outside the copy through a symlink")
        if t.is_symlink():
            t.unlink()
        if content is None:
            if t.is_file():
                t.unlink()
        else:
            t.parent.mkdir(parents=True, exist_ok=True)
            t.write_bytes(content)


def _fresh_run(root: Path, command: str, old: dict | None, timeout: int | None = None) -> dict:
    """One command in its own fresh copy of root (reverted to `old` when given), so no run sees another run's files."""
    tmp = Path(tempfile.mkdtemp(prefix="cf-mutation-")).resolve()
    work = tmp / "repo"
    out = {"exit": None, "timed_out": False, "setup_error": None, "output": ""}
    try:
        # shortcut: copies the whole working tree (minus .git, .councilflow and __pycache__) twice per command; slow on
        # huge repos. Upgrade to a `git worktree` plus an overlay of untracked files if that becomes a problem.
        shutil.copytree(root, work, symlinks=True, ignore=shutil.ignore_patterns(".git", ".councilflow", "__pycache__"))
        if old is not None:
            _revert(work, old)
    except Exception as exc:
        out["setup_error"] = f"{type(exc).__name__}: {exc}"
    else:
        out["exit"], out["output"], out["timed_out"] = _run_shell(command, cwd=work, timeout=timeout, env=_copy_env(tmp))
    shutil.rmtree(tmp, ignore_errors=True)
    out["leftover"] = str(tmp) if tmp.exists() else None  # e.g. a file a killed process still holds open on Windows
    return out


def _probe_copy(root: Path, old: dict, criteria: list[dict], doubtful: set) -> dict:
    """Per command: a control run on a fresh unreverted copy, then a run on a fresh reverted copy. Only control 0 plus a
    reverted exit code is conclusive; every other row is inconclusive and needs a regression guard."""
    def canon(s):  # one separator, no doubled or `/./` segments, case-folded on Windows
        s = re.sub(r"/(?:\./)+", "/", re.sub(r"/+", "/", s.replace("\\", "/")))
        return s.lower() if os.name == "nt" else s
    own_path = canon(root.as_posix())
    # `doubtful`: files whose pre-Worker state already differed from base; reverting them must not be what makes a command fail
    kept_revert = {f: c for f, c in old.items() if f not in doubtful}
    rows, leftovers = [], []
    for c in criteria:
        row = {"id": c["id"], "command": c["command"], "control_exit": None, "baseline_exit": None, "discriminates": None}
        # advisory, not containment: other spellings (env vars, `..`, short names) and other absolute paths still reach out
        if own_path in canon(c["command"]):
            row["reason"] = "not run: the command contains the repository's absolute path, so it would act on the real tree"
        else:
            ctl = _fresh_run(root, c["command"], None, c.get("timeout"))
            leftovers.append(ctl["leftover"])
            row["control_exit"] = ctl["exit"]
            if ctl["setup_error"]:
                row["reason"] = f"inconclusive: the control copy could not be prepared ({ctl['setup_error']})"
            elif ctl["timed_out"]:
                row["reason"] = "inconclusive: the control run on the unreverted copy timed out"
            elif ctl["exit"] is None:
                row["reason"] = "inconclusive: the control run could not start"
            elif ctl["exit"] != 0:
                tail = _redact(ctl["output"]).strip()[-200:]
                row["reason"] = f"inconclusive: the control run on the unreverted copy exited {ctl['exit']}, not 0" + (f": {tail}" if tail else "")
            else:
                rev = _fresh_run(root, c["command"], old, c.get("timeout"))
                leftovers.append(rev["leftover"])
                row["baseline_exit"] = rev["exit"]
                if rev["setup_error"]:
                    row["reason"] = f"inconclusive: the reverted copy could not be prepared ({rev['setup_error']})"
                elif rev["exit"] is None:  # a hang is not evidence that the command fails, but it cannot show the change
                    row["reason"] = "inconclusive: the run with the change reverted " + ("timed out" if rev["timed_out"] else "could not start")
                elif rev["exit"] != 0 and doubtful:
                    # the change discriminates only if the revert still fails with the doubtful files left in place
                    kept = _fresh_run(root, c["command"], kept_revert, c.get("timeout")) if kept_revert else ctl
                    leftovers.append(kept.get("leftover") if kept is not ctl else None)
                    row["new_files_kept_exit"] = None if kept["setup_error"] else kept["exit"]
                    if isinstance(row["new_files_kept_exit"], int) and row["new_files_kept_exit"] != 0:
                        row["discriminates"] = True
                    else:
                        row["reason"] = ("inconclusive: the command fails only when these files are reverted or deleted: "
                                         f"{', '.join(sorted(doubtful))}; they already differed from the base when `cf.py start` "
                                         "ran (or no start-snapshot.json for this repository shows otherwise)")
                else:
                    row["discriminates"] = rev["exit"] != 0
        if row["discriminates"] is None:
            row["reason"] += "; a PASS needs regression_guard"
            row["needs_guard"] = True
        rows.append(row)
    out = {"status": "ran", "reason": "", "reverted": list(old), "criteria": rows}
    if any(leftovers):
        out["cleanup_leftovers"] = [x for x in leftovers if x]  # recorded, not hidden; the results above do not depend on them
    return out


def run_mutation(run_dir, repo=".", base="HEAD") -> int:
    d = Path(run_dir)
    act = next_action(d)
    if act["action"] != "run_mutation":
        return _fail([f"cannot run the mutation check now: next action is {act['action']}"] + list(act.get("errors", [])))
    n = act["attempt"]
    p = _paths(d, n)
    packet, report = _load(p["packet"]), _load(p["report"])
    res = mutation_probe(Path(repo), base, report["changed_files"], [c for c in packet["criteria"] if _has_cmd(c)],
                         _snapshot_for(d, repo), _reported_files(d, n - 1))
    if res["status"] == "invalid_report":  # nothing is written: the report must be fixed, so a later probe sees the new one
        return _fail([f"{p['report'].name}: changed_files cannot drive the mutation check: {res['reason']}",
                      "have the Worker report exactly the files it changed, then rerun `cf.py mutate`"])
    if res["status"] == "invalid_base":
        return _fail([res["reason"]])
    out = {"schema": "cf-mutation-1", "task_id": packet["task_id"], "attempt": n, **res, "base": base,
           "packet_sha256": file_sha(p["packet"]), "report_sha256": file_sha(p["report"])}
    with open(p["mutation"], "x", encoding="utf-8", newline="\n") as fh:  # one mutation check per attempt, never overwritten
        fh.write(json.dumps(out, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps({"status": out["status"], "reason": out["reason"], "mutation_file": str(p["mutation"]),
                      "summary": mutation_summary(out, None, packet), "unreported_changes": out.get("unreported_changes", []),
                      "criteria": [{"id": r["id"], "discriminates": r["discriminates"], "needs_guard": bool(r.get("needs_guard"))}
                                   for r in out["criteria"]]}))
    return 0


def _reported_files(d: Path, last: int) -> list[str]:
    """Plain repo-relative paths from the Worker reports of attempts 1..last."""
    out = []
    for k in range(1, last + 1):
        files = _load_or_empty(_paths(d, k)["report"]).get("changed_files")
        out += [_norm(f) for f in files if not _changed_file_errors([f])] if isinstance(files, list) else []
    return list(dict.fromkeys(out))


def _tree_hashes(root, names) -> dict:
    return {f: file_sha(Path(root) / f) if (Path(root) / f).is_file() else None for f in names}


def _load_or_empty(path) -> dict:
    try:
        data = _load(path)
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _claimed(path):
    """The `verdict` value a role file claims, or None; never raises (an unparseable file claims nothing)."""
    v = _load_or_empty(path).get("verdict")
    return v if isinstance(v, str) else None


def _rejected(d: Path, n: int, kind: str) -> list[Path]:
    return sorted(Path(d).glob(f"rejected/{kind}-a{n}-*.json"))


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


def issue_dispatch(run_dir, max_attempts: int = 3) -> tuple[dict | None, list[str]]:
    d = Path(run_dir)
    act = next_action(d, max_attempts)
    n = _latest(d)
    claimed = None
    if act["action"] == "fix_invalid" and n and act.get("file") == str(_paths(d, n)["verdict"]):
        # an invalid verdict is kept as evidence and re-dispatched; a valid FAIL or PASS can never be re-rolled
        claimed = _claimed(_paths(d, n)["verdict"])
        _set_aside(d, _paths(d, n)["verdict"], "verdict", n)
        act = next_action(d, max_attempts)
    if act["action"] != "dispatch_verifier":
        return None, [f"cannot record a Verifier dispatch now: next action is {act['action']}"] + list(act.get("errors", []))
    n = act["attempt"]
    p = _paths(d, n)
    packet = _load(p["packet"])
    # a superseded record is kept under rejected/ so the number of Verifier dispatches stays visible
    old = _load_or_empty(p["dispatch"])
    if p["dispatch"].exists():
        _set_aside(d, p["dispatch"], "dispatch", n)
    rec = {"schema": "cf-dispatch-1", "task_id": packet["task_id"], "attempt": n, "role": "verifier",
           "nonce": secrets.token_hex(16), "packet_sha256": file_sha(p["packet"]), "report_sha256": file_sha(p["report"]),
           "check_sha256": file_sha(p["check"]) if all_commands(packet) and p["check"].is_file() else None,
           "mutation_sha256": file_sha(p["mutation"]) if any_command(packet) and p["mutation"].is_file() else None,
           "issued_ts": round(time.time(), 3)}
    rec["root"] = str((_try(d / "start-snapshot.json") or {}).get("root") or Path.cwd().resolve())
    rec["files_sha256"] = _tree_hashes(rec["root"], _reported_files(d, n))
    if claimed == "FAIL" or old.get("locked_outcome") == "FAIL" or any(_claimed(f) == "FAIL" for f in _rejected(d, n, "verdict")):
        rec["locked_outcome"] = "FAIL"
    with open(p["dispatch"], "x", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(rec, indent=2) + "\n")
    return rec, []


# ---- Stage 3: classification, preflight, bundles, evidence (rules live in cfcaps and capabilities.json)
def _write_json(path: Path, data) -> None:
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


def _registry(path=None) -> dict:
    return cfcaps.load_registry(path)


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


def stage3_errors(d: Path, n: int, packet: dict, verdict: dict, registry=None) -> list[str]:
    """Completion requires the capability evidence too. Planner skipping removes the Planner bundle, nothing else."""
    errors = []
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
            elif e.get("event") == "dispatch" and _key(e) not in seen:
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
            print(json.dumps({"valid": True, "next": nxt, "structural_only": True}))
            return 0
        if cmd == "log":
            event = json.loads(rest[1])
            if not isinstance(event, dict) or "task_id" not in event or "event" not in event:
                return _fail(["event needs task_id and event"])
            if event["event"] in ("start", "end"):
                return _fail(["start and end events are written only by `cf.py start` and `cf.py end`"])
            if not _append_event(rest[0], event):
                print(json.dumps({"skipped": "duplicate event"}))
            return 0
        if cmd == "start":
            runs, task = Path(_opt(rest, "--runs")), rest[0]
            if not TASK_ID.fullmatch(task):
                return _fail(["task id must match [A-Za-z0-9][A-Za-z0-9._-]{0,63}"])
            criteria = json.loads(Path(_opt(rest, "--criteria")).read_text(encoding="utf-8"))
            d = runs.parent / task
            ignore = runs.parent / ".gitignore"
            if runs.parent.parent.name == ".councilflow" and not ignore.exists():  # never "*" in any other directory
                runs.parent.mkdir(parents=True, exist_ok=True)
                ignore.write_text("*\n", encoding="utf-8", newline="\n")
            base, created = write_baseline(d, task, criteria)
            if created and (snap := start_snapshot(Path.cwd())):
                _write_json(d / "start-snapshot.json", snap)
            added = _append_event(runs, {"task_id": task, "event": "start", "criteria_sha256": base["criteria_sha256"]})
            print(json.dumps({"task_id": task, "dir": str(d), "runs": str(runs), "criteria_sha256": base["criteria_sha256"],
                              "commands": [{"id": c["id"], "command": c["command"]} for c in base["criteria"] if _has_cmd(c)],
                              "notice": START_NOTICE, **({} if added else {"skipped": "start already logged"})}))
            return 0
        if cmd == "end":
            runs, outcome = Path(_opt(rest, "--runs")), rest[1]
            if outcome not in ("verified", "escalated", "abandoned"):
                return _fail(["outcome must be verified|escalated|abandoned"])
            if not TASK_ID.fullmatch(rest[0]):
                return _fail(["task id must match [A-Za-z0-9][A-Za-z0-9._-]{0,63}"])
            evidence = None
            if outcome == "verified":
                errors, evidence = verify_completion(runs.parent / rest[0], runs, int(_opt(rest, "--max-attempts", 3)),
                                                     _opt(rest, "--registry", None))
                if errors:
                    return _fail(["refusing `end verified`: completion is derived from the run directory, not from a claim"] + errors)
            starts = [e["ts"] for e in _events(runs) if e.get("task_id") == rest[0] and e.get("event") == "start"] if runs.exists() else []
            event = {"task_id": rest[0], "event": "end", "outcome": outcome, "regressions": []}
            if evidence:
                event["evidence"] = evidence
            out = {"task_id": rest[0], "outcome": outcome, "warnings": []}
            if evidence:
                out.update({k: evidence[k] for k in ("verifier_dispatches", "rejected_verdicts", "mutation", "capability_summary")})
            if (runs.parent / rest[0]).is_dir():  # per-attempt measurement record; unknown values stay "unknown"
                with contextlib.suppress(OSError, ValueError, KeyError, TypeError, AttributeError):
                    event["telemetry"] = dict(telemetry(runs.parent / rest[0], runs), final_outcome=outcome)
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
            base = load_baseline(run_dir)
            if (run_dir / "report-a1.json").exists():
                return _fail(["attempt 1 already has a Worker report; a new packet-a1 would rewrite history"])
            gate = _opt(rest, "--planner", "ran")
            if gate not in ("ran", "skipped"):
                return _fail(["--planner must be ran or skipped"])
            packet, raised = build_packet(draft, _opt(rest, "--task-id"))
            errors = check_packet(packet, baseline=base)
            if gate == "skipped" and not (all_commands(packet) and len(packet["files"]) <= 3):
                errors.append("the Planner may be skipped only when every criterion has a command and the packet names at most 3 files")
            if errors:
                df = Path(rest[0])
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
            run_dir.mkdir(parents=True, exist_ok=True)
            (run_dir / "packet-a1.json").write_text(text, encoding="utf-8", newline="\n")
            (run_dir / "risks.json").write_text(json.dumps(draft.get("risks", []), indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
            print(json.dumps({"packet": str(run_dir / "packet-a1.json"), "risks": str(run_dir / "risks.json"),
                              "worker": _tier(packet, "worker"), "verifier": _tier(packet, "verifier"), "packet_chars": len(text),
                              "warnings": packet_warnings(packet, len(text)), "questions": draft.get("questions", []),
                              "criteria_ids": [c["id"] for c in packet["criteria"]], "raised_to_floor": raised}))
            return 0
        if cmd == "retry":
            out, errors = retry(Path(rest[0]), Path(rest[1]), rest)
            if errors:
                return _fail(errors)
            print(json.dumps(out))
            return 0 if "packet" in out else 2
        if cmd == "dispatch":
            if not Path(rest[0]).is_dir():
                return _fail([f"{rest[0]} is not a directory"])
            rec, errors = issue_dispatch(rest[0], int(_opt(rest, "--max-attempts", 3)))
            if errors:
                return _fail(errors)
            print(json.dumps({"dispatch_file": str(_paths(Path(rest[0]), rec["attempt"])["dispatch"]), "attempt": rec["attempt"],
                              "nonce": rec["nonce"], **({"locked_outcome": rec["locked_outcome"]} if "locked_outcome" in rec else {}),
                              "instruction": "pass this nonce to the Verifier; it must echo it as `nonce` in its verdict"}))
            return 0
        if cmd == "check":
            if not Path(rest[0]).is_dir():
                return _fail([f"{rest[0]} is not a directory"])
            return run_check(rest[0])
        if cmd == "mutate":
            if not Path(rest[0]).is_dir():
                return _fail([f"{rest[0]} is not a directory"])
            return run_mutation(rest[0], _opt(rest, "--repo", "."), _opt(rest, "--base", "HEAD"))
        if cmd == "next":
            if not Path(rest[0]).is_dir():
                return _fail([f"{rest[0]} is not a directory"])
            print(json.dumps(next_action(rest[0], int(_opt(rest, "--max-attempts", 3)))))
            return 0
        if cmd == "classify":
            rec = classify_run(Path(rest[0]), _multi(rest, "--files"), _multi(rest, "--declare"))
            print(json.dumps({k: rec[k] for k in ("categories", "components", "signals")}))
            return 0
        if cmd == "adhd":
            rec = adhd_run(Path(rest[0]), _load(_opt(rest, "--facts")))
            print(json.dumps({"trigger": rec["trigger"], "reason": rec["reason"]}))
            return 0
        if cmd == "preflight":
            rec = preflight_run(Path(rest[0]), _opt(rest, "--registry", None), _opt(rest, "--memory-status", None), _opt(rest, "--repo-root", "."))
            print(json.dumps({"ok": rec["ok"], "blocked_by": rec["blocked_by"],
                              "components": [{"id": r["id"], "applicable": r["applicable"], "ok": r.get("ok")} for r in rec["results"]]}))
            return 0 if rec["ok"] else 2
        if cmd == "resolve":
            role = _opt(rest, "--role")
            if role not in cfcaps.ROLES:
                return _fail([f"--role must be one of {cfcaps.ROLES}"])
            rec = resolve_run(Path(rest[0]), role, _opt(rest, "--registry", None), _opt(rest, "--home", None), _opt(rest, "--agents", None))
            print(json.dumps({"blocked": rec["blocked"], "blocked_by": rec["blocked_by"], "agent": rec["agent"],
                              "preload_manifest": rec["preload_manifest"],
                              "capabilities": [{"id": c["id"], "state": c["state"], "status": c["evidence"].get("status")} for c in rec["capabilities"]]}))
            return 2 if rec["blocked"] else 0
        if cmd == "model-evidence":
            d, role, attempt = Path(rest[0]), _opt(rest, "--role"), int(_opt(rest, "--attempt"))
            if "--agent-id" in rest or "--transcript" in rest:
                tr = Path(_opt(rest, "--transcript")) if "--transcript" in rest else \
                    find_transcript(_opt(rest, "--agent-id"), _opt(rest, "--home", None))
                rec = transcript_evidence(d, role, attempt, tr)
            else:
                rec = record_model(d, role, attempt, _opt(rest, "--effective"), _opt(rest, "--source", ""), _load(_paths(d, attempt)["packet"]))
            print(json.dumps(rec))
            return 2 if rec["status"] == "mismatch" else 0
        if cmd == "save-json":
            src, dest = Path(rest[0]), Path(rest[1])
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
            print(json.dumps({"saved": str(dest), "repaired_escapes": fixed != raw}))
            return 0
        if cmd == "capability-report":
            if not Path(rest[0]).is_dir():
                return _fail([f"{rest[0]} is not a directory"])
            att = _opt(rest, "--attempt", None)
            print(json.dumps(capability_report(Path(rest[0]), None if att is None else int(att)), indent=2))
            return 0
        if cmd == "host-evidence":
            d, role, attempt = Path(rest[0]), _opt(rest, "--role"), int(_opt(rest, "--attempt", 0))
            occ = int(_opt(rest, "--occurrence", 0)) or None
            rec = host_evidence(d, role, attempt, Path(_opt(rest, "--debug-log")).read_text(encoding="utf-8", errors="replace"), occ)
            print(json.dumps({k: rec[k] for k in ("agent", "expected_preload", "preloaded_by_host", "missing", "unexpected", "effective_model", "preload_ok")}))
            return 0 if rec["preload_ok"] else 2
        if cmd == "capabilities":
            reg = _registry(_opt(rest, "--registry", None))
            home = cfcaps.claude_home()
            if "--pin" in rest:
                data = json.loads(Path(reg["_path"]).read_text(encoding="utf-8"))
                for c in data["capabilities"]:
                    if c.get("kind") == "skill" and c["status"] == "resolved":
                        loc = cfcaps.locate_skill(c["location"], home)
                        if loc and loc.is_file():
                            c["pinned_sha256"] = cfcaps.skill_sha(loc.read_bytes())
                _write_json(Path(reg["_path"]), data)
                reg = _registry(reg["_path"])
            rows = []
            for c in reg["capabilities"]:
                if c.get("kind") == "skill":
                    r = cfcaps.check_skill(c, home)
                    rows.append({"id": c["id"], "state": r["state"], "mandatory": c["mandatory"], "errors": r["errors"]})
                else:
                    rows.append({"id": c["id"], "state": c["status"], "mandatory": c["mandatory"], "kind": c.get("kind", c["type"])})
            print(json.dumps({"registry_sha256": reg["_sha256"], "capabilities": rows}, indent=2))
            return 0 if all(r["state"] in ("resolved",) for r in rows if r["mandatory"]) else 2
        if cmd == "gen-agents":
            out_dir = Path(_opt(rest, "--agents", ""))if "--agents" in rest else cfcaps.AGENTS
            texts = cfcaps.render_all(_registry(_opt(rest, "--registry", None)))
            drift = [n for n, t in texts.items() if not (out_dir / n).is_file() or (out_dir / n).read_text(encoding="utf-8") != t]
            if "--check" in rest:
                print(json.dumps({"agents": len(texts), "drifted": drift}))
                return 2 if drift else 0
            out_dir.mkdir(parents=True, exist_ok=True)
            for n, t in texts.items():
                (out_dir / n).write_text(t, encoding="utf-8", newline="\n")
            print(json.dumps({"written": sorted(texts), "changed": drift}))
            return 0
        if cmd == "doctor":
            kw = {k: Path(v) for k, v in (("agents_dir", _opt(rest, "--agents", "")), ("config_path", _opt(rest, "--config", ""))) if v}
            results = doctor(**kw)
            print(json.dumps(results, indent=2))
            return 0 if all(r["ok"] for r in results) else 2
        if cmd == "metrics":
            print(json.dumps(metrics(rest[0]), indent=2))
            return 0
        if cmd == "index":
            d, phase, point = Path(rest[0]), rest[1] if len(rest) > 1 else "", _opt(rest, "--point")
            if not re.fullmatch(r"lead|(worker|verifier)-a\d+", point):
                return _fail(["--point must be lead, worker-aN or verifier-aN"])
            if phase == "begin":
                print(json.dumps({"point": point, **index_begin(d, point)}))
                return 0
            if phase == "end":
                if ("--memory-status" in rest) == ("--unavailable" in rest):
                    return _fail(["index end needs exactly one of --memory-status FILE or --unavailable REASON"])
                res = index_end(d, point, _opt(rest, "--memory-status", None), _opt(rest, "--unavailable", None))
                print(json.dumps(res))
                return 0 if res["mode"] else 2
            return _fail(["usage: cf.py index RUNDIR begin|end --point P [--memory-status FILE | --unavailable REASON]"])
        if cmd == "telemetry":
            if not Path(rest[0]).is_dir():
                return _fail([f"{rest[0]} is not a directory"])
            print(json.dumps(telemetry(Path(rest[0]), _opt(rest, "--runs", None)), indent=2))
            return 0
        if cmd == "lessons":
            opts = dict(zip(rest[::2], rest[1::2]))
            if len(rest) % 2 or set(opts) - {"--runs", "--dir", "--out", "--min-count"} \
                    or not opts.get("--min-count", "2").isdigit() or int(opts.get("--min-count", "2")) < 1:
                return _fail(["usage: cf.py lessons [--runs RUNS.jsonl] [--dir RUNS_DIR] [--out FILE] [--min-count N>=1]"])
            root = Path(opts.get("--dir") or (Path(opts["--runs"]).parent if "--runs" in opts else ".councilflow/v2"))
            text = json.dumps(lessons(opts.get("--runs", root / "runs.jsonl"), root, int(opts.get("--min-count", "2"))),
                              indent=2, ensure_ascii=False) + "\n"
            if "--out" in opts:
                with open(opts["--out"], "x", encoding="utf-8", newline="\n") as fh:  # never overwrites
                    fh.write(text)
            sys.stdout.write(text)
            return 0
    except (OSError, ValueError, KeyError, IndexError, json.JSONDecodeError) as exc:
        return _fail([str(exc)])
    return _fail([f"unknown command {cmd}"])


if __name__ == "__main__":
    raise SystemExit(main())
