"""`cf <verb>`: the CouncilFlow 3 state machine. Every verb prints one compact JSON object.

Exit codes: 0 ok · 1 gate refused / invalid input · 2 environment problem · 3 run is PAUSED.
cf records and checks; it never calls a model and never dispatches a role itself.
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager
from datetime import datetime
import json
import os
from pathlib import Path
import re
import shutil
import sys
import time
import uuid

from . import __version__, adapt, artifacts, backlog as backlog_mod, cache, gates, installer, mutation, skills as sk, spec as specmod, stack
from .adapters import ADAPTERS
from .execcmd import RAN_WITH, run_criteria
from .gates import BASELINE, HOST, SKILLS, SNAPSHOT, START_FILES, art, need
from .recovery import reset_to_start, tree_state_id
from .snapshot import changes_since_start, index_head_problems, keep_out_of_commits, nested_repo, refuse_reason, repo_root, take
from .state import (EnvProblem, Paused, Refused, Tampered, canon, cf_since, dumps, events, load, now, read_ledger,
                    recover, run_lock, sha, transact, verify)

RUNS = Path(".councilflow") / "lib" / "runs"
TERMINAL = ("VERIFIED", "ESCALATED", "ABANDONED")
TAIL = 2000  # characters of command output kept per criterion

NEXT = {
    "PLANNING": "optionally dispatch the Planner (save its plan with `cf save-json <run> --kind plan --from <file>`), then "
                "write the packet and run `cf packet <run> --from <file>`",
    "DISPATCH_WORKER": "dispatch a fresh Worker with the packet; it writes its report to the outbox path and replies "
                       "\"saved <path>\"; then run `cf save-json <run> --kind report` (no --from)",
    "CHECK": "run `cf check <run>`",
    "DISPATCH_VERIFIER": "run `cf dispatch <run>`",
    "VERIFYING": "dispatch a fresh Verifier with the nonce printed by cf dispatch (shown once) and the outbox verdict "
                 "path; then run `cf save-json <run> --kind verdict` (no --from); if files changed, `cf check <run>` re-measures",
    "PASSED": "run `cf end <run> --outcome verified`",
    "FAILED": "run `cf retry <run>`, or `cf end <run> --outcome escalated`",
}

RESET = ("ask the Owner before adding --reset: it puts the files in this run's packets back to the start, after copying them "
         "into the run folder; every other file stays as it is. It goes with retry; to give up and undo: `cf end <run> --outcome "
         "abandoned --reset`")


# ---- run location and derived files -----------------------------------------------------------------------------

def locate(arg: str) -> Path:
    p = Path(arg)
    if p.is_dir():
        return p.resolve()
    runs = repo_root(Path.cwd()) / RUNS
    hits = [r for r in runs.glob("*") if r.is_dir() and (r.name == arg or r.name.split("_", 1)[0] == arg)]
    if len(hits) != 1:
        raise Refused(f"no single run matches {arg!r} under {runs}")
    return hits[0]


def read_input(arg: str) -> tuple[object, bytes]:
    """(parsed JSON, raw bytes) from a file path, or from stdin when the path is `-`."""
    raw = sys.stdin.buffer.read() if arg == "-" else (Path(arg).read_bytes() if Path(arg).is_file() else b"")
    if arg != "-" and not raw:
        raise Refused(f"{arg} does not exist or is empty")
    try:
        return json.loads(raw.decode("utf-8-sig")), raw
    except ValueError as exc:
        raise Refused(f"{'stdin' if arg == '-' else arg} is not valid JSON: {exc}")


def undo(d: Path, root: Path) -> dict:
    """`--reset`: only what this run's packets list goes back to the start (recovery.reset_to_start)."""
    writes = {w for p in (d / "lead").glob("PACKET-*.json") for w in load(p)["writes"]}
    return reset_to_start(root, load(d / SNAPSHOT), d / START_FILES, writes, d / "reset")


def _after_reset(done: dict | None, text: str) -> str:
    if done and done.get("unfinished"):
        text = (f"tell the Owner: an earlier reset stopped halfway, and what it had replaced is only in {', '.join(done['unfinished'])}. "
                "Then " + text)
    if not done or not done["left_alone"]:
        return text
    return ("these changed files are in no packet, so the reset left them alone: " + ", ".join(done["left_alone"])[:300] +
            ". Ask the Owner whose they are; if a role left them, have them removed before the next check. Then " + text)


def _write_derived(p: Path, text: str) -> None:
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, p)


def next_action(run: dict) -> str:
    text = _next_action(run)
    if run["state"] == "PLANNING" and run.get("carry_over"):
        text += (f". The packet's writes must include what an earlier attempt changed: {', '.join(run['carry_over'])[:300]} (or have it "
                 "undone first)")
    return text


def _next_action(run: dict) -> str:
    if run["status"] == "VERIFIED" and run["state"] == "VERIFIED":
        return ("FINALIZE (report-only, never edit code): re-index the project, run the architecture review into a file, "
                "then `cf finalize <run> --review <file> [--backlog <file>] --reindexed done|unavailable`; "
                "or `cf finalize <run> --skip`")
    if run["status"] == "VERIFIED" and run["state"] == "FINALIZE":
        return "finish the report-only review, then `cf finalize <run> --review <file> --reindexed done|unavailable`"
    if run["status"] in TERMINAL:
        return "none: the run is closed"
    if run["status"] == "PAUSED":
        p = run["pause"]
        worker = (p.get("interrupted") or {}).get("role") == "worker"
        extra = (" (the tries have run out: one more needs --extra-attempt)"
                 if worker and gates.slice_attempt(run) >= run["max_attempts"] else "") + \
                (f" (say with --side-effects done|not-done|unknown what happened to {', '.join(p['side_effects'])[:100]})"
                 if p.get("side_effects") else "") + \
                (" (skipping this required item needs --override)" if p.get("required") else "") + \
                (f" (the Worker was interrupted: {RESET})"
                 if worker and not run.get("active_slice") else "")
        return (f"tell the Owner once what failed ({p['reason'][:200]})" +
                (f" and the proposed fix ({p['offer'][:150]})" if p.get("offer") else "") +
                f"; wait for their choice; then `cf resume <run> --decision retry|{'skip|' if p.get('item') else ''}abort`" + extra)
    if run["state"] == "FAILED" and run.get("passes_anyway"):
        ids = ", ".join(run["passes_anyway"])[:80]
        return (f"Don't retry: the Verifier found that the command for {ids} also passes without the change, so no attempt can end "
                "verified. The criterion is the problem, and the code may be right. Tell the Owner. For a verified result: " +
                ("`cf end <run> --outcome abandoned` and have this run's edits undone" if run.get("active_slice") else
                 "`cf end <run> --outcome abandoned --reset` (puts the packets' files back, keeps a copy)") + ", then a new run that joins the commands in one "
                "criterion: `<new test> && <old tests>`. To keep the code unverified: `cf end <run> --outcome escalated`")
    if run["state"] == "CHECK" and run.get("worker_note"):
        return run["worker_note"]
    if run["state"] == "DISPATCH_VERIFIER" and run.get("history"):
        return "the check found: HEAD or the staged files moved during the run" + run["history"]
    if run["state"] == "FAILED" and gates.slice_attempt(run) >= run["max_attempts"]:
        return ("attempt limit reached: run `cf end <run> --outcome escalated`. The Worker's edits stay in the files" +
                ("" if run.get("active_slice") else f"; to undo them, {RESET}"))
    sl = gates.active_slice(run)
    if sl and run["state"] == "PASSED" and sl["slice_id"] != "integration":
        return f"run `cf advance <run>` to close slice {sl['slice_id']} and open the next one"
    if sl and run["state"] == "PLANNING":
        k, total = run["active_slice"] + 1, len(run["slices"]) + 1
        return (f"slice {sl['slice_id']} ({k}/{total}, goal: {sl['goal'][:150]}): write its packet with writes inside "
                f"{', '.join(sl['writes'])[:300]}, then `cf packet <run> --from <file>`")
    if run.get("spec") and run["state"] == "PLANNING":
        return ("the spec is the plan: write the packet (instructions: execute <run>/planner/SPEC.md in full; writes from "
                "the spec; planner: used) and run `cf packet <run> --from <file>`; never ask the Owner")
    if run["state"] == "PLANNING" and run.get("planned"):
        return "write the packet from the saved plan (planner: used) and run `cf packet <run> --from <file>`"
    if run["state"] == "PLANNING" and run.get("planner_required"):
        return NEXT["PLANNING"].replace("optionally dispatch the Planner", "a criterion has no command, so dispatch the "
                                        "Planner first")
    if run["state"] == "DISPATCH_VERIFIER" and run.get("written") and (run.get("scope") or run.get("still_moving")):
        return gates.written_advice(run["written"]) + ". Then run `cf check <run>` again" + (
            f" (other files are outside the packet too, see cf/CHECK-{run['attempt']}.json)" if run.get("scope_other") else "")
    if run["state"] == "DISPATCH_VERIFIER" and too_many_verifiers(run):
        return too_many_verifiers(run)
    if run["state"] == "DISPATCH_VERIFIER" and run.get("scope"):
        text = (f"the check found scope problems, listed in cf/CHECK-{run['attempt']}.json; they block `verified`. Have what "
                "a role left behind undone, then run `cf check <run>` again; if you don't know where a file came from, ask the Owner, "
                "since it may be theirs")
        if run["scope"] == "outside" and not sl:  # only an unsliced run can take a packet with more writes
            first = "`cf mutate <run>`, then " if run["settings"]["mutation_probe"] and not run.get("mutated") else ""
            text += (f". If the file belongs to the change, run {first}`cf dispatch <run>`; after the verdict, `cf retry <run>` "
                     "takes a packet that lists it")
        return text
    if run["state"] == "DISPATCH_VERIFIER" and run["settings"]["mutation_probe"] and not run.get("mutated"):
        return "run `cf mutate <run>` (mutation_probe is on), then `cf dispatch <run>`"
    n = run["attempt"]
    if run["state"] == "DISPATCH_WORKER":
        return (f"dispatch a fresh Worker with the packet; it writes its report to <run>/outbox/report-{n}.json and "
                f"replies \"saved <path>\"; then run cf save-json <run> --kind report (no --from)")
    if run["state"] == "VERIFYING":
        return (f"dispatch a fresh Verifier with the nonce printed by cf dispatch (shown once) and the outbox path "
                f"<run>/outbox/verdict-{n}.json; then run cf save-json <run> --kind verdict (no --from). If files "
                f"changed since the dispatch, run cf check <run> to re-measure and dispatch again. If the nonce is lost, `cf check <run>` and then "
                f"`cf dispatch <run>` give a new one")
    return NEXT[run["state"]]


