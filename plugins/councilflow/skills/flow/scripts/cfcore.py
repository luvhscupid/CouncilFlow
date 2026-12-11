"""CouncilFlow core: run-directory paths, hashing, JSON files, the run log, the pinned baseline and the router call.

Standard library only. Every other cf module builds on this one; it imports none of them."""
from __future__ import annotations

import contextlib
import hashlib
import json
import os
from pathlib import Path, PureWindowsPath
import re
import sys
import time

HERE = Path(__file__).resolve().parent

import cfcaps  # noqa: E402
from cfmutation import has_cmd as _has_cmd  # noqa: E402


WORKER_TIERS = {("opus", "high"), ("opus", "medium"), ("sonnet", "high"), ("sonnet", "medium")}

TIER_RANK = {("sonnet", "medium"): 0, ("sonnet", "high"): 1, ("opus", "medium"): 2, ("opus", "high"): 3}

# Headroom leaves markers like "[N items compressed ... hash=abc]"; criteria must never be compressed.
# headroom-ai 0.45 writes `<<ccr:<hex>,<type>,<size>>>`; older builds wrote "[N items compressed ... hash=abc]"
COMPRESSED = re.compile(r"compressed[^\]\n]*hash=|hash=[0-9a-f]{8,}|<<ccr:[0-9a-f]{6,}", re.I)

PACKET_FIELDS = ("task_id", "attempt", "objective", "context", "instructions", "files", "constraints",
                 "criteria", "expected_output", "tests", "decisions", "worker")

VERBATIM = ("objective", "instructions", "files", "constraints", "criteria", "tests")

CRITERION_KEYS = {"id", "text", "command", "check", "timeout"}  # `check` is advisory prose, not pinned; `timeout` is pinned

TASK_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}")

BASES = ("observed", "inference", "missing", "contradictory", "unverified_claim")  # per-criterion evidence basis (required, task 1.5)

NO_PASS_BASES = ("missing", "contradictory", "unverified_claim")

VERDICT_SCHEMA = "cf-verdict-2"  # recorded in each dispatch: verdicts answering it need a basis on every criterion result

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


def route(tags: str, config_path: Path = HERE.parent / "routes.json", engine: str = "aurelio") -> dict:
    """Route tags to tiers with the Aurelio semantic router. Any other engine name is an error; there is no fallback."""
    if engine == "aurelio":
        reg_cap = cfcaps.by_id(cfcaps.load_registry(), "semantic-router")
        r = cfcaps.route_aurelio(tags, reg_cap, Path(config_path))
        out = {"engine": r["engine"], "fallback": False, "status": r["status"], "route": r["route"], "confidence": r["confidence"],
               "route_config_sha256": file_sha(config_path), "input_sha256": _sha(tags.encode("utf-8")),
               "worker_floor": None, "verifier": None}
        if r["status"] == "MATCHED":
            m = r["metadata"]
            out["worker_floor"] = {"model": m["worker_model"], "effort": m["worker_effort"]}
            out["verifier"] = {"model": m["verifier_model"], "effort": m["verifier_effort"]}
        return out
    raise ValueError(f"unknown routing engine {engine!r}")


def _text(v) -> bool:
    return isinstance(v, str) and bool(v.strip())


MAX_ATTEMPTS = 3  # the default; a run pins its own at `cf.py start --max-attempts N` (plan task 2.2)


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


CF_EVENTS = ("start", "dispatch", "verdict", "end")  # lifecycle events only cf.py writes; `log` refuses them (plan task 2.1)


def _ended(runs: Path, task: str) -> str | None:
    """The outcome of the task's cf-written end event in the runs log, or None while it is open."""
    if not Path(runs).is_file():
        return None
    ends = [e for e in _events(runs) if e.get("task_id") == task and e.get("event") == "end"]
    return ends[0].get("outcome") or "unknown" if ends else None


