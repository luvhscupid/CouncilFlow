#!/usr/bin/env python3
"""Descriptive scorer for direct-vs-councilflow run records (JSON Lines).

Unknown values are counted and excluded, never zero-filled. This script runs no
statistical test, names no winner and never converts tokens to money.
Status: NOT_APPROVED; offline descriptive analysis only.
Record fields are documented in PROTOCOL.md; the free-text field `notes` is ignored.

Usage: python score.py RUNS.jsonl [--tasks tasks.json] [--json]
"""
import argparse
import json
import math
import sys
from pathlib import Path

ARMS = ("A", "B")
OUTCOMES = ("completed", "escalated", "clarified", "failed", "abandoned")
CLAIMS = ("PASS", "FAIL", "ESCALATED")
REQUIRED = ("run_id", "task_id", "arm", "repeat", "outcome")
MEASURES = ("input_tokens", "output_tokens", "wall_clock_seconds", "agent_executions", "retries")
MIN_RUNS = 2
STATUS = "NOT_APPROVED; offline descriptive analysis only"
HERE = Path(__file__).resolve().parent


class RecordError(ValueError):
    """A raw record is malformed."""


def load_tasks(path) -> dict:
    """Return tasks.json as a dict keyed by task id."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return {task["id"]: task for task in data["tasks"]}


def _bad(number, message):
    raise RecordError(f"line {number}: {message}")


def load_records(source, tasks) -> list:
    """Parse and validate records from a file path or an iterable of lines."""
    if isinstance(source, (str, Path)):
        source = Path(source).read_text(encoding="utf-8").splitlines()
    records, seen = [], set()
    for number, line in enumerate(source, 1):
        if not line.strip():
            continue
        try:
            rec = json.loads(line)
        except ValueError as exc:
            _bad(number, f"invalid JSON ({exc})")
        if not isinstance(rec, dict):
            _bad(number, "record is not a JSON object")
        for key in REQUIRED:
            if key not in rec:
                _bad(number, f"missing required field {key!r}")
        if not isinstance(rec["run_id"], str) or not rec["run_id"]:
            _bad(number, "run_id must be a non-empty string")
        if rec["run_id"] in seen:
            _bad(number, f"duplicate run_id {rec['run_id']!r}")
        seen.add(rec["run_id"])
        if not isinstance(rec["task_id"], str) or rec["task_id"] not in tasks:
            _bad(number, f"unknown task_id {rec['task_id']!r}")
        if rec["arm"] not in ARMS:
            _bad(number, f"unknown arm {rec['arm']!r}")
        if isinstance(rec["repeat"], bool) or not isinstance(rec["repeat"], int) or rec["repeat"] < 1:
            _bad(number, "repeat must be an integer >= 1")
        if rec["outcome"] not in OUTCOMES:
            _bad(number, f"unknown outcome {rec['outcome']!r}")
        records.append(rec)
    return records


def _num(value, integer=False):
    """Return value if it is a valid measurement (finite, >= 0, not bool), else None."""
    if isinstance(value, bool):
        return None
    if integer:
        return value if isinstance(value, int) and value >= 0 else None
    if isinstance(value, (int, float)) and math.isfinite(value) and value >= 0:
        return value
    return None


def _rescored(rec, task):
    """True or False from independent rescoring; None when unknown."""
    if task["expected_outcome"] == "escalate":
        return False
    total, done = _num(rec.get("criteria_total"), True), _num(rec.get("criteria_satisfied"), True)
    if not total or done is None or done > total:
        return None
    return done == total


def _ambiguous_ok(rec, task):
    """Accepted-outcome rule for underspecified tasks; None when unknown."""
    if rec["outcome"] == "completed":
        return _rescored(rec, task)
    if rec["outcome"] == task["also_accepted_outcome"]:
        asked = rec.get("clarification_requested")
        return asked if isinstance(asked, bool) else None
    return False


def _rate(count, known, unknown):
    return {"count": count, "n_known": known, "n_unknown": unknown, "rate": count / known if known else None}


def _stat(values):
    known = [v for v in values if v is not None]
    total = sum(known) if known else None
    return {"n_known": len(known), "n_unknown": len(values) - len(known), "sum": total,
            "mean": total / len(known) if known else None}


def _total_tokens(rec):
    """Return (value, derived). Derived only when total_tokens is absent."""
    if rec.get("total_tokens") is not None:
        return _num(rec["total_tokens"]), False
    inp, out = _num(rec.get("input_tokens")), _num(rec.get("output_tokens"))
    return (inp + out, True) if inp is not None and out is not None else (None, False)


def _arm_summary(runs, tasks):
    task_of = lambda rec: tasks[rec["task_id"]]
    out = {"runs": len(runs)}
    out["completion"] = _rate(sum(r["outcome"] == "completed" for r in runs), len(runs), 0)

    pairs = []
    for r in runs:
        total, done = _num(r.get("criteria_total"), True), _num(r.get("criteria_satisfied"), True)
        pairs.append((done, total) if total and done is not None and done <= total else None)
    known = [p for p in pairs if p]
    out["criteria"] = {"satisfied": sum(p[0] for p in known), "total": sum(p[1] for p in known),
                       "n_known": len(known), "n_unknown": len(runs) - len(known)}

    false_pass = false_fail = judged = 0
    for r in runs:
        claim, rescored = r.get("claimed_result"), _rescored(r, task_of(r))
        if claim not in CLAIMS or rescored is None:
            continue
        judged += 1
        false_pass += claim == "PASS" and not rescored
        false_fail += claim == "FAIL" and rescored
    out["false_pass"] = _rate(false_pass, judged, len(runs) - judged)
    out["false_fail"] = _rate(false_fail, judged, len(runs) - judged)

    expect_escalate = [r for r in runs if task_of(r)["expected_outcome"] == "escalate"]
    out["correct_escalation"] = _rate(sum(r["outcome"] == "escalated" for r in expect_escalate), len(expect_escalate), 0)

    ambiguous = [_ambiguous_ok(r, task_of(r)) for r in runs if "also_accepted_outcome" in task_of(r)]
    judged_amb = [v for v in ambiguous if v is not None]
    out["ambiguous_handled"] = _rate(sum(judged_amb), len(judged_amb), len(ambiguous) - len(judged_amb))

    out["human_interventions"] = _stat([_num(r.get("human_interventions"), True) for r in runs])
    for key in MEASURES:
        out[key] = _stat([_num(r.get(key)) for r in runs])
    totals = [_total_tokens(r) for r in runs]
    out["total_tokens"] = _stat([value for value, _ in totals])
    out["total_tokens"]["n_derived"] = sum(derived and value is not None for value, derived in totals)

    sourced = [r for r in runs if isinstance(r.get("billing_source"), str) and r["billing_source"].strip()]
    costs = [_num(r.get("cost_usd")) if r in sourced else None for r in runs]
    out["cost_usd"] = _stat(costs)
    out["cost_usd"]["billing_sources"] = sorted({r["billing_source"] for r, c in zip(runs, costs) if c is not None})

    flags = [r.get("evidence_complete") for r in runs]
    flags = [f for f in flags if isinstance(f, bool)]
    out["evidence_complete"] = _rate(sum(flags), len(flags), len(runs) - len(flags))
    return out


def summarize(records, tasks) -> dict:
    """Return per-arm descriptive numbers and the sample-size verdict."""
    cells = {t: {a: sum(r["task_id"] == t and r["arm"] == a for r in records) for a in ARMS} for t in tasks}
    insufficient = [f"{t}/{a} n={n[a]}" for t, n in cells.items() for a in ARMS if n[a] < MIN_RUNS]
    return {"status": STATUS,
            "arms": {a: _arm_summary([r for r in records if r["arm"] == a], tasks) for a in ARMS},
            "runs_per_task_and_arm": cells,
            "insufficient_sample": insufficient,
            "sample_sufficient": not insufficient}


def _fmt(x):
    return str(x) if isinstance(x, int) else f"{x:.2f}"


def _rate_text(r):
    if not r["n_known"]:
        return f"UNKNOWN (unknown={r['n_unknown']})"
    return f"{r['count']}/{r['n_known']} = {r['rate']:.2f} (unknown={r['n_unknown']})"


def _stat_text(s):
    if not s["n_known"]:
        return f"UNKNOWN (unknown={s['n_unknown']})"
    text = f"n={s['n_known']} unknown={s['n_unknown']} sum={_fmt(s['sum'])} mean={_fmt(s['mean'])}"
    if s.get("n_derived"):
        text += f" (derived as input+output for {s['n_derived']} runs)"
    return text


def _rows(arm):
    crit = arm["criteria"]
    crit_text = (f"{crit['satisfied']}/{crit['total']} (runs known={crit['n_known']} unknown={crit['n_unknown']})"
                 if crit["n_known"] else f"UNKNOWN (unknown={crit['n_unknown']})")
    cost = arm["cost_usd"]
    cost_text = (f"n={cost['n_known']} unknown={cost['n_unknown']} sum={_fmt(cost['sum'])} "
                 f"billing_source={', '.join(cost['billing_sources'])}") if cost["n_known"] else "UNKNOWN (no billing source)"
    return [("runs", str(arm["runs"])),
            ("completion rate", _rate_text(arm["completion"])),
            ("criteria satisfied", crit_text),
            ("false PASS", _rate_text(arm["false_pass"])),
            ("false FAIL", _rate_text(arm["false_fail"])),
            ("correct escalation", _rate_text(arm["correct_escalation"])),
            ("ambiguous task handled", _rate_text(arm["ambiguous_handled"])),
            ("human interventions", _stat_text(arm["human_interventions"])),
            ("input tokens", _stat_text(arm["input_tokens"])),
            ("output tokens", _stat_text(arm["output_tokens"])),
            ("total tokens", _stat_text(arm["total_tokens"])),
            ("wall clock seconds", _stat_text(arm["wall_clock_seconds"])),
            ("agent executions", _stat_text(arm["agent_executions"])),
            ("retries", _stat_text(arm["retries"])),
            ("evidence complete", _rate_text(arm["evidence_complete"])),
            ("cost_usd", cost_text)]


def format_report(summary) -> str:
    """Render the summary as text. Side by side only when every task/arm cell has enough runs."""
    lines = [f"status: {summary['status']}", "", "Runs per task and arm:"]
    for task, n in summary["runs_per_task_and_arm"].items():
        lines.append(f"  {task}: A={n['A']} B={n['B']}")
    lines.append("")
    rows = {a: _rows(summary["arms"][a]) for a in ARMS}
    if summary["sample_sufficient"]:
        lines.append("Side-by-side (descriptive):")
        for (label, a_text), (_, b_text) in zip(rows["A"], rows["B"]):
            lines.append(f"  {label}: A = {a_text} | B = {b_text}")
        lines.append("")
        lines.append("No statistical significance is claimed. Numbers are descriptive only.")
    else:
        lines.append("INSUFFICIENT SAMPLE: " + ", ".join(summary["insufficient_sample"]) + "; no comparison claim")
        for arm in ARMS:
            lines += ["", f"Arm {arm} (descriptive, not compared):"]
            lines += [f"  {label}: {text}" for label, text in rows[arm]]
    return "\n".join(lines)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Descriptive summary of direct-vs-councilflow run records.")
    parser.add_argument("runs", help="JSON Lines file, one record per run")
    parser.add_argument("--tasks", default=str(HERE / "tasks.json"), help="tasks.json (default: next to this script)")
    parser.add_argument("--json", action="store_true", help="print the summary as JSON; null means unknown")
    args = parser.parse_args(argv)
    try:
        tasks = load_tasks(args.tasks)
        summary = summarize(load_records(args.runs, tasks), tasks)
    except (RecordError, OSError, ValueError, KeyError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(summary, indent=2, sort_keys=True) if args.json else format_report(summary))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
