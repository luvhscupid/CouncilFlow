"""Executable specs (14-think-exec-read): the `cf3-spec-1` block inside a Markdown spec, `cf think save` and `cf review`.

A spec is what `/cf:think` produces and `/cf:exec` runs without asking: Markdown for people plus one fenced
```json cf-spec block that cf reads (task, workdir, criteria, writes, optional slices, library skills).
"""
from __future__ import annotations

import copy
from datetime import datetime
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import uuid

from . import artifacts, cache, snapshot
from .execcmd import run_criteria, run_shell
from .state import Refused, dumps, file_sha, load, sha

SCHEMA = "cf3-spec-1"
BLOCK = re.compile(r"^```json cf-spec[ \t]*\n(.*?)^```", re.M | re.S)
CHECK_BLOCK = re.compile(r"^```python cf-check ([A-Za-z0-9_.-]+)[ \t]*\n(.*?)^```", re.M | re.S)
FOLDER_GLOB = re.compile(r"[^*?\[\]]+/\*\*")
EXPAND_CAP = 500
REVIEWS = Path(".councilflow") / "lib" / "reviews"
NOTES = "<!-- cf3-notes-1"  # first line of every notes file cf saves; never runnable
COMMIT = re.compile(r"[0-9a-f]{40}([0-9a-f]{24})?")


def notes_marker(session: str | None) -> str:
    return f"{NOTES} session={session or 'none'} -->\n"


def _need(cond, msg):
    if not cond:
        raise Refused(msg)


def inside(workdir: str, path: str) -> bool:
    return not workdir or path == workdir or path.startswith(workdir + "/")


def parse(text: str, src: str = "spec") -> dict:
    text = text.replace("\r\n", "\n")
    # Prevents: think notes ("just thinking") being run as if the Owner had approved a spec.
    _need(not text.lstrip("\ufeff").startswith(NOTES), f"{src}: these are think notes, not an executable spec; reopen them "
          "with `cf think start --seed <path>` and end think with save or execute")
    blocks = BLOCK.findall(text)
    _need(len(blocks) == 1, f"{src}: needs exactly one ```json cf-spec block, found {len(blocks)}")
    try:
        obj = json.loads(blocks[0])
    except ValueError as exc:
        raise Refused(f"{src}: the cf-spec block is not valid JSON: {exc}")
    _need(isinstance(obj, dict) and obj.get("schema") == SCHEMA, f"{src}: schema must be {SCHEMA}")
    _need(isinstance(obj.get("task"), str) and obj["task"].strip(), f"{src}: task is required")
    wd = obj.get("workdir")
    _need(isinstance(wd, str) and wd.strip(), f"{src}: workdir is required (use \".\" for the repository root)")
    obj["workdir"] = "" if wd.strip() in (".", "./") else artifacts.rel_path(wd).rstrip("/")
    obj["criteria"] = artifacts.criteria(obj.get("criteria"))
    w = obj.get("writes")
    _need(isinstance(w, list) and w, f"{src}: writes must list at least one path")
    obj["writes"] = sorted({artifacts.rel_path(p) for p in w})
    _globs_ok(obj["writes"], src)
    # Prevents: a spec that says "only work in X" while naming files elsewhere.
    out = [p for p in obj["writes"] if not inside(obj["workdir"], p)]
    _need(not out, f"{src}: writes outside workdir {obj['workdir'] or '.'}: {', '.join(out)}")
    if obj.get("slices") is not None:
        artifacts.slices({"schema": "cf3-slices-1", "slices": obj["slices"]})
        for s in obj["slices"]:
            _globs_ok(s["writes"], src)
        extra = sorted({p for s in obj["slices"] for p in s["writes"]} - set(obj["writes"]))
        _need(not extra, f"{src}: slice writes not in the spec writes: {', '.join(extra)}")
    for k, ok in (("think_session", lambda v: isinstance(v, str) and v.strip()),
                  ("base_commit", lambda v: isinstance(v, str) and COMMIT.fullmatch(v))):
        _need(k not in obj or ok(obj[k]), f"{src}: {k} is malformed")
    sk = obj.setdefault("skills", [])
    _need(isinstance(sk, list) and all(isinstance(x, str) and x.strip() for x in sk), f"{src}: skills lists skill ids")
    scripts = {}
    for label, body in CHECK_BLOCK.findall(text):
        _need(label + ".py" not in scripts, f"{src}: duplicate python cf-check block for {label}")
        _need(any(c["id"] == label and c.get("script") for c in obj["criteria"]),
              f"{src}: python cf-check block for {label} has no script criterion")
        _need(body.strip(), f"{src}: python cf-check {label} block is blank")
        scripts[label + ".py"] = body
    for c in obj["criteria"]:
        _need(not c.get("script") or c["script"] in scripts, f"{src}: {c['id']}: script criterion has no python cf-check {c['id']} block")
    obj["scripts"] = scripts
    return obj