def _cf_event(d: Path, event: dict) -> None:
    """Append a lifecycle event for run directory d to its runs log (d.parent/runs.jsonl, where `cf.py start` put it)."""
    log = Path(d).parent / "runs.jsonl"
    if log.is_file():
        _append_event(log, {"task_id": Path(d).name, **event, "source": "cf"})


def _norm(p) -> str:
    p = str(p).replace("\\", "/")
    while p.startswith("./"):
        p = p[2:]
    return p


def _tier(packet: dict, role: str) -> dict:
    t = ((packet.get("route") or {}).get("verifier") if role == "verifier" else None) or packet["worker"]
    return {"model": t["model"], "effort": t["effort"]}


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
def max_attempts(base: dict) -> int:
    """The attempt limit pinned in baseline.json at start (3 for a baseline written before the pin existed)."""
    n = base.get("max_attempts", MAX_ATTEMPTS)
    return n if isinstance(n, int) and not isinstance(n, bool) and 1 <= n <= 10 else MAX_ATTEMPTS


def write_baseline(d: Path, task_id: str, criteria, attempts: int = MAX_ATTEMPTS) -> tuple[dict, bool]:
    pinned = pin_criteria(criteria)
    base = {"schema": "cf-baseline-1", "task_id": task_id, "criteria": pinned,
            "criteria_sha256": _sha(canonical_criteria(pinned)), "max_attempts": attempts}
    f = d / "baseline.json"
    if f.exists():
        old = _load(f)
        if {k: v for k, v in old.items() if k != "max_attempts"} != {k: v for k, v in base.items() if k != "max_attempts"}:
            raise ValueError("baseline already pinned with different criteria; criteria are fixed for the task")
        if max_attempts(old) != attempts:
            raise ValueError(f"baseline already pinned with max_attempts {max_attempts(old)}; the limit is fixed at start")
        return old, False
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
        limits = [e["max_attempts"] for e in _events(log) if e.get("task_id") == base["task_id"]
                  and e.get("event") == "start" and "max_attempts" in e]
        if any(m != max_attempts(base) for m in limits):
            raise ValueError("baseline.json does not match the max_attempts the runs log recorded at start")
    return base


# ---- capability evidence: four separate states per role and capability, read from files that already exist
def _try(path) -> dict | None:
    try:
        return _load(path)
    except (OSError, ValueError):
        return None


def _run_root(d: Path) -> str:
    """The repository a run works in: start-snapshot.json's root, else the current directory."""
    return str((_try(Path(d) / "start-snapshot.json") or {}).get("root") or Path.cwd().resolve())


def _load_or_empty(path) -> dict:
    try:
        data = _load(path)
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _claimed(path):
    """The `verdict` value a role file claims, stripped and upper-cased (so "fail " counts as FAIL), or None; never raises
    (an unparseable file claims nothing)."""
    v = _load_or_empty(path).get("verdict")
    return v.strip().upper() if isinstance(v, str) else None


LEDGER = "verdicts.jsonl"  # append-only record of every verdict file `cf.py save-json` wrote or `cf.py next` saw claim FAIL


def _ledger_append(d: Path, entry: dict) -> None:
    f = Path(d) / LEDGER
    with _locked(f):
        with open(f, "a", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps(entry, sort_keys=True) + "\n")


def _ledger(d: Path) -> list[dict]:
    try:
        lines = (Path(d) / LEDGER).read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return []
    out = []
    for line in lines:
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if isinstance(e, dict) and isinstance(e.get("attempt"), int) and isinstance(e.get("sha256"), str):
            out.append(e)
    return out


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


# ---- Stage 3: classification, preflight, bundles, evidence (rules live in cfcaps and capabilities.json)
def _write_json(path: Path, data) -> None:
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


def _registry(path=None) -> dict:
    return cfcaps.load_registry(path)


def _fail(errors) -> int:
    print(json.dumps({"valid": False, "errors": errors}, indent=2), file=sys.stderr)
    return 2