def worker_note(report: dict) -> str | None:
    """What the Worker said that the Lead must act on before it pays a Verifier."""
    b = report.get("blocker")
    if b:
        return (f"the Worker stopped ({b['kind']}): {b['detail'][:300]}. Tell the Owner and settle it before the check: `cf pause <run> "
                "--interrupted worker --reason ...` for a missing tool (a fresh Worker follows), `cf end <run> --outcome escalated` for wrong criteria; `cf check <run>` only if the "
                "work is done anyway")
    warn = next((i for i in report.get("issues", []) if i.get("kind") == "spec"), None)
    return (f"the Worker warns about the criteria: {warn['what'][:200]} ({warn['why'][:200]}). If that means a command can't prove the "
            "change, tell the Owner now; otherwise run `cf check <run>`") if warn else None


def outbox_path(d: Path, kind: str, n: int) -> Path:
    return d / "outbox" / f"{kind}-{n}.json"


def outbox(d: Path, kind: str, n: int) -> str:
    p = outbox_path(d, kind, n)
    p.parent.mkdir(exist_ok=True)
    return str(p)


def key_paths(run: dict) -> list[str]:
    n = run["attempt"]
    return [p for p in (BASELINE, art("packet", n), art("report", n), art("check", n), art("dispatch", n),
                        art("verdict", n))]


def checkpoint(d: Path, run: dict) -> None:
    """Derived and untrusted (never read by cf); <= 2048 bytes for any run size (invariant 11)."""
    open_issue = run.get("open_issue") or "none"
    body = lambda task, evs: "\n".join([  # noqa: E731
        f"# Checkpoint {run['run_id']}", "", "## Task", task, "", "## Status / attempt",
        f"{run['status']} · {run['state']} · attempt {run['attempt']}/{run['max_attempts']}", "", "## Last 3 events",
        *[f"- {e}" for e in evs], "", "## Open issue", open_issue[:300], "", "## Next action", next_action(run), "",
        "## Key paths", *[f"- {p}" for p in key_paths(run) if (d / p).is_file()], ""])
    evs = [e[:160] for e in events(d)]
    text = body(run["task"][:600], evs)
    while len(text.encode("utf-8")) > 2048 and evs:
        evs = evs[1:]
        text = body(run["task"][:300], evs)
    _write_derived(d / "checkpoint.md", text.encode("utf-8")[:2048].decode("utf-8", "ignore"))


def write_index(root: Path) -> None:
    runs = root / RUNS
    lines = ["# CouncilFlow runs", ""]
    for r in sorted(p for p in runs.glob("*") if (p / "run.json").is_file()):
        try:
            run = json.loads((r / "run.json").read_text(encoding="utf-8"))
            lines.append(f"- {r.name} · {run['status']} · {run['state']}")
        except (OSError, ValueError, KeyError):
            lines.append(f"- {r.name} · unreadable")
    _write_derived(root / ".councilflow" / "lib" / "index.md", "\n".join(lines) + "\n")


def commit(d: Path, verb: str, event: str, run: dict, files=None) -> dict:
    run = transact(d, verb, event, run, files)
    checkpoint(d, run)
    return run


@contextmanager
def state_changing(arg: str):
    """Lock, recover an interrupted transaction, verify integrity; yields (run dir, run.json)."""
    d = locate(arg)
    with run_lock(d):
        recover(d)
        yield d, verify(d)


def running(run: dict, *states: str) -> None:
    if run["status"] == "PAUSED":
        raise Paused(f"the run is PAUSED: {run['pause']['reason'][:200]}; next: {next_action(run)}")
    need(run["status"] == "RUNNING", f"the run is {run['status']}")
    need(run["state"] in states, f"the run is in {run['state']}, this step needs {' or '.join(states)}; "
                                 f"next: {next_action(run)}")


# ---- verbs --------------------------------------------------------------------------------------------------------

def cmd_start(a) -> dict:
    root = repo_root(Path.cwd())
    why = refuse_reason(root)
    if why:
        raise EnvProblem(why)
    try:
        backlog_mod.deliver_pending(root)  # finish a delivery a crash interrupted; never blocks start
    except Exception:  # noqa: BLE001 - delivery trouble must never fail start; a later start retries
        pass
    need(bool(a.spec) != bool(a.criteria), "pass exactly one of --criteria or --spec")
    sp, sp_raw = specmod.load_spec(Path(a.spec)) if a.spec else (None, b"")
    exp = specmod.expand(root, sp, a.allow_large_expansion) if sp else {}
    task = a.task or (sp or {}).get("task")
    need(task, "--task is required without --spec")
    a.task = task
    snap_skills, problems = sk.snapshot(root, a.task, spec_skills=(sp or {}).get("skills", []))
    prof = snap_skills["settings"]
    preset = a.profile or prof.get("profile") or "standard"
    mutation = a.mutation_probe == "on" if a.mutation_probe else prof.get("mutation_probe", preset == "strict")
    pins = a.strict_pins == "on" if a.strict_pins else prof.get("strict_pins", preset == "strict")
    if pins:
        snap_skills, problems = sk.snapshot(root, a.task, strict_pins=True, spec_skills=(sp or {}).get("skills", []))
    crit = sp["criteria"] if sp else artifacts.criteria(read_input(a.criteria)[0])
    need(sp or not any(c.get("script") for c in crit), "script criteria need --spec")
    need(1 <= a.max_attempts <= 10, "--max-attempts must be 1..10")
    slug = re.sub(r"[^a-z0-9]+", "-", a.task.lower()).strip("-")[:40].strip("-") or "task"
    snap, kept = take(root)  # before the run folder exists, so a git failure leaves nothing behind
    runs = root / RUNS
    runs.mkdir(parents=True, exist_ok=True)
    keep_out_of_commits(root)
    while True:  # NNN is the next free number; mkdir is the atomic claim
        n = 1 + max([int(p.name[:3]) for p in runs.glob("[0-9][0-9][0-9]_*")] or [0])
        d = runs / f"{n:03d}_{datetime.now().strftime('%Y-%m-%d_%H%M')}_{slug}"
        try:
            d.mkdir()
            break
        except FileExistsError:
            continue
    if sp:
        crit = specmod.script_criteria(sp, d / "checks")
    warnings = artifacts.pipe_warnings(crit) + open_runs(root, d.name)
    base = {"schema": "cf3-baseline-1", "run_id": d.name, "criteria": crit, "max_attempts": a.max_attempts,
            "profile": preset, "sha256": sha(canon({"criteria": crit, "max_attempts": a.max_attempts}))}
    run = {"schema": "cf3-run-1", "run_id": d.name, "task": a.task, "status": "RUNNING", "state": "PLANNING",
           "attempt": 1, "max_attempts": a.max_attempts, "attempts": [], "pause": None,
           "settings": {"mutation_probe": mutation, "strict_pins": pins,
                        "skill_verification": a.skill_verification or prof.get("skill_verification", "evidence")},
           "active_slice": None, "gaps": [], "overrides": [], "cf_version": __version__,
           "planner_required": not all(c.get("command") for c in crit)}
    files = {}
    if sp:  # the spec is the plan: frozen into the run, so the Worker reads exactly what was approved
        base["spec"] = {"path": str(a.spec), "sha256": sha(sp_raw), "workdir": sp["workdir"], "writes": sp["writes"],
                        "expansion": exp}
        files.update(specmod.script_files(sp))
        files["planner/SPEC.md"] = sp_raw
        run["spec"] = "planner/SPEC.md"
        files[art("plan", 1)] = dumps({"schema": "cf3-plan-1", "attempt": 1, "summary": f"executable spec {a.spec}",
                                       "risks": [], "spec": "planner/SPEC.md", "issues": [], "findings": [],
                                       "packet_draft": {"writes": sp["writes"]}})
        if sp.get("slices"):
            files[art("slices", 1)] = dumps({"schema": "cf3-slices-1", "attempt": 1, "slices": sp["slices"]})
            run.update(slices=gates.slices_plan(base, {"slices": sp["slices"]}), active_slice=0, slice_base=1,
                       slice_frozen={})
    files.update({BASELINE: dumps(base), SNAPSHOT: dumps(snap),
             HOST: dumps({"schema": "cf3-host-1", **host_descriptor()}), SKILLS: dumps(snap_skills),
             **{f"{START_FILES}/{h}": data for h, data in kept.items()}})
    required, optional = preflight_findings(snap_skills)
    required = [{"item": "profile", "kind": "profile", "why": w} for w in problems] + required
    run = apply_preflight(run, required, optional)
    with run_lock(d):
        run = commit(d, "start", f"run started with {len(crit)} criteria"
                     + (f"; paused by preflight: {required[0]['why']}" if required else ""), run, files)
    write_index(root)
    return {"run": str(d), "run_id": d.name, "state": run["state"], "dirty_at_start": len(snap["files"]),
            "preflight": {"required_missing": required, "optional_missing": optional},
            "lead_skills": [{"id": s["id"], "path": s.get("path")} for s in snap_skills["roles"].get("lead", [])],
            "lead_mcps": [t["id"] for t in snap_skills["tools"] if t.get("role") == "lead" and t["kind"] == "mcp"],
            **({"spec": "planner/SPEC.md", "workdir": sp["workdir"] or "."} if sp else {}),
            **({"expansion": {k: len(v) for k, v in exp.items()}} if exp else {}),
            **({"warnings": warnings} if warnings else {}),
            "tell_owner": "please don't commit, stage or switch branch in this repository until the run ends",
            **cache.pointer(root), "next_action": next_action(run), "_exit": 3 if run["status"] == "PAUSED" else 0}