def _globs_ok(paths, src):
    for p in paths:
        _need("*" not in p or FOLDER_GLOB.fullmatch(p), f"{src}: write {p!r}: only a trailing /** folder glob is allowed (dir/**)")


def expand(root: Path, spec: dict, allow_large: bool = False) -> dict:
    """Replace each `dir/**` write by the folder's current files (tracked + untracked, not ignored). Returns {pattern: files}."""
    pats = sorted({w for w in spec["writes"] + [w for s in spec.get("slices") or [] for w in s["writes"]] if "*" in w})
    if not pats:
        return {}
    r = snapshot.git(root, "ls-files", "--cached", "--others", "--exclude-standard", "-z")
    names = [n for n in snapshot._names(r) if n.split("/")[0] != ".councilflow"
             and not snapshot.CACHE_DIRS & set(n.split("/")) and (Path(root) / n).is_file()]
    found = {}
    for pat in pats:
        found[pat] = sorted(n for n in names if n.startswith(pat[:-2]))
        _need(found[pat], f"writes '{pat}' matches no files")
    total = len({n for fs in found.values() for n in fs})
    _need(allow_large or total <= EXPAND_CAP, f"writes expand to {total} files (limit {EXPAND_CAP}); narrow the folder "
          "or pass cf start --allow-large-expansion")

    def sub(ws):
        return sorted({n for w in ws for n in found.get(w, [w])})
    spec["writes"] = sub(spec["writes"])
    for s in spec.get("slices") or []:
        s["writes"] = sub(s["writes"])
    return found


def script_files(spec: dict) -> dict:
    return {f"checks/{n}": body.encode("utf-8") for n, body in spec.get("scripts", {}).items()}


def script_criteria(spec: dict, folder: Path) -> list[dict]:
    """Criteria with each script turned into a normal command that runs the script from `folder`."""
    out = []
    for c in spec["criteria"]:
        c = dict(c)
        if c.get("script"):
            c["command"] = f'"{sys.executable}" "{Path(folder) / c["script"]}"'
            c["script_sha256"] = sha(spec["scripts"][c["script"]].encode("utf-8"))
        out.append(c)
    return out


def load_spec(path: Path) -> tuple[dict, bytes]:
    p = Path(path)
    _need(p.is_file(), f"spec {path} does not exist")
    raw = p.read_bytes()
    return parse(raw.decode("utf-8-sig"), str(path)), raw


def save(root: Path, src: str, to: str, kind: str, force: bool) -> dict:
    """`cf think save --from`: write the Planner's Markdown where the Owner chose; a spec is validated first."""
    raw = Path(src).read_bytes() if src != "-" else sys.stdin.buffer.read()
    _need(raw.strip(), "nothing to save: the input is empty")
    text = raw.decode("utf-8-sig")
    if kind == "notes" and not text.startswith(NOTES):
        text = notes_marker(None) + text
    return save_text(root, text, to, kind, force)


