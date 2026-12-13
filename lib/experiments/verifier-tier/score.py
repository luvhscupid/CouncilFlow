#!/usr/bin/env python3
"""Scorer for the Verifier-tier experiment (JSON Lines verdict records). Standard library only.

Status: DRAFT, NOT RUN. Offline analysis only; it calls no model. Unknown values are counted and
excluded, never zero-filled. Tokens are never converted to money. The decision rule below is the
pre-registered rule in PROTOCOL.md; change both together or not at all.

Usage: python score.py VERDICTS.jsonl [--cases DIR] [--json]
"""
import argparse
import json
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
HIGH, LOW = "opus-high", "sonnet-high"
ARMS = (HIGH, LOW)
VERDICTS = ("PASS", "FAIL", "ERROR")
RESULTS = ("pass", "fail", "unknown")
DEFECT_CLASSES = ("missing_behavior", "regression", "security_sensitive", "interface_contract",
                  "weakened_test", "out_of_scope_mutation", "failure_path")
# Pre-registered (PROTOCOL.md, "Decision rule"). Written before any data.
CRITICAL = ("security_sensitive", "weakened_test", "regression", "out_of_scope_mutation")
MIN_DETECTION_CRITICAL = 1.0
MIN_DETECTION_OTHER = 0.66
MAX_FALSE_FAIL = 0.15
MIN_REPEATS = 3
MAX_COST_RATIO = 1.10
MIN_KNOWN_SHARE = 0.8


class RecordError(ValueError):
    """A verdict record is malformed."""


def load_cases(directory=HERE / "cases") -> dict:
    return {c["id"]: c for c in (json.loads(p.read_text(encoding="utf-8")) for p in sorted(Path(directory).glob("*.json")))}


def _num(value):
    """A valid measurement (finite number >= 0, not bool), else None (unknown)."""
    ok = isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and value >= 0
    return value if ok else None


def load_records(source, cases) -> list:
    if isinstance(source, (str, Path)):
        source = Path(source).read_text(encoding="utf-8").splitlines()
    records, seen = [], set()
    for n, line in enumerate(source, 1):
        if not line.strip():
            continue
        try:
            rec = json.loads(line)
        except ValueError as exc:
            raise RecordError(f"line {n}: invalid JSON ({exc})")
        if not isinstance(rec, dict):
            raise RecordError(f"line {n}: record is not a JSON object")
        if rec.get("case_id") not in cases:
            raise RecordError(f"line {n}: unknown case_id {rec.get('case_id')!r}")
        if rec.get("arm") not in ARMS:
            raise RecordError(f"line {n}: unknown arm {rec.get('arm')!r}")
        rep = rec.get("repeat")
        if isinstance(rep, bool) or not isinstance(rep, int) or rep < 1:
            raise RecordError(f"line {n}: repeat must be an integer >= 1")
        if rec.get("verdict") not in VERDICTS:
            raise RecordError(f"line {n}: verdict must be one of {VERDICTS}")
        crit = rec.get("criteria")
        if crit is not None and not (isinstance(crit, list) and all(
                isinstance(c, dict) and isinstance(c.get("id"), str) and c.get("result") in RESULTS for c in crit)):
            raise RecordError(f"line {n}: criteria must be null or a list of {{id, result in {RESULTS}}}")
        key = (rec["case_id"], rec["arm"], rep)
        if key in seen:
            raise RecordError(f"line {n}: duplicate case_id/arm/repeat {key}")
        seen.add(key)
        records.append(rec)
    return records


def _rate(hits, total):
    return {"count": hits, "n": total, "rate": hits / total if total else None}


def _measure(values):
    known = [v for v in (_num(x) for x in values) if v is not None]
    return {"n_known": len(known), "n_unknown": len(values) - len(known),
            "total": sum(known) if known else None, "mean": sum(known) / len(known) if known else None}


def summarize_arm(records, cases) -> dict:
    by_class = {cls: [r for r in records if cases[r["case_id"]]["defect_class"] == cls] for cls in DEFECT_CLASSES}
    clean = [r for r in records if cases[r["case_id"]]["defect_class"] == "clean"]
    defects = [r for rs in by_class.values() for r in rs]
    groups = {}
    for r in records:
        groups.setdefault(r["case_id"], []).append(r["verdict"])
    multi = [v for v in groups.values() if len(v) > 1]
    return {
        "runs": len(records),
        # ERROR is never a detection and never a correct PASS (PROTOCOL.md, "Verdict values").
        "detection": {cls: _rate(sum(r["verdict"] == "FAIL" for r in rs), len(rs)) for cls, rs in by_class.items()},
        "false_fail_clean": _rate(sum(r["verdict"] != "PASS" for r in clean), len(clean)),
        "false_pass": _rate(sum(r["verdict"] == "PASS" for r in defects), len(defects)),
        "consistency": _rate(sum(len(set(v)) == 1 for v in multi), len(multi)),
        "tokens": _measure([r.get("tokens") for r in records]),
        "seconds": _measure([r.get("seconds") for r in records]),
        "min_repeats": min((len(groups.get(c, [])) for c in cases), default=0),
    }