def open_runs(root: Path, but: str) -> list[str]:
    # Prevents: a second run built on the half-finished edits of a forgotten first one.
    out = []
    for p in sorted((root / RUNS).glob("*/run.json")):
        try:
            r = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if p.parent.name != but and isinstance(r, dict) and r.get("status") in ("RUNNING", "PAUSED"):
            out.append(f"run {p.parent.name} is still open ({r.get('state')}); edits it left in the files now count as the Owner's own. Tell "
                       f"the Owner; to go back to it: `cf next {p.parent.name[:3]}`; to give it up: `cf end {p.parent.name[:3]} --outcome abandoned`")
    return out[:3]


# ---- preflight, pause, resume (02-architecture §4) ----------------------------------------------------------------

def preflight_findings(skills: dict) -> tuple[list[dict], list[dict]]:
    """(required items missing, optional items missing): skill files present, declared CLIs on PATH. Local only."""
    seen, required, optional = set(), [], []
    items = [dict(s, kind="skill") for role in skills.get("roles", {}).values() for s in role] + \
        [dict(t, kind=t.get("kind", "tool")) for t in skills.get("tools", [])]
    for it in items:
        if it["id"] in seen:
            continue
        seen.add(it["id"])
        if it["kind"] == "skill":
            ok, why = bool(it.get("path")) and Path(it["path"]).is_file(), f"skill {it['id']} missing" + (f": {it['path']}" if it.get("path") else " (not installed)")
        elif it["kind"] == "tool":
            ok, why = shutil.which(it.get("cli") or it["id"]) is not None, f"CLI not on PATH: {it.get('cli') or it['id']}"
        else:
            ok, why = it.get("configured", True), f"{it['kind']} not configured: {it['id']}"
        if not ok:
            (required if it.get("required") else optional).append({"item": it["id"], "kind": it["kind"], "why": why})
    st = (skills.get("settings") or {}).get("stack")
    if st:  # the Owner's stack (14 §5): missing pieces are required items, so the run pauses before any role
        required += [{"item": r["item"], "kind": "stack", "why": f"stack: {r['why']}"}
                     for r in stack.check(st, None) if not r["ok"]]
    installed = {}
    if os.environ.get("CF_MANIFEST"):
        try:
            installed = json.loads(Path(os.environ["CF_MANIFEST"]).read_text(encoding="utf-8")).get("implementations", {})
        except (OSError, ValueError):
            installed = {}
    for role, impl in skills.get("implementations", {}).items():
        if (sk.file_sha(Path(impl["template"])) or "") != impl["template_sha256"]:
            required.append({"item": impl["id"], "kind": "implementation",
                             "why": f"{role} implementation template changed since the run started"})
        elif os.environ.get("CF_MANIFEST") and installed.get(role) != impl["template_sha256"]:
            required.append({"item": impl["id"], "kind": "implementation",
                             "why": f"installed cf-{role} agent file is out of date: re-run `cf init`"})
    return required, optional


def item_required(skills: dict, item: str | None) -> bool:
    items = [s for role in skills.get("roles", {}).values() for s in role] + list(skills.get("tools", []))
    return any(i["id"] == item and i.get("required") for i in items)


def paused(run: dict, reason: str, item=None, offer=None, required=False, interrupted=None) -> dict:
    # Prevents: losing an hour of work, or silent degradation, when a tool breaks (02-architecture §4).
    pause = {"reason": reason, "item": item, "offer": offer, "required": required,
             "options": ["retry", "skip", "abort"], "interrupted": interrupted, "state_before": run["state"],
             "at": now()}
    return dict(run, status="PAUSED", state="PAUSED", pause=pause, open_issue=reason)


def apply_preflight(run: dict, required: list[dict], optional: list[dict]) -> dict:
    waived = {o["item"] for o in run.get("overrides", [])}  # an Owner override holds for the rest of the run
    required = [r for r in required if r["item"] not in waived]
    gaps = run["gaps"] + [dict(g, attempt=run["attempt"]) for g in optional
                          if g["item"] not in {x.get("item") for x in run["gaps"]}]
    run = dict(run, gaps=gaps)
    if required:
        r = required[0]
        run = paused(run, f"preflight: {r['why']}" + (f" (+{len(required) - 1} more)" if len(required) > 1 else ""),
                     r["item"], f"install or configure {r['item']}, then resume with --decision retry", True)
    return run


def cmd_preflight(a) -> dict:
    if not a.run:
        root = repo_root(Path.cwd())
        why = refuse_reason(root)
        if why:  # say it before the Owner has spent time on criteria
            raise EnvProblem(why)
        snap, problems = sk.snapshot(root, "")
        required, optional = preflight_findings(snap)
        required = [{"item": "profile", "kind": "profile", "why": w} for w in problems] + required
        return {"host": host_descriptor(), "required_missing": required, "optional_missing": optional,
                "_exit": 2 if required else 0}
    with state_changing(a.run) as (d, run):
        required, optional = preflight_findings(load(d / SKILLS))
        required = [r for r in required if r["item"] not in {o["item"] for o in run["overrides"]}]
        if run["status"] == "RUNNING" and (required or optional):
            run = commit(d, "preflight", f"preflight: {len(required)} required and {len(optional)} optional missing",
                         apply_preflight(run, required, optional))
        return {"required_missing": required, "optional_missing": optional, "status": run["status"],
                "next_action": next_action(run), "_exit": 3 if run["status"] == "PAUSED" else 0}


def cmd_pause(a) -> dict:
    with state_changing(a.run) as (d, run):
        need(run["status"] == "RUNNING", f"only a RUNNING run can pause; it is {run['status']}")
        intr = None
        if a.interrupted:
            st = {"worker": "DISPATCH_WORKER", "verifier": "VERIFYING"}[a.interrupted]
            # Prevents: a Worker that stopped on a missing tool being replaceable only after a paid Verifier says FAIL.
            blocked = a.interrupted == "worker" and run["state"] == "CHECK" and load(d / art("report", run["attempt"])).get("blocker")
            need(run["state"] == st or blocked, f"--interrupted {a.interrupted} needs the run in {st}; it is in {run['state']}")
            intr = {"role": a.interrupted, "attempt": run["attempt"],
                    "tree_state_id": tree_state_id(gates.root_of(d), load(d / SNAPSHOT))}
        held = paused(run, a.reason, a.item, a.offer, item_required(load(d / SKILLS), a.item), intr)
        if a.interrupted == "worker":
            held["pause"]["side_effects"] = risky_steps(load(d / art("packet", run["attempt"])))
        run = commit(d, "pause", f"paused: {a.reason[:120]}" + (f" ({a.interrupted} interrupted)" if intr else ""), held)
        return {"status": run["status"], "pause": run["pause"], "next_action": next_action(run)}


def risky_steps(packet: dict) -> list[str]:
    return [s["id"] for s in packet.get("steps", []) if s.get("side_effect")]


def recheck(d: Path, run: dict, root: Path) -> tuple[list[dict], dict]:
    """(required items still missing and not waived, files to store). A run that preflight stopped before any packet gets a
    fresh skills snapshot, because its frozen one has no path for what was installed since."""
    skills, problems, fresh = load(d / SKILLS), [], False
    if run["pause"]["reason"].startswith("preflight") and not list((d / "lead").glob("PACKET-*.json")):
        sp = specmod.parse((d / run["spec"]).read_text(encoding="utf-8-sig")) if run.get("spec") else {}
        skills, problems = sk.snapshot(root, run["task"], run["settings"]["strict_pins"], sp.get("skills", []))
        fresh = True
    waived = {o["item"] for o in run["overrides"]}
    left = [{"item": "profile", "why": w} for w in problems] + preflight_findings(skills)[0]
    return [r for r in left if r["item"] not in waived], {SKILLS: dumps(skills)} if fresh else {}


def still_missing(run: dict, left: list[dict]) -> dict:
    """The same pause, now about the first item in `left`, so that `skip --override` can waive it. Who was interrupted stays."""
    more = f" (+{len(left) - 1} more)" if len(left) > 1 else ""
    why = f"{'preflight: ' if run['pause']['reason'].startswith('preflight') else ''}{left[0]['why']}{more}"
    return dict(run, open_issue=why, pause=dict(run["pause"], reason=why, item=left[0]["item"], required=True,
                                                offer=f"install or configure {left[0]['item']}, then resume with --decision retry"))


