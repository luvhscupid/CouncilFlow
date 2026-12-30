"""Shape validation for every JSON artifact a role or the Lead hands to cf (05-spec §3). Cross-artifact rules live in gates."""
from __future__ import annotations

import re

from .state import Refused

SCHEMAS = {"baseline": "cf3-baseline", "packet": "cf3-packet", "report": "cf3-report", "verdict": "cf3-verdict",
           "plan": "cf3-plan", "slices": "cf3-slices"}
MAJOR = 1
ID = re.compile(r"[A-Za-z0-9_.-]{1,40}")
VERDICT_KEYS = {"outcome", "nonce", "verdict", "command_meaningfulness", "skill_assessments"}
BLOCKERS = {"tool_unavailable", "wrong_criteria", "scope", "other"}


def _need(cond, msg):
    if not cond:
        raise Refused(msg)


def _text(v) -> bool:
    return isinstance(v, str) and bool(v.strip())


def _strs(v) -> bool:
    return isinstance(v, list) and all(isinstance(x, str) for x in v)


def schema(obj, kind: str) -> None:
    # Prevents: an artifact written for another cf major version being read with the wrong meaning (invariant 13).
    _need(isinstance(obj, dict), f"{kind}: expected a JSON object")
    name, got = SCHEMAS[kind], obj.get("schema")
    _need(isinstance(got, str) and got.startswith(name + "-"), f"{kind}: `schema` must be {name}-{MAJOR}")
    _need(got == f"{name}-{MAJOR}", f"{kind}: schema version {got[len(name) + 1:]} is not supported; this cf reads "
                                    f"{name}-{MAJOR}")


def rel_path(p) -> str:
    _need(isinstance(p, str) and p.strip(), "a path must be a non-empty string")
    q = p.replace("\\", "/")
    _need(not q.startswith("/") and not re.match(r"[A-Za-z]:", q), f"path {p!r} must be relative to the repository root")
    _need(".." not in q.split("/"), f"path {p!r} must not leave the repository")
    q = "/".join(x for x in q.split("/") if x not in ("", "."))
    _need(q.split("/")[0] != ".councilflow", f"path {p!r} is CouncilFlow's own folder")
    return q


def criteria(obj) -> list[dict]:
    _need(isinstance(obj, list) and obj, "criteria must be a non-empty JSON list")
    seen = set()
    for c in obj:
        _need(isinstance(c, dict) and set(c) <= {"id", "text", "command", "script", "timeout"}, f"criterion {c!r}: keys are id, "
              "text, command, script, timeout")
        _need(isinstance(c.get("id"), str) and ID.fullmatch(c["id"]), f"criterion id {c.get('id')!r} is invalid")
        _need(c["id"] not in seen, f"criterion id {c['id']} is duplicated")
        seen.add(c["id"])
        _need(_text(c.get("text")), f"criterion {c['id']}: text is required")
        _need("command" not in c or _text(c["command"]), f"criterion {c['id']}: command must be a non-empty string")
        _need("script" not in c or "command" not in c, f"criterion {c['id']}: use command or script, not both")
        _need("script" not in c or c["script"] == c["id"] + ".py", f"criterion {c['id']}: script must be named {c['id']}.py")
        _need("timeout" not in c or (type(c["timeout"]) is int and 1 <= c["timeout"] <= 3600),
              f"criterion {c['id']}: timeout must be 1..3600 seconds")
    return obj


def hides_failure(command: str) -> bool:
    """True when the command ends in a pipe, whose exit code is the last command's: `npm test | tail` passes when tests fail."""
    bare = re.sub(r"\\.|\^.|'[^']*'|\"(?:\\.|[^\"\\])*\"", " ", command)
    return "pipefail" not in command and re.search(r"(?<![|>])\|(?!\|)", bare.replace("||", "&&")) is not None


def pipe_warnings(crit: list[dict]) -> list[str]:
    return [f"{c['id']}: `{c['command'][:80]}` ends in a pipe, so only the last command's exit code counts and a failing test can look "
            "green. Drop the pipe" for c in crit if c.get("command") and hides_failure(c["command"])]


def packet(obj) -> dict:
    schema(obj, "packet")
    _need(type(obj.get("attempt")) is int, "packet: attempt must be an integer")
    _need(_text(obj.get("objective")), "packet: objective is required")
    _need(isinstance(obj.get("instructions"), str), "packet: instructions must be a string")
    _need(isinstance(obj.get("writes"), list) and obj["writes"], "packet: writes must list at least one path")
    obj["writes"] = sorted({rel_path(w) for w in obj["writes"]})
    _need(obj.get("planner") in ("used", "skipped"), "packet: planner must be used or skipped")
    _need(isinstance(obj.get("criteria_sha256"), str), "packet: criteria_sha256 is required")
    steps = obj.setdefault("steps", [])
    _need(isinstance(steps, list) and all(isinstance(s, dict) and _text(s.get("id")) and _text(s.get("text"))
                                          and isinstance(s.get("side_effect", False), bool) for s in steps),
          "packet: steps are {id, text, side_effect}")
    _need(isinstance(obj.setdefault("categories", []), list), "packet: categories must be a list")
    return obj