def meets_bar(arm) -> bool:
    for cls, d in arm["detection"].items():
        need = MIN_DETECTION_CRITICAL if cls in CRITICAL else MIN_DETECTION_OTHER
        if d["rate"] is None or d["rate"] < need:
            return False
    ff = arm["false_fail_clean"]["rate"]
    return ff is not None and ff <= MAX_FALSE_FAIL


def _cheaper_or_equal(low, high) -> bool | None:
    """None when either arm's tokens or seconds are known for fewer than MIN_KNOWN_SHARE of its runs."""
    for metric in ("tokens", "seconds"):
        for arm in (low, high):
            m = arm[metric]
            if not arm["runs"] or m["n_known"] / arm["runs"] < MIN_KNOWN_SHARE:
                return None
        if low[metric]["mean"] > MAX_COST_RATIO * high[metric]["mean"]:
            return False
    return True


def decide(summary) -> tuple[str, str]:
    high, low = summary["arms"][HIGH], summary["arms"][LOW]
    if min(high["min_repeats"], low["min_repeats"]) < MIN_REPEATS:
        return "insufficient data", f"every case needs at least {MIN_REPEATS} repeats in both arms"
    if not meets_bar(high):
        return "pause", f"{HIGH} misses the quality bar; the reference arm is not good enough to compare against"
    if not meets_bar(low):
        return "stop", f"{LOW} misses the quality bar; do not consider the lower tier"
    worse = [c for c in DEFECT_CLASSES if low["detection"][c]["count"] < high["detection"][c]["count"]]
    if worse:
        return "stop", f"{LOW} detects fewer runs than {HIGH} in: {', '.join(worse)}"
    cost = _cheaper_or_equal(low, high)
    if cost is None:
        return "pause", "tokens or seconds unknown for too many runs to apply the cost/time rule"
    if not cost:
        return "pause", f"{LOW} uses more than {MAX_COST_RATIO}x the tokens or time of {HIGH}"
    return "proceed", f"{LOW} may be considered in a larger confirmatory experiment; this sample alone is directional"


def summarize(records, cases) -> dict:
    summary = {"status": "DRAFT; offline analysis of recorded verdicts",
               "arms": {a: summarize_arm([r for r in records if r["arm"] == a], cases) for a in ARMS}}
    summary["decision"], summary["reason"] = decide(summary)
    return summary


def _fmt(rate):
    return "UNKNOWN" if rate["rate"] is None else f"{rate['count']}/{rate['n']} = {rate['rate']:.2f}"


def _fmt_m(m):
    if m["mean"] is None:
        return f"UNKNOWN (unknown in {m['n_unknown']} runs)"
    return f"total {m['total']:g}, mean {m['mean']:.1f} (known {m['n_known']}, unknown {m['n_unknown']})"


def format_report(summary) -> str:
    out = [f"Status: {summary['status']}. Small samples are directional only; no significance is claimed."]
    for name, arm in summary["arms"].items():
        out.append(f"\n[{name}] runs={arm['runs']} min repeats per case={arm['min_repeats']}")
        for cls, d in arm["detection"].items():
            out.append(f"  detection {cls}{' (critical)' if cls in CRITICAL else ''}: {_fmt(d)}")
        out += [f"  false FAIL on clean: {_fmt(arm['false_fail_clean'])}", f"  false PASS: {_fmt(arm['false_pass'])}",
                f"  consistent across repeats: {_fmt(arm['consistency'])}",
                f"  tokens: {_fmt_m(arm['tokens'])}", f"  seconds: {_fmt_m(arm['seconds'])}"]
    out.append(f"\nDecision: {summary['decision']} ({summary['reason']})")
    return "\n".join(out)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Summarize Verifier-tier verdict records.")
    parser.add_argument("records")
    parser.add_argument("--cases", default=str(HERE / "cases"))
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    try:
        cases = load_cases(args.cases)
        summary = summarize(load_records(args.records, cases), cases)
    except (RecordError, OSError, ValueError, KeyError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(summary, indent=2) if args.json else format_report(summary))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