def cmd_resume(a) -> dict:
    d = locate(a.run)
    broke = None
    if a.break_lock and (d / ".lock").exists():
        broke = (d / ".lock").read_text(encoding="utf-8", errors="replace").strip() or "unknown"
        (d / ".lock").unlink()
    with run_lock(d):
        recover(d)
        run = verify(d)
        if broke and run["status"] != "PAUSED":  # a broken lock on a running run is still recorded
            run = commit(d, "resume", f"stale lock broken by the Owner (holder {broke[:80]})", run)
            return {"lock_broken": broke, "status": run["status"], "next_action": next_action(run)}
        need(run["status"] == "PAUSED", f"only a PAUSED run can resume; it is {run['status']}")
        p, n, dec, done = run["pause"], run["attempt"], a.decision, None
        intr = p.get("interrupted") or {}
        root, snap = gates.root_of(d), load(d / SNAPSHOT)
        notes = [f"decision {dec}"] + ([f"lock broken (holder {broke[:80]})"] if broke else [])
        closing = "abandoned" if dec == "abort" else "escalated" if a.side_effects == "unknown" else None
        # Prevents: a run closed with its edits still in the files when the person asked to undo them.
        need(not (a.reset and closing), f"this closes the run without undoing anything; to undo it too: `cf end <run> --outcome {closing} "
             "--reset`")
        if dec == "abort":
            run = commit(d, "resume", "; ".join(notes + ["run abandoned"]),
                         dict(run, status="ABANDONED", state="ABANDONED", pause=None))
            write_index(root)
            return {"status": run["status"], **_still_changed(d, run), "next_action": next_action(run)}
        overrides, gaps = list(run["overrides"]), list(run["gaps"])
        need(not a.override or dec == "skip", "--override applies only with --decision skip")
        if dec == "skip":
            need(p.get("item"), "nothing to skip: this pause names no item; use --decision retry or abort")
            if p.get("required"):
                # Prevents: silently dropping a required skill or tool (invariant 7, 7b).
                need(a.override, f"{p['item']} is required; skipping it needs --override (the Owner's explicit waiver)")
                kind = next((g["kind"] for g in gaps if g.get("item") == p["item"]), "skill")
                overrides.append({"item": p["item"], "kind": kind, "status": "skipped_with_owner_override",
                                  "reason": p["reason"], "at": now(), "attempt": n})
                notes.append(f"{p['item']} skipped with Owner override")
            else:
                gaps.append({"item": p["item"], "why": p["reason"], "attempt": n})
                notes.append(f"{p['item']} skipped, recorded as a gap")
        left, files = recheck(d, dict(run, overrides=overrides), root)
        if left and dec == "retry":
            # Prevents: a required tool disappearing because someone answered "retry" without installing it.
            commit(d, "resume", f"not resumed, still missing: {', '.join(r['item'] for r in left)}"[:300], still_missing(run, left))
            raise Refused(f"still missing, so the run stays paused: {'; '.join(r['why'] for r in left)}. Install it and retry, or let "
                          f"the Owner waive {left[0]['item']}: `cf resume <run> --decision skip --override`")
        if left:
            # Prevents: a waiver for one tool quietly covering the others.
            run = commit(d, "resume", "; ".join(notes + [f"still missing: {left[0]['item']}"])[:300],
                         still_missing(dict(run, overrides=overrides, gaps=gaps), left))
            return {"status": run["status"], "required_missing": left, "next_action": next_action(run), "_exit": 3}
        max_a = run["max_attempts"] + (1 if a.extra_attempt else 0)
        if a.extra_attempt:
            notes.append(f"attempt limit raised to {max_a} by the Owner")
        if intr.get("role") == "worker":
            packet = load(d / art("packet", n))
            risky = risky_steps(packet)
            if risky:
                # Prevents: retrying a deploy, migration or email that may already have happened (invariant 9).
                need(a.side_effects, f"attempt {n} was interrupted with side-effecting steps ({', '.join(risky)}); "
                                     "say what happened with --side-effects done|not-done|unknown")
                notes.append(f"side effects {a.side_effects}: {', '.join(risky)}")
                if a.side_effects == "unknown":
                    run = commit(d, "resume", "; ".join(notes + ["escalated: side effects unknown"]),
                                 dict(run, status="ESCALATED", state="ESCALATED", pause=None,
                                      attempts=run["attempts"] + [{"n": n, "result": "interrupted"}]))
                    write_index(root)
                    return {"status": run["status"], **_still_changed(d, run), "next_action": next_action(run)}
            # Prevents: re-running a finished attempt or continuing a dead Worker session (invariant 8).
            need(gates.slice_attempt(run) < max_a, f"interrupted attempt {n} was the last allowed; resume with --extra-attempt, "
                            "or --decision abort")
            need(not (a.reset and run.get("active_slice")), "--reset would undo slices that already passed")
            done = undo(d, root) if a.reset else None
            partial = None if a.reset else {"from_attempt": n, "attempt": n + 1,
                                            "changed": changes_since_start(root, snap)}
            notes.append(f"attempt {n} closed as interrupted; attempt {n + 1} opens with a fresh Worker"
                         + (f"; reset {len(done['restored'])} paths to start" if done else ""))
            run = dict(run, attempts=run["attempts"] + [{"n": n, "result": "interrupted"}], attempt=n + 1,
                       state="PLANNING", partial_state=partial, carry_over=carry_over(d, run))
        else:
            need(not a.reset, "--reset applies only when a Worker was interrupted (or use `cf retry --reset`)")
            state = p["state_before"]
            if intr.get("role") == "verifier":
                old = d / art("dispatch", n)
                files[f"rejected/DISPATCH-{n}-voided-{uuid.uuid4().hex[:8]}.json"] = old.read_bytes()
                state, run = "DISPATCH_VERIFIER", voided_one(run)
                notes.append(f"dispatch nonce for attempt {n} voided; dispatch a new Verifier")
            run = dict(run, state=state)
        run = commit(d, "resume", "; ".join(notes)[:300],
                     dict(run, status="RUNNING", pause=None, open_issue=None, max_attempts=max_a,
                          overrides=overrides, gaps=gaps), files)
        out = {"status": run["status"], "state": run["state"], "attempt": run["attempt"],
               **({"reset": done} if done else {}), "next_action": _after_reset(done, next_action(run))}
        if intr.get("role") == "worker" and not a.reset:
            out["partial_state"] = run["partial_state"]
        if broke:
            out["lock_broken"] = broke
        return out


def carry_over(d: Path, run: dict) -> list[str]:
    """Files earlier attempts of this slice were allowed to change and that still differ from the start (or, in a sliced
    run, from the end of the slice before)."""
    writes = {w for k in range(run.get("slice_base", 1), run["attempt"] + 1) if (d / art("packet", k)).is_file()
              for w in load(d / art("packet", k))["writes"]}
    now_, frozen = gates.changed_hashes(d), run.get("slice_frozen") or {}
    return sorted(w for w in writes if w in now_ and (w not in frozen or now_[w] != frozen[w]))


def host_descriptor() -> dict:
    """What the host can do, from the adapter named by CF_HOST (set by the shim); `none` when cf runs bare."""
    host = os.environ.get("CF_HOST", "")
    return {"host": host, "capabilities": ADAPTERS[host]().capabilities()} if host in ADAPTERS else \
        {"host": "none", "capabilities": {}}


def cmd_packet(a) -> dict:
    with state_changing(a.run) as (d, run):
        running(run, "PLANNING")
        baseline = load(d / BASELINE)
        p = artifacts.packet(read_input(a.from_)[0])
        n = run["attempt"]
        need(p["attempt"] == n, f"packet is for attempt {p['attempt']}, the run is on attempt {n}")
        exp = (baseline.get("spec") or {}).get("expansion", {})
        for w in p["writes"]:
            need("*" not in w or w in exp, f"packet write '{w}' is a folder glob the spec did not declare")
        p["writes"] = sorted({f for w in p["writes"] for f in exp.get(w, [w])})
        gates.pin(baseline, p)
        gates.planner_skip(baseline, p, d)
        gates.slice_writes(run, p)
        if baseline.get("spec"):
            wd = baseline["spec"]["workdir"]
            # Prevents: /cf:exec working outside the directory the Owner chose in /cf:think.
            out = [w for w in p["writes"] if not specmod.inside(wd, w)]
            need(not out, f"packet writes outside the spec workdir {wd or '.'}: {', '.join(out)}")
        root = gates.root_of(d)
        unseen = [x for x in (gates.unseen_write(root, w, p["writes"]) for w in p["writes"]) if x]
        need(not unseen, f"no check could see a change to {'; '.join(unseen)}")
        # Prevents: a finished, verified change whose files never reach a commit.
        hidden = [] if any(w.split("/")[-1] == ".gitignore" for w in p["writes"]) else gates.ignored_writes(root, p)
        need(not hidden, f"git ignores {', '.join(hidden)}, so no check could see the change and no commit would carry it. Ask the Owner: "
                         "change .gitignore (or `git add -f` the file) before a new run, or leave the file out")
        inner = [w for w in p["writes"] if nested_repo(root, w)]
        need(not inner, f"{', '.join(inner)} is in its own git repository ({nested_repo(root, inner[0]) if inner else ''}), which this one "
                        "never commits. Start a run inside that repository instead")
        lost = [f for f in carry_over(d, run) if f not in p["writes"]]
        # Prevents: the check calling an earlier attempt's good work out of scope after a Worker was paid.
        need(not lost, f"an earlier attempt changed {', '.join(lost)} and the packet doesn't list it: add it to writes, or have it undone")
        # Prevents: paying a Worker for a run that can no longer end verified.
        moved = index_head_problems(root, load(d / SNAPSHOT))
        need(not moved, "; ".join(moved) + (gates.history_way_out(d, "`cf packet` again") if run["attempts"] else
             "; nothing was built yet, so start a new run: `cf end <run> --outcome abandoned`, then `cf start`"))
        snap = load(d / SKILLS)
        cats, chosen = sk.resolve_packet(snap, run["task"], p["writes"], [dict(c, source=c.get("source", "lead"))
                                                                           for c in p.get("categories", [])])
        # packet-scoped preflight: conditional skills that fired now, and their tools (may pause)
        fired = {"roles": {r: [s for s in chosen[r] if s.get("fired_by")] for r in chosen},
                 "tools": [{"id": c, "kind": "tool", "required": s["required"]} for r in chosen for s in chosen[r]
                           if s.get("fired_by") for c in s.get("requires", {}).get("cli", [])]}
        required, optional = preflight_findings(fired)
        required = [r for r in required if r["item"] not in {o["item"] for o in run["overrides"]}]
        if required:
            run = commit(d, "packet", f"packet for attempt {n} not frozen: {required[0]['why']}",
                         apply_preflight(run, required, optional))
            return {"status": run["status"], "required_missing": required, "next_action": next_action(run), "_exit": 3}
        if optional:
            run = apply_preflight(run, [], optional)
        # bound by cf, never taken from the author
        ps = run.get("partial_state")
        sl = gates.active_slice(run)
        if sl:
            p["slice"] = {"slice_id": sl["slice_id"], "goal": sl["goal"], "criteria": sl["criteria"]}
        first = n == run.get("slice_base", 1)  # a passed earlier slice's verdict is not a prior failure
        failed = {"n": n - 1, "result": "FAIL"} in run["attempts"]
        p.update(prior_failure=(run.get("refused_verdict") or art("verdict", n - 1)) if not first and failed else None,
                 partial_state=ps if ps and ps["attempt"] == n else None, categories=cats,
                 required_skills=sk.bound(chosen["worker"]), verifier_skills=sk.bound(chosen["verifier"]),
                 implementations={r: {k: v for k, v in i.items() if k in ("id", "trust", "template_sha256")}
                                  for r, i in snap.get("implementations", {}).items()})
        run = commit(d, "packet", f"packet frozen for attempt {n}", dict(run, state="DISPATCH_WORKER", carry_over=None),
                     {art("packet", n): dumps(p)})
        return {"packet": str(d / art("packet", n)), "outbox": outbox(d, "report", n), "state": run["state"],
                **cache.pointer(gates.root_of(d)), "next_action": next_action(run)}


