"""What mutation evidence (mutation-a<N>.json) means for a packet. Pure: cf.py reads the files and runs the probe."""
from __future__ import annotations

from typing import NamedTuple


class Evidence(NamedTuple):
    errors: list    # what is wrong with the mutation file itself
    unproven: dict  # command criterion id -> {"discriminates", "reason"}; a PASS on it needs regression_guard


def has_cmd(c: dict) -> bool:
    return isinstance(c.get("command"), str) and bool(c["command"].strip())


def classify(row: dict) -> str:
    d = row.get("discriminates")
    return "discriminating" if d is True else "non_discriminating" if d is False else "inconclusive"


def _row_consistent(r: dict) -> bool:
    """discriminates is true/false only when the control run exited 0 and the reverted run exited; otherwise null."""
    control, base, d = r.get("control_exit", 0), r.get("baseline_exit"), r.get("discriminates")
    want = (base != 0) if control == 0 and isinstance(base, int) else None
    # legacy rows (no control run recorded) stored a timeout as baseline_exit null with discriminates false
    legacy = "control_exit" not in r and base is None and d is False
    if want and "new_files_kept_exit" in r:  # the revert discriminated only if keeping the base-absent files still fails
        k = r["new_files_kept_exit"]
        want = True if isinstance(k, int) and k != 0 else None
    if want and "code_only_exit" in r:  # the change discriminated only if reverting the code alone still fails
        k = r["code_only_exit"]
        want = False if k == 0 else True if isinstance(k, int) else None
    guard = r.get("needs_guard", False)
    return (d is want or legacy) and isinstance(guard, bool) and (not guard or d is None)


def _file_errors(m: dict, packet: dict, n: int, packet_sha: str, report_sha: str) -> list[str]:
    errors = []
    status = m.get("status")
    if m.get("schema") != "cf-mutation-1" or status not in ("ran", "unavailable", "error"):
        errors.append("mutation result is malformed (schema/status)")
    if m.get("task_id") != packet["task_id"] or m.get("attempt") != n:
        errors.append("mutation result task_id/attempt must match the packet")
    if m.get("packet_sha256") != packet_sha or m.get("report_sha256") != report_sha:
        errors.append("mutation result is stale: the packet or report changed after it ran")
    rows, want = m.get("criteria"), [c["id"] for c in packet["criteria"] if has_cmd(c)]
    if status in ("unavailable", "error"):
        if not str(m.get("reason", "")).strip():
            errors.append(f"an {status} mutation result must state its reason")
    elif not isinstance(rows, list) or [r.get("id") if isinstance(r, dict) else None for r in rows] != want:
        errors.append("mutation result must list every command criterion once, in packet order")
    elif any(not _row_consistent(r) for r in rows):
        errors.append("mutation result rows contradict their control/baseline exit codes")
    elif any(r.get("discriminates") is None and not str(r.get("reason", "")).strip() for r in rows):
        errors.append("an inconclusive mutation row (discriminates null) must state its reason")
    return errors


def evaluate(m: dict | None, packet: dict, n: int, packet_sha: str, report_sha: str, read_error: str = "") -> Evidence:
    """Fail closed. `m` is None when the file could not be read (`read_error` says why). A file with any problem,
    or a probe that errored or was unavailable (the Worker can cause that: a broken .git, a rewritten HEAD), proves
    nothing about any command. Otherwise every row that did not discriminate is unproven."""
    errors = [read_error or "mutation file is missing"] if m is None else _file_errors(m, packet, n, packet_sha, report_sha)
    status = None if errors else m["status"]
    if status == "ran":
        return Evidence(errors, {r["id"]: r for r in m["criteria"] if classify(r) != "discriminating"})
    why = f"the mutation file is unusable: {errors[0]}" if errors else \
        f"the mutation check {'could not execute' if status == 'error' else 'was unavailable'}: {m.get('reason')}"
    return Evidence(errors, {c["id"]: {"discriminates": None, "reason": why} for c in packet["criteria"] if has_cmd(c)})


def blocked(evidence: Evidence, guarded: set, name: str) -> dict:
    """Unproven criteria the Verifier did not set regression_guard on: id -> why a PASS is refused."""
    out = {}
    for cid, row in evidence.unproven.items():
        if classify(row) == "non_discriminating" and row.get("code_only_exit") == 0 and row.get("code_changed"):
            # the Worker changed code, and its test passes without that code: the command proves nothing about the code
            out[cid] = (f"criterion {cid}: {row.get('reason')} ({name}), so the command proves nothing about the code "
                        "change, and a regression guard cannot stand in for that: the fix needs a test that fails "
                        "without it")
            continue
        if cid in guarded:
            continue
        if classify(row) == "non_discriminating" and row.get("code_only_exit") == 0:
            out[cid] = (f"criterion {cid}: {row.get('reason')} ({name}), so its command cannot show that any code "
                        "works; a PASS stands only if the task asked for tests alone (command_assessments "
                        "regression_guard: true, with a reason that says so)")
        elif classify(row) == "non_discriminating":
            out[cid] = (f"criterion {cid}: its command also passes with the change reverted ({name}), so it "
                        "cannot show the change; a PASS needs command_assessments regression_guard: true with a reason")
        else:
            out[cid] = (f"criterion {cid}: its mutation check is inconclusive ({name}: {row.get('reason')}), so it is "
                        "unproven against the change; a PASS needs command_assessments regression_guard: true with a reason")
    return out


def summary(m: dict | None, verdict: dict | None = None, packet: dict | None = None) -> dict | None:
    """Per-row outcome counts for the Owner. `outcome` is all_discriminating only when every row discriminates.
    Pass the packet: when the probe did not run, each of its command criteria needs a guard."""
    if not isinstance(m, dict):
        return None
    rows = [r for r in m.get("criteria") or [] if isinstance(r, dict)] if isinstance(m.get("criteria"), list) else []
    kinds = [classify(r) for r in rows]
    out = {"status": m.get("status"), "reason": m.get("reason"), "rows": len(rows),
           **{k: kinds.count(k) for k in ("discriminating", "non_discriminating", "inconclusive")}}
    out["needs_regression_guard"] = out["rows"] - out["discriminating"]
    if m.get("status") != "ran":
        out["needs_regression_guard"] = max(sum(map(has_cmd, packet["criteria"])) if packet else 0, out["rows"])
        out["outcome"] = m.get("status") if m.get("status") in ("unavailable", "error") else "malformed"
    else:
        out["outcome"] = "inconclusive" if out["inconclusive"] else "non_discriminating" if out["non_discriminating"] \
            else "all_discriminating"
    assess = verdict.get("command_assessments") if isinstance(verdict, dict) else None
    out["guarded"] = sorted(a["id"] for a in assess if isinstance(a, dict) and isinstance(a.get("id"), str)
                            and a.get("regression_guard") is True) if isinstance(assess, list) else []
    return out