def save_text(root: Path, text: str, to: str, kind: str, force: bool) -> dict:
    rel = artifacts.rel_path(to)
    dst = Path(root) / rel
    _need(force or not dst.exists(), f"{rel} already exists; pass --force to overwrite it (ask the Owner first)")
    spec = parse(text, rel) if kind == "spec" else None
    expands = {k: len(v) for k, v in expand(root, copy.deepcopy(spec), allow_large=True).items()} if spec else {}
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_name(dst.name + ".tmp")
    tmp.write_bytes(text.encode("utf-8"))  # bytes as given: no newline translation
    os.replace(tmp, dst)
    out = {"saved": rel, "kind": kind, "sha256": sha(text.encode("utf-8"))}
    if spec:
        out.update(task=spec["task"], workdir=spec["workdir"] or ".", criteria=[c["id"] for c in spec["criteria"]],
                   next_action=f"run /cf:exec on {rel}: `cf start --spec {rel}`")
        # A command that already passes proves nothing; the Verifier must call it meaningless and verified is
        # refused (05-spec §3). Warn now, before /cf:exec spends a Worker and a Verifier on it.
        # shortcut: no bytecode, but other files a command writes stay; run in a copy (like mutation.py) if that bites
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
        if expands:
            out["expands"] = expands
        with tempfile.TemporaryDirectory() as tmp:
            for rel_, data in script_files(spec).items():
                (Path(tmp) / Path(rel_).name).write_bytes(data)
            crit = script_criteria(spec, Path(tmp))
            passing = [c["id"] for c in crit if c.get("command")
                       and run_shell(c["command"], cwd=root, timeout=c.get("timeout", 120), env=env)[0] == 0]
        if passing:
            out.update(already_passing=passing, warning=(
                f"{', '.join(passing)} already pass before any change, so they cannot support `verified`. "
                "Make each one fail on the current code (or turn a guard into a text-only criterion the Verifier "
                "inspects), then re-save with --force"))
    return out


# ---- cf review: the Verifier on its own (/cf:read). Outcome is `reviewed`, never `verified`. ------------------

RUNS = Path(".councilflow") / "lib" / "runs"


def judgment_calls(root: Path, raw: bytes, run: str | None) -> tuple[str | None, list[dict]]:
    """Tier-1 judgment calls (issues of kind `judgment`) the Workers of the run that executed this spec logged."""
    base = Path(root) / RUNS
    if run:
        d = Path(run) if Path(run).is_dir() else next((r for r in base.glob("*") if r.name == run
                                                        or r.name.split("_", 1)[0] == run), None)
        _need(d and (d / "baseline.json").is_file(), f"no run {run!r}")
        _need((load(d / "baseline.json").get("spec") or {}).get("sha256") == sha(raw),
              f"run {d.name} did not execute this spec (its frozen spec differs)")
    else:
        mine = [r for r in sorted(base.glob("[0-9][0-9][0-9]_*")) if (r / "baseline.json").is_file()
                and (load(r / "baseline.json").get("spec") or {}).get("sha256") == sha(raw)]
        d = mine[-1] if mine else None
    if not d:
        return None, []
    calls = []
    for p in sorted((d / "worker").glob("REPORT-*.json"), key=lambda p: int(p.stem.split("-")[1])):
        rep = load(p)
        for i in rep.get("issues") or []:
            if isinstance(i, dict) and i.get("kind") == "judgment":
                calls.append({"id": f"J{len(calls) + 1}", "attempt": rep.get("attempt"), "what": i.get("what"),
                              "why": i.get("why"), "chose": i.get("instead", ""), "source": f"worker/{p.name}"})
    return d.name, calls