def cmd_save_json(a) -> dict:
    with state_changing(a.run) as (d, run):
        n, raw = run["attempt"], b""
        need(a.from_ or a.kind in ("report", "verdict"), "--from is required for plan and slices (the Planner is "
             "read-only and returns its JSON in its final message)")
        src = a.from_ or str(outbox_path(d, a.kind, n))
        try:
            obj, raw = read_input(src)
            obj = artifacts.VALIDATORS[a.kind](obj)
            if a.kind in artifacts.NOTED:
                obj = artifacts.role_notes(obj, a.kind, notes_required(run))
            need(obj["attempt"] == n, f"{a.kind} is for attempt {obj['attempt']}, the run is on attempt {n}")
            if a.kind == "report" and (d / art("packet", n)).is_file():
                packet = load(d / art("packet", n))
                gates.acknowledged(run, packet, obj)
                hidden = [] if obj.get("blocker") else gates.left_out(gates.root_of(d), packet, obj)
                # Prevents: a verified change that imports a file no commit has.
                need(not hidden, f"changed_files names {', '.join(hidden)[:300]}, which git ignores and the packet doesn't list, so nobody "
                     "else would get it. If the change needs it, the Worker reports a `scope` blocker; if it is only build output, the "
                     "Worker leaves it out of changed_files")
            if a.kind == "verdict":
                running(run, "VERIFYING")
                gates.verdict(d, run, gates.criteria_view(run, load(d / BASELINE)), obj)
                state = "PASSED" if obj["outcome"] == "PASS" else "FAILED"
                attempts = run["attempts"] + [{"n": n, "result": obj["outcome"]}]
                run = commit(d, "save-json", f"verdict {obj['outcome']} for attempt {n}",
                             dict(run, state=state, attempts=attempts, refused_verdict=None,
                                  passes_anyway=gates.passes_anyway(obj) if state == "FAILED" else None),
                             {art("verdict", n): dumps(obj)})
            else:
                running(run, {"report": "DISPATCH_WORKER", "plan": "PLANNING", "slices": "PLANNING"}[a.kind])
                state, extra = ("CHECK" if a.kind == "report" else run["state"]), {}
                if a.kind == "slices":
                    # Prevents: re-slicing mid-run, which would re-scope work that was already verified.
                    need(n == 1 and not run.get("slices") and not (d / art("packet", 1)).exists(),
                         "slices are accepted once, on attempt 1 before the first packet")
                    extra = {"slices": gates.slices_plan(load(d / BASELINE), obj), "active_slice": 0,
                             "slice_base": 1, "slice_frozen": {}}
                if a.kind in ("plan", "slices"):
                    extra["planned"] = True
                if a.kind == "report":
                    extra["worker_note"] = worker_note(obj)
                run = commit(d, "save-json", f"{a.kind} accepted for attempt {n}", dict(run, state=state, **extra),
                             {art(a.kind, n): dumps(obj)})
        except Refused as exc:
            if raw and run["status"] == "RUNNING":  # invalid role output is kept as audit evidence, never as gate input
                name = f"rejected/{a.kind.upper()}-{n}-{uuid.uuid4().hex[:8]}.json"
                if isinstance(exc, gates.Judged):
                    # Prevents: the refusal teaching the next Verifier which word to change. The judgement stands.
                    run = dict(run, state="FAILED", attempts=run["attempts"] + [{"n": n, "result": "FAIL"}],
                               passes_anyway=exc.passes_anyway or None, refused_verdict=name)
                    exc = Refused(f"{exc}; that judgement stands, so attempt {n} counts as failed. Next: {next_action(run)}")
                commit(d, "save-json", f"{a.kind} rejected for attempt {n}: {str(exc)[:120]}", run, {name: raw})
                if not a.from_:
                    outbox_path(d, a.kind, n).unlink(missing_ok=True)
            raise exc
        if a.kind in artifacts.NOTED:  # after the commit: a cache write can never block or undo a gate
            cache.record(gates.root_of(d), {"plan": "planner", "report": "worker", "verdict": "verifier"}[a.kind],
                         run["run_id"], obj["findings"])
            cache.render(gates.root_of(d))
        if not a.from_:
            outbox_path(d, a.kind, n).unlink(missing_ok=True)
        return {"saved": art(a.kind, n), "state": run["state"], "next_action": next_action(run)}


def notes_required(run: dict) -> bool:
    """issues/findings are required from cf 3.1 on; runs started by an older cf keep their old contract."""
    return cf_since(run, (3, 1))


def cmd_check(a) -> dict:
    with state_changing(a.run) as (d, run):
        # Re-measuring before the Verifier is dispatched is allowed: the tree may have moved since the last check.
        running(run, "CHECK", "DISPATCH_VERIFIER", "VERIFYING")
        n, baseline, root = run["attempt"], load(d / BASELINE), gates.root_of(d)
        packet = load(d / art("packet", n))
        crit = gates.criteria_view(run, baseline)["criteria"]
        before = gates.tree_hashes(d, packet)
        # A file that is new since the dispatch came from the Verifier's own test run (or the person), not the Worker.
        late = [f for f in before if f not in load(d / art("dispatch", n))["file_hashes"]] if run["state"] == "VERIFYING" else []
        results = run_criteria(crit, root, TAIL)
        after = gates.tree_hashes(d, packet)
        moved, still = gates.moved(before, after), []
        if moved:
            # Prevents: a result for one version of a file standing for another (saved mid-test, or a later command
            # rewrote what an earlier one tested). The second run counts; what moves again can't be measured.
            results = run_criteria(crit, root, TAIL)
            again = gates.tree_hashes(d, packet)
            still, after = gates.moved(after, again), again
        sc = gates.scope(d, packet, run.get("slice_frozen"))
        seen = set(run.get("written_seen", [])) | set(moved) | set(late)
        written = gates.written_files(d, packet, (seen & set(sc["outside"])) | set(still))
        check = {"schema": "cf3-check-1", "attempt": n, "independent": False, "results": results, "scope": sc,
                 "moved": moved, "still_moving": still, "file_hashes": after}
        failed = gates.check_failures(check)
        kind = None if not sc["problems"] else "outside" if len(sc["problems"]) == 1 and sc["outside"] else "other"
        old = d / art("check", n)
        kept = {f"rejected/CHECK-{n}-superseded-{uuid.uuid4().hex[:8]}.json": old.read_bytes()} if old.is_file() else {}
        if run["state"] == "VERIFYING":  # the dispatch no longer matches the tree: void it so a new nonce follows
            kept[f"rejected/DISPATCH-{n}-voided-{uuid.uuid4().hex[:8]}.json"] = (d / art("dispatch", n)).read_bytes()
            run = voided_one(run)
        run = commit(d, "check", f"check attempt {n}: {len(results) - len(failed)}/{len(results)} commands green"
                     + (f", scope problems: {len(sc['problems'])}" if sc["problems"] else ""),
                     dict(run, state="DISPATCH_VERIFIER", mutated=False, scope=kind, written=written,
                          scope_other=bool(set(sc["outside"]) - {f for k in ("exclude", "restart", "command")
                                                                 for f in (written or {}).get(k, [])}), written_seen=sorted(seen), still_moving=bool(still),
                          history=gates.history_way_out(d, "`cf check <run>`") if gates.history_problems(sc["problems"]) else None), {art("check", n): dumps(check), **kept})
        why = [{"id": r["id"], "exit_code": r["exit_code"], "timed_out": r["timed_out"], "output_tail": r["output_tail"][-300:]}
               for r in results if r["id"] in failed]
        return {"check": art("check", n), "failed": failed, **({"failures": why, "ran_with": RAN_WITH} if why else {}),
                "scope_problems": sc["problems"], "state": run["state"],
                "next_action": next_action(run)}


def voided_one(run: dict) -> dict:
    v = run.get("voided") or {}
    return dict(run, voided={"attempt": run["attempt"], "count": 1 + (v.get("count", 0) if v.get("attempt") == run["attempt"] else 0)})


def too_many_verifiers(run: dict) -> str:
    """Why no more Verifiers may be sent for this attempt without the Owner, or an empty string."""
    v = run.get("voided") or {}
    if v.get("attempt") != run["attempt"] or v["count"] < run["max_attempts"]:
        return ""
    return (f"{v['count']} Verifiers were already sent for attempt {run['attempt']} and none gave a verdict that counts (files changed "
            "under them, or they stopped). Tell the Owner what keeps changing. For one more: `cf pause <run> --reason ...`, then "
            "`cf resume <run> --decision retry --extra-attempt`; otherwise `cf end <run> --outcome escalated`")