def report(obj) -> dict:
    schema(obj, "report")
    # Prevents: a Worker report carrying verdict fields (self-approval).
    _need(not VERDICT_KEYS & set(obj), f"report: a Worker report must not carry verdict fields "
                                       f"({', '.join(sorted(VERDICT_KEYS & set(obj)))})")
    _need(type(obj.get("attempt")) is int, "report: attempt must be an integer")
    _need(_strs(obj.get("changed_files")), "report: changed_files must be a list of paths")
    _need(_text(obj.get("summary")), "report: summary is required")
    _need(_strs(obj.setdefault("skills_read", [])), "report: skills_read must be a list of skill ids")
    _need(isinstance(obj.setdefault("evidence", {}), dict), "report: evidence must be an object")
    b = obj.setdefault("blocker", None)
    _need(b is None or (isinstance(b, dict) and b.get("kind") in BLOCKERS and isinstance(b.get("detail"), str)),
          f"report: blocker must be null or {{kind: {'|'.join(sorted(BLOCKERS))}, detail}}")
    return obj


def verdict(obj) -> dict:
    schema(obj, "verdict")
    _need(type(obj.get("attempt")) is int, "verdict: attempt must be an integer")
    _need(_text(obj.get("nonce")), "verdict: nonce is required")
    _need(obj.get("outcome") in ("PASS", "FAIL"), "verdict: outcome must be PASS or FAIL")
    crit = obj.get("criteria")
    _need(isinstance(crit, list) and all(isinstance(c, dict) and isinstance(c.get("id"), str)
                                         and c.get("result") in ("pass", "fail") and _text(c.get("basis"))
                                         for c in crit), "verdict: criteria are {id, result: pass|fail, basis}")
    cm = obj.get("command_meaningfulness")
    _need(isinstance(cm, list) and all(
        isinstance(m, dict) and isinstance(m.get("id"), str) and isinstance(m.get("meaningful"), bool)
        and m.get("would_fail_without_change") in ("yes", "no", "unclear") and _text(m.get("basis"))
        and _strs(m.get("evidence_refs")) and m["evidence_refs"] for m in cm),
        "verdict: command_meaningfulness entries are {id, meaningful, would_fail_without_change: yes|no|unclear, "
        "basis, evidence_refs (non-empty)}")
    _need(isinstance(obj.setdefault("skill_assessments", []), list), "verdict: skill_assessments must be a list")
    _need(isinstance(obj.setdefault("skill_notes", []), list), "verdict: skill_notes must be a list")
    _need(isinstance(obj.setdefault("evidence", {}), dict), "verdict: evidence must be an object")
    return obj


def plan(obj) -> dict:
    schema(obj, "plan")
    _need(type(obj.get("attempt")) is int, "plan: attempt must be an integer")
    _need(_text(obj.get("summary")), "plan: summary is required")
    _need(_strs(obj.setdefault("risks", [])), "plan: risks must be a list of strings")
    draft = obj.get("packet_draft")
    # Prevents: a sliced plan running as one big task because nobody reads slices from there.
    _need(not obj.get("slices") and not (isinstance(draft, dict) and draft.get("slices")),
          "plan: slices inside a plan are not read. Save them as their own file with `cf save-json <run> --kind slices --from <file>` "
          "(schema cf3-slices-1), then save the plan without them")
    return obj


def slices(obj) -> dict:
    schema(obj, "slices")
    items = obj.get("slices")
    _need(isinstance(items, list) and items and all(
        isinstance(s, dict) and _text(s.get("slice_id")) and _text(s.get("goal")) and _strs(s.get("writes"))
        and s.get("writes") and _strs(s.get("depends_on", [])) and _strs(s.get("criteria", [])) for s in items),
        "slices: slices are {slice_id, goal, writes (non-empty), depends_on, criteria}")
    return obj


ISSUE_KINDS = {"tool", "scope", "knowledge", "spec", "skill", "other"}
NOTED = ("plan", "report", "verdict")  # role outputs that carry issues and findings (14-think-exec-read §3)


def _note_path(p) -> str:
    """Like rel_path, but a finding may point into .councilflow/ (it describes files, it never writes them)."""
    _need(isinstance(p, str) and p.strip(), "a finding path must be a non-empty string")
    q = p.replace("\\", "/")
    _need(not q.startswith("/") and not re.match(r"[A-Za-z]:", q) and ".." not in q.split("/"),
          f"finding path {p!r} must be relative and inside the repository")
    return "/".join(x for x in q.split("/") if x not in ("", "."))


def role_notes(obj: dict, kind: str, required: bool) -> dict:
    """`issues`: what went wrong, why, what the role did instead. `findings`: where things live, for the cache."""
    # Prevents: a role that hit a wall leaving no trace for the Lead's end-of-run lessons.
    _need(not required or ("issues" in obj and "findings" in obj),
          f"{kind}: `issues` and `findings` are required (empty lists are fine): issues [{{what, why, kind, instead}}], "
          "findings [{path, note}]")
    iss = obj.setdefault("issues", [])
    _need(isinstance(iss, list) and all(isinstance(i, dict) and _text(i.get("what")) and _text(i.get("why"))
                                        and i.get("kind", "other") in ISSUE_KINDS
                                        and isinstance(i.get("instead", ""), str) for i in iss),
          f"{kind}: issues are {{what, why, kind: {'|'.join(sorted(ISSUE_KINDS))}, instead}}")
    fnd = obj.setdefault("findings", [])
    _need(isinstance(fnd, list) and all(isinstance(f, dict) and _text(f.get("note")) for f in fnd),
          f"{kind}: findings are {{path, note}}")
    obj["findings"] = [dict(f, path=_note_path(f.get("path"))) for f in fnd]
    return obj


VALIDATORS = {"report": report, "verdict": verdict, "plan": plan, "slices": slices}