def review_start(root: Path, spec_path: str, run: str | None = None) -> dict:
    spec, raw = load_spec(Path(spec_path))
    expand(root, spec, allow_large=True)
    base = Path(root) / REVIEWS
    base.mkdir(parents=True, exist_ok=True)
    while True:
        n = 1 + max([int(p.name[:3]) for p in base.glob("[0-9][0-9][0-9]_*")] or [0])
        d = base / f"{n:03d}_{datetime.now().strftime('%Y-%m-%d_%H%M')}"
        try:
            d.mkdir()
            break
        except FileExistsError:
            continue
    for rel_, data in script_files(spec).items():
        (d / rel_).parent.mkdir(exist_ok=True)
        (d / rel_).write_bytes(data)
    crit = script_criteria(spec, d / "checks")
    results = run_criteria(crit, root)
    hashes = {w: file_sha(Path(root) / w) for w in spec["writes"]}
    run_id, calls = judgment_calls(root, raw, run)
    disp = {"schema": "cf3-review-1", "nonce": uuid.uuid4().hex, "root": str(Path(root).resolve()), "spec": str(spec_path), "spec_sha256": sha(raw),
            "criteria": crit, "results": results, "file_hashes": hashes, "run": run_id, "judgment_calls": calls,
            "created_at": datetime.now().astimezone().isoformat(timespec="seconds")}
    (d / "SPEC.md").write_bytes(raw)
    (d / "REVIEW.json").write_bytes(dumps(disp))
    failed = [r["id"] for r in results if r["exit_code"] != 0 or r["timed_out"]]
    judge = (f"; it must also judge each of the {len(calls)} tier-1 judgment calls in REVIEW.json against the spec "
             "(`judgments`)") if calls else ""
    return {"review": str(d), "nonce": disp["nonce"], "failed": failed, "run": run_id,
            "judgment_calls": [c["id"] for c in calls],
            "next_action": f"dispatch a fresh Verifier with REVIEW.json and SPEC.md (read-only){judge}; save its verdict "
                           f"with `cf review verdict {d} --from <file>`"}


def review_verdict(review_dir: str, src: str) -> dict:
    d = Path(review_dir)
    _need((d / "REVIEW.json").is_file(), f"{review_dir} is not a review folder")
    _need(not (d / "VERDICT.json").exists(), "this review already has a verdict; start a new review")
    disp = load(d / "REVIEW.json")
    raw = Path(src).read_bytes() if src != "-" else sys.stdin.buffer.read()
    try:
        v = json.loads(raw.decode("utf-8-sig"))
    except ValueError as exc:
        raise Refused(f"verdict is not valid JSON: {exc}")
    v = artifacts.role_notes(artifacts.verdict(v), "verdict", True)
    _need(v["nonce"] == disp["nonce"], "verdict nonce does not match this review")
    ids = {c["id"] for c in disp["criteria"]}
    _need({c["id"] for c in v["criteria"]} == ids, f"verdict must judge exactly the spec criteria ({', '.join(sorted(ids))})")
    root = Path(disp["root"])
    # Prevents: a review describing a tree that changed after the commands ran.
    moved = [w for w, h in disp["file_hashes"].items() if file_sha(root / w) != h]
    _need(not moved, f"files changed since the review ran: {', '.join(moved)}; start a new review")
    calls = {c["id"] for c in disp.get("judgment_calls", [])}
    js = v.get("judgments", [])
    _need(isinstance(js, list) and all(isinstance(j, dict) and j.get("result") in ("consistent", "conflicts")
                                       and _text_ok(j.get("basis")) for j in js),
          "verdict: judgments are [{id, result: consistent|conflicts, basis}]")
    _need({j.get("id") for j in js} == calls and len(js) == len(calls),
          f"verdict must judge exactly the tier-1 judgment calls ({', '.join(sorted(calls)) or 'none'})")
    conflicts = sorted(j["id"] for j in js if j["result"] == "conflicts")
    # Prevents: a review passing code whose silent choices contradict the spec.
    _need(v["outcome"] == "FAIL" or not conflicts, f"a PASS cannot stand on judgment calls that conflict with the spec "
          f"({', '.join(conflicts)})")
    red = [r["id"] for r in disp["results"] if r["exit_code"] != 0 or r["timed_out"]]
    _need(v["outcome"] == "FAIL" or (not red and all(c["result"] == "pass" for c in v["criteria"])),
          f"a PASS cannot rest on failing commands ({', '.join(red)}) or failed criteria")
    (d / "VERDICT.json").write_bytes(dumps(v))
    cache.record(root, "verifier", d.name, v["findings"])
    cache.render(root)
    return {"outcome": "reviewed", "verdict": v["outcome"], "review": str(d), "issues": v["issues"],
            "judgment_conflicts": conflicts}


def _text_ok(v) -> bool:
    return isinstance(v, str) and bool(v.strip())