def cmd_mutate(a) -> dict:
    with state_changing(a.run) as (d, run):
        running(run, "DISPATCH_VERIFIER")
        need(run["settings"]["mutation_probe"], "mutation_probe is off for this run")
        n = run["attempt"]
        packet, check = load(d / art("packet", n)), load(d / art("check", n))
        gates.unchanged_since(d, packet, check["file_hashes"], "the check ran")
        res = mutation.probe(gates.root_of(d), load(d / SNAPSHOT), d / START_FILES, gates.criteria_view(run, load(d / BASELINE))["criteria"])
        res.update(attempt=n, file_hashes=gates.tree_hashes(d, packet))
        good = sum(r["discriminates"] is True for r in res["criteria"])
        run = commit(d, "mutate", f"mutation probe attempt {n}: {res['status']}, {good}/{len(res['criteria'])} "
                     "commands discriminate", dict(run, mutated=True), {art("mutation", n): dumps(res)})
        return {"mutation": art("mutation", n), "status": res["status"], "reason": res.get("reason"),
                "not_discriminating": [r["id"] for r in res["criteria"] if r["discriminates"] is not True],
                "state": run["state"], "next_action": next_action(run)}


def cmd_dispatch(a) -> dict:
    with state_changing(a.run) as (d, run):
        running(run, "DISPATCH_VERIFIER")
        n = run["attempt"]
        packet, check = load(d / art("packet", n)), load(d / art("check", n))
        try:
            gates.unchanged_since(d, packet, check["file_hashes"], "the check ran")
        except Refused as exc:
            raise Refused(f"{exc}; run `cf check <run>` again to re-measure") from None
        # Prevents: paying a Verifier whose verdict the next test run cancels, again and again.
        need(not check.get("still_moving"), "the results can't be tied to one version of the files, because these changed while the "
             f"commands ran, twice: {', '.join(check.get('still_moving', []))}; {gates.written_advice(run.get('written'))}. Then run "
             "`cf check <run>` again")
        need(not too_many_verifiers(run), too_many_verifiers(run))
        # Prevents: a Verifier dispatched before the opt-in mutation evidence it may rely on exists.
        need(not run["settings"]["mutation_probe"] or (d / art("mutation", n)).is_file(),
             "mutation_probe is on: run `cf mutate <run>` before dispatching the Verifier")
        nonce = uuid.uuid4().hex
        sl, judge = gates.active_slice(run), [c["id"] for c in gates.criteria_view(run, load(d / BASELINE))["criteria"]]
        disp = {"schema": "cf3-dispatch-1", "judge": judge, "slice": sl["slice_id"] if sl else None, "nonce_sha256": sha(nonce.encode("utf-8")), "attempt": n,
                "file_hashes": gates.tree_hashes(d, packet), "criteria_sha256": load(d / BASELINE)["sha256"],
                "created_at": datetime.now().astimezone().isoformat(timespec="seconds")}
        run = commit(d, "dispatch", f"Verifier dispatched for attempt {n}", dict(run, state="VERIFYING"),
                     {art("dispatch", n): dumps(disp)})
        return {"dispatch": art("dispatch", n), "nonce": nonce, "judge": judge, "outbox": outbox(d, "verdict", n),
                "state": run["state"], "verifier_skills": packet.get("verifier_skills", []),
                "worker_required_skills": [s["id"] for s in packet.get("required_skills", []) if s.get("required")],
                "skill_verification": run["settings"]["skill_verification"], "next_action": next_action(run)}


def cmd_advance(a) -> dict:
    """M7: close a passed slice under the full completion gates and open the next (the last opens integration)."""
    with state_changing(a.run) as (d, run):
        running(run, "PASSED")
        sl = gates.active_slice(run)
        need(sl and sl["slice_id"] != "integration", "only a sliced run with a passed slice (not integration) advances")
        errs = gates.completion(d, run, gates.criteria_view(run, load(d / BASELINE)))
        need(not errs, f"refusing to close slice {sl['slice_id']}: " + "; ".join(errs) + _way_out(d, run, errs))
        n = run["attempt"]
        run = dict(run, state="PLANNING", attempt=n + 1, slice_base=n + 1, active_slice=run["active_slice"] + 1,
                   slice_frozen=gates.changed_hashes(d), partial_state=None, mutated=False,
                   slices_done=run.get("slices_done", []) + [{"slice_id": sl["slice_id"], "attempt": n}])
        nxt = gates.active_slice(run)["slice_id"]
        run = commit(d, "advance", f"slice {sl['slice_id']} closed at attempt {n}; slice {nxt} opened", run)
        return {"closed": sl["slice_id"], "active_slice": nxt, "attempt": run["attempt"], "state": run["state"],
                "next_action": next_action(run)}


def _way_out(d: Path, run: dict, errs: list[str]) -> str:
    if run["state"] != "PASSED":
        return ""
    if gates.history_problems(errs):  # first: the other problems can only be judged once the history is back
        sl = gates.active_slice(run)
        return gates.history_way_out(d, "`cf advance <run>`" if sl and sl["slice_id"] != "integration" else
                                     "`cf end <run> --outcome verified`")
    return ("; run `cf retry <run>` to fix this in a new attempt" if gates.slice_attempt(run) < run["max_attempts"] else
            "; the attempt limit is reached: `cf end <run> --outcome escalated`")


def cmd_retry(a) -> dict:
    with state_changing(a.run) as (d, run):
        running(run, "FAILED", "PASSED")
        n, reasons = run["attempt"], []
        if run["state"] == "PASSED":
            # Prevents: a dead end when the Verifier passed a tree that `end --outcome verified` refuses.
            reasons = gates.completion(d, run, gates.criteria_view(run, load(d / BASELINE)))
            need(reasons, f"attempt {n} passed and nothing blocks it; next: {next_action(run)}")
            need(not gates.history_problems(reasons), "; ".join(reasons) + _way_out(d, run, reasons))
        # Prevents: unbounded retries and spend (invariant 5).
        need(gates.slice_attempt(run) < run["max_attempts"],
             f"attempt limit {run['max_attempts']} reached; only `cf end --outcome escalated`")
        # Prevents: --reset (back to the run's start) wiping slices that already passed.
        need(not (a.reset and run.get("active_slice")), "--reset would undo slices that already passed")
        done = undo(d, gates.root_of(d)) if a.reset else None
        run = commit(d, "retry", f"attempt {n + 1} opened after " + (f"a PASS that cannot end: {reasons[0][:120]}" if reasons else "FAIL")
                     + (f"; reset {len(done['restored'])} paths to start" if done else ""),
                     dict(run, state="PLANNING", attempt=n + 1, partial_state=None, passes_anyway=None,
                          carry_over=carry_over(d, run)))
        return {"attempt": run["attempt"], **({"reasons": reasons} if reasons else {"prior_failure": run.get("refused_verdict") or art("verdict", n)}), "state": run["state"],
                "outbox": outbox(d, "report", n + 1), **({"reset": done} if done else {}),
                "next_action": _after_reset(done, next_action(run))}


def cmd_end(a) -> dict:
    d = locate(a.run)
    need(not a.reset or a.outcome != "verified", "--reset undoes the run's edits; it goes with escalated or abandoned only")
    with run_lock(d):
        recover(d)
        try:
            run = verify(d)
        except Tampered:
            if a.outcome != "abandoned" or a.reset:  # a reset trusts the recorded packets; it can't on a tampered run
                raise
            run = load(d / "run.json")  # the Owner may always abandon a tampered run
        need(run["status"] in ("RUNNING", "PAUSED"), f"the run is already {run['status']}")
        need(run["status"] == "RUNNING" or a.outcome != "verified", "a PAUSED run cannot end verified; resume it first")
        sl = gates.active_slice(run)
        need(a.outcome != "verified" or not sl or sl["slice_id"] == "integration",
             "a sliced run ends verified only after its integration slice passes; run `cf advance <run>`")
        if a.outcome == "verified":
            errs = gates.completion(d, run, gates.criteria_view(run, load(d / BASELINE))) if run["state"] == "PASSED" else \
                [f"the run is in {run['state']}; verified needs a PASS verdict for the current attempt"]
            need(not errs, "refusing `end verified`: " + "; ".join(errs) + _way_out(d, run, errs))
            n = run["attempt"]
            packet, report, v = (load(d / art(k, n)) for k in ("packet", "report", "verdict"))
            gaps = gates.evidence_problems(d, run, packet, report, v)[1]
            run = dict(run, gaps=run["gaps"] + [{"item": g.split(":", 1)[0], "why": g, "attempt": n} for g in gaps],
                       evidence_files=gates.evidence_hashes(d, {**report.get("evidence", {}), **v.get("evidence", {})}))
        need(not (a.reset and run.get("active_slice")), "--reset would undo slices that already passed")
        done = undo(d, gates.root_of(d)) if a.reset else None
        status = a.outcome.upper()
        run = commit(d, "end", f"run ended {a.outcome}" + (f"; reset {len(done['restored'])} paths to start" if done else ""),
                     dict(run, status=status, state=status, pause=None))
    write_index(gates.root_of(d))
    cache.render(gates.root_of(d))
    return {"status": run["status"], "run": str(d), "degraded_guarantees": degraded(run), "gaps": run["gaps"],
            **({"reset": done} if done else {}), **_still_changed(d, run)}


def _still_changed(d: Path, run: dict) -> dict:
    # Prevents: a run given up with half-finished edits left in the files and nobody told.
    if run["status"] == "VERIFIED":
        return {}
    try:
        left = changes_since_start(gates.root_of(d), load(d / SNAPSHOT))
    except (Refused, EnvProblem, OSError, KeyError, TypeError):  # a tampered run can still be abandoned
        return {}
    return {"still_changed": left, "tell_owner": "these files still differ from the start of the run"} if left else {}


