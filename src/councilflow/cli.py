"""`cf <verb>`: the CouncilFlow 3 state machine. Every verb prints one compact JSON object.

Exit codes: 0 ok · 1 gate refused / invalid input · 2 environment problem · 3 run is PAUSED (M3).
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
import sys
import time
import uuid

from . import __version__, artifacts, gates
from .adapters import ADAPTERS
from .execcmd import redact, run_shell
from .gates import BASELINE, HOST, SKILLS, SNAPSHOT, START_FILES, art, need
from .snapshot import refuse_reason, repo_root, take
from .state import (EnvProblem, Refused, Tampered, canon, dumps, events, load, read_ledger, recover, run_lock, sha,
                    transact, verify)

RUNS = Path(".councilflow") / "lib" / "runs"
TERMINAL = ("VERIFIED", "ESCALATED", "ABANDONED")
TAIL = 2000  # characters of command output kept per criterion

NEXT = {
    "PLANNING": "optionally dispatch the Planner (save its plan with `cf save-json --kind plan`), then write the packet "
                "and run `cf packet <run> --from <file>`",
    "DISPATCH_WORKER": "dispatch a fresh Worker with the packet; save its report with `cf save-json --kind report`",
    "CHECK": "run `cf check <run>`",
    "DISPATCH_VERIFIER": "run `cf dispatch <run>`",
    "VERIFYING": "dispatch a fresh Verifier with the dispatch nonce; save its verdict with `cf save-json --kind verdict`",
    "PASSED": "run `cf end <run> --outcome verified`",
    "FAILED": "run `cf retry <run>`, or `cf end <run> --outcome escalated`",
}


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


def _write_derived(p: Path, text: str) -> None:
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, p)


def next_action(run: dict) -> str:
    if run["status"] in TERMINAL:
        return "none: the run is closed"
    if run["state"] == "FAILED" and run["attempt"] >= run["max_attempts"]:
        return "attempt limit reached: run `cf end <run> --outcome escalated`"
    return NEXT[run["state"]]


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
    need(run["status"] == "RUNNING", f"the run is {run['status']}")
    need(run["state"] in states, f"the run is in {run['state']}, this step needs {' or '.join(states)}; "
                                 f"next: {next_action(run)}")


# ---- verbs --------------------------------------------------------------------------------------------------------

def cmd_start(a) -> dict:
    root = repo_root(Path.cwd())
    why = refuse_reason(root)
    if why:
        raise EnvProblem(why)
    # shortcut: the mutation probe is not ported yet, so a run that turns it on could never verify; lands in M5
    need(a.mutation_probe == "off" and a.profile != "strict", "mutation_probe arrives in M5; start with it off")
    crit = artifacts.criteria(load(Path(a.criteria)))
    need(1 <= a.max_attempts <= 10, "--max-attempts must be 1..10")
    slug = re.sub(r"[^a-z0-9]+", "-", a.task.lower()).strip("-")[:40].strip("-") or "task"
    snap, kept = take(root)  # before the run folder exists, so a git failure leaves nothing behind
    runs = root / RUNS
    runs.mkdir(parents=True, exist_ok=True)
    while True:  # NNN is the next free number; mkdir is the atomic claim
        n = 1 + max([int(p.name[:3]) for p in runs.glob("[0-9][0-9][0-9]_*")] or [0])
        d = runs / f"{n:03d}_{datetime.now().strftime('%Y-%m-%d_%H%M')}_{slug}"
        try:
            d.mkdir()
            break
        except FileExistsError:
            continue
    base = {"schema": "cf3-baseline-1", "run_id": d.name, "criteria": crit, "max_attempts": a.max_attempts,
            "profile": a.profile, "sha256": sha(canon({"criteria": crit, "max_attempts": a.max_attempts}))}
    run = {"schema": "cf3-run-1", "run_id": d.name, "task": a.task, "status": "RUNNING", "state": "PLANNING",
           "attempt": 1, "max_attempts": a.max_attempts, "attempts": [], "pause": None,
           "settings": {"mutation_probe": False, "strict_pins": a.strict_pins == "on",
                        "skill_verification": a.skill_verification},
           "active_slice": None, "gaps": [], "overrides": [], "cf_version": __version__}
    files = {BASELINE: dumps(base), SNAPSHOT: dumps(snap),
             HOST: dumps({"schema": "cf3-host-1", **host_descriptor()}),
             SKILLS: dumps({"schema": "cf3-skills-snapshot-1", "profile": None,
                            "roles": {"lead": [], "planner": [], "worker": [], "verifier": []}}),
             **{f"{START_FILES}/{h}": data for h, data in kept.items()}}
    with run_lock(d):
        run = commit(d, "start", f"run started with {len(crit)} criteria", run, files)
    write_index(root)
    return {"run": str(d), "run_id": d.name, "state": run["state"], "dirty_at_start": len(snap["files"]),
            "next_action": next_action(run)}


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
        gates.pin(baseline, p)
        gates.planner_skip(baseline, p, d)
        # bound by cf, never taken from the author
        p.update(prior_failure=art("verdict", n - 1) if n > 1 else None, partial_state=None,
                 required_skills=[s for s in load(d / SKILLS)["roles"].get("worker", [])])
        run = commit(d, "packet", f"packet frozen for attempt {n}", dict(run, state="DISPATCH_WORKER"),
                     {art("packet", n): dumps(p)})
        return {"packet": str(d / art("packet", n)), "state": run["state"], "next_action": next_action(run)}


def cmd_save_json(a) -> dict:
    with state_changing(a.run) as (d, run):
        n, raw = run["attempt"], b""
        try:
            obj, raw = read_input(a.from_)
            obj = artifacts.VALIDATORS[a.kind](obj)
            need(obj["attempt"] == n, f"{a.kind} is for attempt {obj['attempt']}, the run is on attempt {n}")
            if a.kind == "verdict":
                running(run, "VERIFYING")
                gates.verdict(d, run, load(d / BASELINE), obj)
                state = "PASSED" if obj["outcome"] == "PASS" else "FAILED"
                attempts = run["attempts"] + [{"n": n, "result": obj["outcome"]}]
                run = commit(d, "save-json", f"verdict {obj['outcome']} for attempt {n}",
                             dict(run, state=state, attempts=attempts), {art("verdict", n): dumps(obj)})
            else:
                running(run, {"report": "DISPATCH_WORKER", "plan": "PLANNING", "slices": "PLANNING"}[a.kind])
                state = "CHECK" if a.kind == "report" else run["state"]
                run = commit(d, "save-json", f"{a.kind} accepted for attempt {n}", dict(run, state=state),
                             {art(a.kind, n): dumps(obj)})
        except Refused as exc:
            if raw and run["status"] == "RUNNING":  # invalid role output is kept as audit evidence, never as gate input
                name = f"rejected/{a.kind.upper()}-{n}-{uuid.uuid4().hex[:8]}.json"
                commit(d, "save-json", f"{a.kind} rejected for attempt {n}: {str(exc)[:120]}", run, {name: raw})
            raise
        return {"saved": art(a.kind, n), "state": run["state"], "next_action": next_action(run)}


def cmd_check(a) -> dict:
    with state_changing(a.run) as (d, run):
        running(run, "CHECK")
        n, baseline, root = run["attempt"], load(d / BASELINE), gates.root_of(d)
        packet = load(d / art("packet", n))
        results = []
        for c in baseline["criteria"]:
            if not c.get("command"):
                continue
            t0 = time.monotonic()
            code, out, timed_out = run_shell(c["command"], cwd=root, timeout=c.get("timeout", 120))
            results.append({"id": c["id"], "command": c["command"], "exit_code": code if code is not None else -1,
                            "timed_out": timed_out, "duration_s": round(time.monotonic() - t0, 2),
                            "output_tail": redact(out)[-TAIL:]})
        sc = gates.scope(d, packet)
        check = {"schema": "cf3-check-1", "attempt": n, "independent": False, "results": results, "scope": sc,
                 "file_hashes": gates.tree_hashes(d, packet)}
        failed = gates.check_failures(check)
        run = commit(d, "check", f"check attempt {n}: {len(results) - len(failed)}/{len(results)} commands green"
                     + (f", scope problems: {len(sc['problems'])}" if sc["problems"] else ""),
                     dict(run, state="DISPATCH_VERIFIER"), {art("check", n): dumps(check)})
        return {"check": art("check", n), "failed": failed, "scope_problems": sc["problems"], "state": run["state"],
                "next_action": next_action(run)}


def cmd_dispatch(a) -> dict:
    with state_changing(a.run) as (d, run):
        running(run, "DISPATCH_VERIFIER")
        n = run["attempt"]
        packet, check = load(d / art("packet", n)), load(d / art("check", n))
        gates.unchanged_since(d, packet, check["file_hashes"], "the check ran")
        disp = {"schema": "cf3-dispatch-1", "nonce": uuid.uuid4().hex, "attempt": n,
                "file_hashes": gates.tree_hashes(d, packet), "criteria_sha256": load(d / BASELINE)["sha256"],
                "created_at": datetime.now().astimezone().isoformat(timespec="seconds")}
        run = commit(d, "dispatch", f"Verifier dispatched for attempt {n}", dict(run, state="VERIFYING"),
                     {art("dispatch", n): dumps(disp)})
        return {"dispatch": art("dispatch", n), "nonce": disp["nonce"], "state": run["state"],
                "next_action": next_action(run)}


def cmd_retry(a) -> dict:
    with state_changing(a.run) as (d, run):
        running(run, "FAILED")
        n = run["attempt"]
        # Prevents: unbounded retries and spend (invariant 5).
        need(n < run["max_attempts"], f"attempt limit {run['max_attempts']} reached; only `cf end --outcome escalated`")
        run = commit(d, "retry", f"attempt {n + 1} opened after FAIL", dict(run, state="PLANNING", attempt=n + 1))
        return {"attempt": run["attempt"], "prior_failure": art("verdict", n), "state": run["state"],
                "next_action": next_action(run)}


def cmd_end(a) -> dict:
    d = locate(a.run)
    with run_lock(d):
        recover(d)
        try:
            run = verify(d)
        except Tampered:
            if a.outcome != "abandoned":
                raise
            run = load(d / "run.json")  # the Owner may always abandon a tampered run
        need(run["status"] == "RUNNING", f"the run is already {run['status']}")
        if a.outcome == "verified":
            errs = gates.completion(d, run, load(d / BASELINE)) if run["state"] == "PASSED" else \
                [f"the run is in {run['state']}; verified needs a PASS verdict for the current attempt"]
            need(not errs, "refusing `end verified`: " + "; ".join(errs))
        status = a.outcome.upper()
        run = commit(d, "end", f"run ended {a.outcome}", dict(run, status=status, state=status))
    write_index(gates.root_of(d))
    return {"status": run["status"], "run": str(d)}


def cmd_adapter(a) -> dict:
    adapter = ADAPTERS[a.host]()
    target = Path(a.target) if a.target else Path.home()
    if a.action == "install":
        models = dict(m.split("=", 1) for m in a.model or [])
        need(set(models) <= {"planner", "worker", "verifier"}, "--model takes planner=, worker= or verifier=")
        return {"installed": [str(p) for p in adapter.install(target, a.layout, models)]}
    if a.action == "uninstall":
        return adapter.uninstall(target, a.layout)
    findings = adapter.doctor(target, a.layout)
    if findings:
        raise EnvProblem("; ".join(findings))
    return {"healthy": True}


def cmd_next(a) -> dict:
    d, run = _read_only(a.run)
    # Invariant 10: pointers only, never file contents; capped at 1 KB.
    out = {"state": run["state"], "status": run["status"], "attempt": run["attempt"], "next_action": next_action(run),
           "paths": [p for p in key_paths(run) if (d / p).is_file()]}
    while len(json.dumps(out, separators=(",", ":")).encode("utf-8")) > 1024 and out["paths"]:
        out["paths"].pop(0)
    return out


def cmd_status(a) -> dict:
    d, run = _read_only(a.run)
    lines = [f"Run {run['run_id']}: {run['status']} ({run['state']}), attempt {run['attempt']}/{run['max_attempts']}",
             f"Task: {run['task'][:200]}"]
    lines += [f"Attempt {x['n']}: {x['result']}" for x in run["attempts"]]
    lines += [f"Last: {e}" for e in events(d)]
    lines.append(f"Next: {next_action(run)}")
    if (d / ".lock").exists():
        lines.append(f"Locked: {(d / '.lock').read_text(encoding='utf-8', errors='replace')}")
    return {"summary": "\n".join(lines)}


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
    s.add_argument("--task", required=True)
    s.add_argument("--criteria", required=True)
    s.add_argument("--max-attempts", type=int, default=3)
    s.add_argument("--profile", choices=("minimal", "standard", "strict"), default="standard")
    s.add_argument("--mutation-probe", choices=("on", "off"), default="off")
    s.add_argument("--strict-pins", choices=("on", "off"), default="off")
    s.add_argument("--skill-verification", choices=("evidence", "verifier"), default="evidence")
    for verb in ("packet", "save-json"):
        p = sub.add_parser(verb)
        p.add_argument("run")
        p.add_argument("--from", dest="from_", required=True)
        if verb == "save-json":
            p.add_argument("--kind", required=True, choices=sorted(artifacts.VALIDATORS))
    for verb in ("check", "dispatch", "retry", "next", "status"):
        sub.add_parser(verb).add_argument("run")
    ad = sub.add_parser("adapter", help="install, uninstall or check host-native files")
    ad.add_argument("action", choices=("install", "uninstall", "doctor"))
    ad.add_argument("--host", required=True, choices=sorted(ADAPTERS))
    ad.add_argument("--target", help="home folder (user layout, default ~) or plugin folder (plugin layout)")
    ad.add_argument("--layout", choices=("user", "plugin"), default="user")
    ad.add_argument("--model", action="append", help="role=model, e.g. worker=sonnet (repeatable)")
    e = sub.add_parser("end")
    e.add_argument("run")
    e.add_argument("--outcome", required=True, choices=("verified", "escalated", "abandoned"))
    return ap


VERBS = {"start": cmd_start, "packet": cmd_packet, "save-json": cmd_save_json, "check": cmd_check,
         "dispatch": cmd_dispatch, "retry": cmd_retry, "end": cmd_end, "adapter": cmd_adapter, "next": cmd_next, "status": cmd_status}


def main(argv=None) -> int:
    a = parser().parse_args(argv)
    try:
        out, code = dict(ok=True, **VERBS[a.verb](a)), 0
    except Tampered as exc:
        out, code = {"ok": False, "tampered": True, "error": str(exc)}, 1
    except Refused as exc:
        out, code = {"ok": False, "error": str(exc)}, 1
    except EnvProblem as exc:
        out, code = {"ok": False, "error": str(exc)}, 2
    print(json.dumps(out, ensure_ascii=False, separators=(",", ":")))
    return code


if __name__ == "__main__":
    sys.exit(main())