def cmd_finalize(a) -> dict:
    """OD-1: after VERIFIED, a report-only stage. Never un-verifies; any code change since verification rejects it."""
    with state_changing(a.run) as (d, run):
        need(run["status"] == "VERIFIED" and run["state"] in ("VERIFIED", "FINALIZE"),
             f"finalize needs a VERIFIED run that is not closed; it is {run['status']} / {run['state']}")
        if a.skip:
            run = commit(d, "finalize", "finalize skipped by the Lead", dict(run, state="CLOSED"))
            write_index(gates.root_of(d))
            return {"state": run["state"], "next_action": next_action(run)}
        n = run["attempt"]
        packet, disp = load(d / art("packet", n)), load(d / art("dispatch", n))
        try:
            # Prevents: a finalize skill editing code after independent verification described the tree.
            gates.unchanged_since(d, packet, disp["file_hashes"], "verification")
        except Refused as exc:
            warn = f"finalize rejected, the run stays VERIFIED: {exc}"
            run = commit(d, "finalize", warn[:300], dict(run, state="VERIFIED",
                                                         warnings=run.get("warnings", []) + [warn]))
            return {"rejected": True, "warning": warn, "state": run["state"], "_exit": 1}
        if a.begin:
            need(run["state"] == "VERIFIED", "finalize already began")
            run = commit(d, "finalize", "finalize began (tree matches the verified dispatch)", dict(run, state="FINALIZE"))
            return {"state": run["state"], "next_action": next_action(run)}
        files, gaps = {}, []
        if a.review:
            text = Path(a.review).read_text(encoding="utf-8")
            k = 1 + len(list((d / "lead").glob("ARCH-REVIEW-*.md")))
            files[f"lead/ARCH-REVIEW-{k}.md"] = text.encode("utf-8")
        else:
            gaps.append({"item": "architecture-review", "why": "finalize ran without a review", "attempt": n})
        if a.reindexed != "done":
            gaps.append({"item": "re-index", "why": f"project re-index {a.reindexed}", "attempt": n})
        gaps += [{"item": "finalize", "why": g, "attempt": n} for g in a.gap or []]
        backlog = Path(a.backlog).read_text(encoding="utf-8").strip() if a.backlog else ""
        if backlog:
            files["lead/BACKLOG-PROPOSALS.md"] = (backlog + "\n").encode("utf-8")
        run = commit(d, "finalize", f"finalize done: review {'saved' if a.review else 'missing'}, re-index "
                     f"{a.reindexed}, {len(gaps)} gaps", dict(run, state="CLOSED", gaps=run["gaps"] + gaps), files)
        root = gates.root_of(d)
        delivery = None
        if backlog:  # proposals only; each one the Owner wants becomes a new run with its own criteria
            try:
                backlog_mod.deliver(root, d)
                delivery = "delivered"
            except OSError:  # the run is committed; `cf start` delivers it later
                delivery = "pending"
        write_index(root)
        return {"state": run["state"], "saved": sorted(files), "gaps": gaps, "next_action": next_action(run),
                **({"backlog": delivery} if delivery else {})}


def cmd_stack(a) -> dict:
    try:
        root = repo_root(Path.cwd())
    except EnvProblem:
        root = Path.cwd()
    return stack.run_stack(root, sk.load_profile(root)[0], a.fix)


def cmd_lessons(a) -> dict:
    d, run = _read_only(a.run)
    out = cache.write_lessons(gates.root_of(d), d, run)
    out["next_action"] = ("show the Owner each lesson as a 'fix it?' proposal: write knowledge/formatting lessons to "
                          "`.councilflow/cache/lead-notes.md` yourself, one line each; ask before changing the profile, skills, criteria or technology")
    return out


def cmd_think(a) -> dict:
    return specmod.save(repo_root(Path.cwd()), a.from_, a.to, a.kind, a.force)


def cmd_review(a) -> dict:
    if a.action == "start":
        return specmod.review_start(repo_root(Path.cwd()), a.target)
    need(a.from_, "cf review verdict needs --from <file>")
    return specmod.review_verdict(a.target, a.from_)


def cmd_init(a) -> dict:
    try:
        root = repo_root(Path.cwd())
    except EnvProblem:
        root = None
    return installer.cmd_init(a, root)


def cmd_doctor(a) -> dict:
    try:
        root = repo_root(Path.cwd())
    except EnvProblem:
        root = None
    layout, target = installer.own_layout(a)
    out = installer.doctor(root, layout, target)
    out["_exit"] = 0 if out["healthy"] else 2
    return out


def cmd_skills(a) -> dict:
    try:
        root = repo_root(Path.cwd())
    except EnvProblem:
        root = None
    if a.action == "list":
        return installer.skills_list(root)
    if a.action == "library":
        return adapt.library(root)
    if a.action == "add":
        need(a.id, "cf skills add needs the path of a skill folder or SKILL.md")
        return adapt.add(a.id, a.take, a.name, a.replace, a.keep_both)
    need(a.id, "cf skills explain needs a skill id")
    return installer.skills_explain(root, a.id)


# ---- bin (OD-2): Owner-discarded closed runs and stray files; never read by any gate ------------------------------

BIN = Path(".councilflow") / "bin"


def _to_bin(root: Path, p: Path) -> str:
    dst = root / BIN / p.name
    while dst.exists():
        dst = dst.with_name(dst.name + "_")
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(p), str(dst))
    return dst.relative_to(root).as_posix()


def cmd_trash(a) -> dict:
    d = locate(a.run)
    with run_lock(d):
        run = verify(d)
        # Prevents: discarding the evidence of a run that is still open (only closed runs go to bin/).
        need(run["status"] in TERMINAL, f"the run is {run['status']}; only a closed run can be moved to bin/")
    root = gates.root_of(d)
    moved = _to_bin(root, d)
    write_index(root)
    return {"moved": moved}


def tidy_candidates(root: Path, days: int) -> list[dict]:
    """Stray entries in the runs folder (not a run) and ABANDONED runs idle for more than `days`."""
    out, cutoff = [], time.time() - days * 86400
    for p in sorted((root / RUNS).glob("*")):
        run = None
        if (p / "run.json").is_file():
            try:
                run = json.loads((p / "run.json").read_text(encoding="utf-8"))
            except (OSError, ValueError):
                run = None
        if run is None:
            out.append({"path": p.relative_to(root).as_posix(), "why": "not a run"})
        elif run.get("status") == "ABANDONED" and (p / "ledger.jsonl").stat().st_mtime < cutoff:
            out.append({"path": p.relative_to(root).as_posix(), "why": f"abandoned, idle more than {days} days"})
    return out


def cmd_tidy(a) -> dict:
    root = repo_root(Path.cwd())
    found = tidy_candidates(root, a.days)
    if not a.yes:
        return {"proposed": found, "next_action": "show the Owner this list; with their yes run `cf tidy --yes`"
                if found else "nothing to tidy"}
    moved = [_to_bin(root, root / f["path"]) for f in found]
    write_index(root)
    return {"moved": moved}


def cmd_empty_bin(a) -> dict:
    root = repo_root(Path.cwd())
    b = root / BIN
    names = sorted(p.name for p in b.glob("*")) if b.is_dir() else []
    if not a.yes:
        return {"would_delete": names, "next_action": "deleting is permanent: with the Owner's yes run "
                "`cf empty-bin --yes`" if names else "bin/ is empty"}
    shutil.rmtree(b, onerror=_writable_retry)
    return {"deleted": names}


def _writable_retry(func, path, _exc):
    os.chmod(path, 0o700)  # git objects and run files can be read-only on Windows
    func(path)


def degraded(run: dict) -> list[str]:
    """Each Owner override and the guarantee it removed (invariant 7b); leads the final summary."""
    return [f"{o['item']} ({o['kind']}) skipped with Owner override: its acknowledgement, evidence keys and tool "
            "presence were not checked" for o in run.get("overrides", [])]


def cmd_adapter(a) -> dict:
    adapter = ADAPTERS[a.host]()
    layout, target = installer.own_layout(a)
    if layout not in adapter.layouts and not a.layout:  # e.g. codex from a plugin's cf
        layout, target = "user", None
    target = target or sk.home()
    if a.action == "install":
        need(all("=" in m for m in a.model or []), "--model takes role=model, e.g. worker=sonnet")
        models = dict(m.split("=", 1) for m in a.model or [])
        need(set(models) <= {"planner", "worker", "verifier"}, "--model takes planner=, worker= or verifier=")
        try:
            root = repo_root(Path.cwd())
        except EnvProblem:
            root = None
        models = {**adapter.profile_models(root), **models}
        return {"installed": [str(p) for p in adapter.install(target, layout, models, root=root)]}
    if a.action == "uninstall":
        return adapter.uninstall(target, layout)
    findings = adapter.doctor(target, layout)
    if findings:
        raise EnvProblem("; ".join(findings))
    return {"healthy": True}


def cmd_next(a) -> dict:
    d, run = _read_only(a.run)
    # Invariant 10: pointers only, never file contents; capped at 1 KB.
    out = {"state": run["state"], "status": run["status"], "attempt": run["attempt"], "next_action": next_action(run),
           "paths": [p for p in key_paths(run) if (d / p).is_file()]}
    if run["state"] in ("DISPATCH_WORKER", "VERIFYING") and run["status"] == "RUNNING":
        out["outbox"] = str(outbox_path(d, "report" if run["state"] == "DISPATCH_WORKER" else "verdict", run["attempt"]))
    while len(json.dumps(out, separators=(",", ":")).encode("utf-8")) > 1024 and out["paths"]:
        out["paths"].pop(0)
    return out


def cmd_status(a) -> dict:
    d, run = _read_only(a.run)
    lines = [f"Degraded guarantees: {g}" for g in degraded(run)]
    lines += [f"Run {run['run_id']}: {run['status']} ({run['state']}), attempt {run['attempt']}/{run['max_attempts']}",
              f"Task: {run['task'][:200]}"]
    if run["status"] == "PAUSED":
        lines.append(f"Paused: {run['pause']['reason'][:300]}")
    lines += [f"Gap: {g['item']}: {g.get('why', '')[:120]}" for g in run.get("gaps", [])]
    lines += [f"Attempt {x['n']}: {x['result']}" for x in run["attempts"]]
    lines += [f"Last: {e}" for e in events(d)]
    lines.append(f"Next: {next_action(run)}")
    if (d / ".lock").exists():
        lines.append(f"Locked: {(d / '.lock').read_text(encoding='utf-8', errors='replace')}")
    return {"summary": "\n".join(lines)}


def cmd_runs(a) -> dict:
    """M8 read-only overview of every run: never recovers, locks or writes; integrity is reported, not repaired."""
    rows = []
    for r in sorted(p for p in (repo_root(Path.cwd()) / RUNS).glob("*") if (p / "run.json").is_file()):
        try:
            run, integrity = verify(r), "ok"
        except (Tampered, Refused) as exc:
            integrity = f"not verified: {str(exc)[:160]}"
            try:
                run = load(r / "run.json")
            except (OSError, ValueError):
                rows.append({"run_id": r.name, "integrity": integrity})
                continue
        sl = gates.active_slice(run)
        rows.append({"run_id": r.name, "status": run.get("status"), "state": run.get("state"),
                     "attempt": run.get("attempt"), "slice": sl["slice_id"] if sl else None,
                     "gaps": len(run.get("gaps", [])), "degraded": degraded(run) if integrity == "ok" else [],
                     "integrity": integrity})
    return {"runs": rows}


def _read_only(arg: str):
    d = locate(arg)
    entries = read_ledger(d)
    if entries and entries[-1][1].get("kind") == "prepare":  # an interrupted transaction: recover it first
        with run_lock(d):
            recover(d)
    return d, verify(d)


# ---- entry --------------------------------------------------------------------------------------------------------

def parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="cf", description="CouncilFlow 3 run state machine")
    ap.add_argument("--version", action="version", version=__version__)
    sub = ap.add_subparsers(dest="verb", required=True)
    s = sub.add_parser("start")
    s.add_argument("--task")
    s.add_argument("--criteria")
    s.add_argument("--spec", help="executable spec from /cf:think (criteria, workdir and writes come from it)")
    s.add_argument("--max-attempts", type=int, default=3)
    s.add_argument("--allow-large-expansion", action="store_true")
    s.add_argument("--profile", choices=("minimal", "standard", "strict"))
    s.add_argument("--mutation-probe", choices=("on", "off"))
    s.add_argument("--strict-pins", choices=("on", "off"))
    s.add_argument("--skill-verification", choices=("evidence", "verifier"))
    for verb in ("packet", "save-json"):
        p = sub.add_parser(verb)
        p.add_argument("run")
        p.add_argument("--from", dest="from_", required=verb == "packet")
        if verb == "save-json":
            p.add_argument("--kind", required=True, choices=sorted(artifacts.VALIDATORS))
    for verb in ("check", "mutate", "dispatch", "advance", "next", "status", "trash", "lessons"):
        sub.add_parser(verb).add_argument("run")
    r = sub.add_parser("retry")
    r.add_argument("run")
    r.add_argument("--reset", action="store_true", help="first put the files in the run's packets back to the start (a copy is kept in the run folder)")
    pa = sub.add_parser("pause")
    pa.add_argument("run")
    pa.add_argument("--reason", required=True)
    pa.add_argument("--item")
    pa.add_argument("--offer")
    pa.add_argument("--interrupted", choices=("worker", "verifier"))
    re_ = sub.add_parser("resume")
    re_.add_argument("run")
    re_.add_argument("--decision", choices=("retry", "skip", "abort"), default="retry")
    re_.add_argument("--reset", action="store_true")
    re_.add_argument("--override", action="store_true")
    re_.add_argument("--extra-attempt", action="store_true")
    re_.add_argument("--side-effects", choices=("done", "not-done", "unknown"))
    re_.add_argument("--break-lock", action="store_true")
    sub.add_parser("preflight").add_argument("run", nargs="?")
    td = sub.add_parser("tidy", help="propose moving stray files and old abandoned runs to bin/")
    td.add_argument("--days", type=int, default=30)
    td.add_argument("--yes", action="store_true")
    sub.add_parser("empty-bin", help="delete .councilflow/bin/").add_argument("--yes", action="store_true")
    fz = sub.add_parser("finalize")
    fz.add_argument("run")
    fz.add_argument("--skip", action="store_true")
    fz.add_argument("--begin", action="store_true", help="record that finalize started; the tree is checked now and again at the end")
    fz.add_argument("--review", help="file with the report-only architecture review")
    fz.add_argument("--backlog", help="file with proposals for .councilflow/lib/backlog.md")
    fz.add_argument("--reindexed", choices=("done", "unavailable", "skipped"), default="skipped")
    fz.add_argument("--gap", action="append")
    it = sub.add_parser("init", help="interview, write the skills profile, install host files")
    it.add_argument("--host", action="append")
    it.add_argument("--scope", choices=("global", "repo"))
    it.add_argument("--work", choices=tuple(installer.WORK))
    it.add_argument("--preset", choices=("recommended", "2x", "empty"), help="rebuild the skill lists (default when a profile exists: keep it)")
    it.add_argument("--strictness", choices=("minimal", "standard", "strict"))
    it.add_argument("--non-interactive", action="store_true")
    it.add_argument("--yes", action="store_true")
    it.add_argument("--allow-conflicts", action="store_true")
    it.add_argument("--layout", choices=("user", "plugin"))
    it.add_argument("--target", help="home folder (user layout) or plugin folder (plugin layout)")
    it.add_argument("--stack", action="store_true", help="require Headroom + Kompress and ponytail before every run")
    it.add_argument("--stack-launcher", help="launcher that starts the host through the stack (e.g. cfstack.cmd)")
    sub.add_parser("runs", help="read-only overview of every run in this repository")
    dc = sub.add_parser("doctor")
    dc.add_argument("--layout", choices=("user", "plugin"))
    dc.add_argument("--target")
    sk_ = sub.add_parser("skills")
    sk_.add_argument("action", choices=("list", "explain", "add", "library"))
    sk_.add_argument("id", nargs="?", help="skill id (explain) or skill path (add)")
    sk_.add_argument("--take", help="add: auto (small skills), all, or section numbers 1,3; omit to only analyze")
    sk_.add_argument("--name", help="add: library id for the adapted skill (default: the skill's name)")
    sk_.add_argument("--replace", help="add: library skill this one replaces (Owner's choice on overlap)")
    sk_.add_argument("--keep-both", action="store_true", help="add: keep an overlapping library skill too")
    ad = sub.add_parser("adapter", help="install, uninstall or check host-native files")
    ad.add_argument("action", choices=("install", "uninstall", "doctor"))
    ad.add_argument("--host", required=True, choices=sorted(ADAPTERS))
    ad.add_argument("--target", help="home folder (user layout) or plugin folder (plugin layout); default: the install this cf belongs to")
    ad.add_argument("--layout", choices=("user", "plugin"))
    ad.add_argument("--model", action="append", help="role=model, e.g. worker=sonnet (repeatable)")
    sub.add_parser("stack", help="check the Owner stack (Headroom, Kompress, ponytail) from the profile").add_argument(
        "--fix", action="store_true", help="relaunch through the stack launcher when the session is not wrapped")
    th = sub.add_parser("think", help="save /cf:think output where the Owner chose")
    th.add_argument("action", choices=("save",))
    th.add_argument("--from", dest="from_", required=True)
    th.add_argument("--to", required=True, help="repo-relative destination the Owner chose")
    th.add_argument("--kind", choices=("notes", "spec"), default="notes")
    th.add_argument("--force", action="store_true", help="overwrite an existing file (Owner's yes)")
    rv = sub.add_parser("review", help="/cf:read: run a spec's criteria for an independent Verifier; never verifies")
    rv.add_argument("action", choices=("start", "verdict"))
    rv.add_argument("target", help="spec path (start) or review folder (verdict)")
    rv.add_argument("--from", dest="from_", help="verdict file, or - for stdin")
    e = sub.add_parser("end")
    e.add_argument("run")
    e.add_argument("--outcome", required=True, choices=("verified", "escalated", "abandoned"))
    e.add_argument("--reset", action="store_true", help="with escalated or abandoned: put the files in the run's packets back to "
                                                       "the start (a copy is kept in the run folder)")
    return ap


VERBS = {"start": cmd_start, "packet": cmd_packet, "save-json": cmd_save_json, "check": cmd_check,
         "mutate": cmd_mutate, "dispatch": cmd_dispatch, "advance": cmd_advance, "retry": cmd_retry, "end": cmd_end, "adapter": cmd_adapter, "next": cmd_next,
         "status": cmd_status, "runs": cmd_runs, "pause": cmd_pause, "resume": cmd_resume, "preflight": cmd_preflight,
         "finalize": cmd_finalize, "trash": cmd_trash, "tidy": cmd_tidy,
         "empty-bin": cmd_empty_bin, "init": cmd_init, "doctor": cmd_doctor, "skills": cmd_skills,
         "think": cmd_think, "review": cmd_review, "lessons": cmd_lessons,
         "stack": cmd_stack}


def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):  # a Windows pipe defaults to cp1252, which cannot print every task text
        sys.stdout.reconfigure(encoding="utf-8")
    a = parser().parse_args(argv)
    try:
        out = dict(ok=True, **VERBS[a.verb](a))
        code = out.pop("_exit", 0)
    except Tampered as exc:
        out, code = {"ok": False, "tampered": True, "error": str(exc)}, 1
    except Paused as exc:
        out, code = {"ok": False, "paused": True, "error": str(exc)}, 3
    except Refused as exc:
        out, code = {"ok": False, "error": str(exc)}, 1
    except (EnvProblem, OSError) as exc:
        out, code = {"ok": False, "error": str(exc)}, 2
    print(json.dumps(out, ensure_ascii=False, separators=(",", ":")))
    return code


if __name__ == "__main__":
    sys.exit(main())
