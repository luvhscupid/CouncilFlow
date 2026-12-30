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
from .state import Refused, dumps, load, sha

SCHEMA = "cf3-spec-1"
BLOCK = re.compile(r"^```json cf-spec[ \t]*\n(.*?)^```", re.M | re.S)
CHECK_BLOCK = re.compile(r"^```python cf-check ([A-Za-z0-9_.-]+)[ \t]*\n(.*?)^```", re.M | re.S)
FOLDER_GLOB = re.compile(r"[^*?\[\]]+/\*\*")
EXPAND_CAP = 500
REVIEWS = Path(".councilflow") / "lib" / "reviews"


def _need(cond, msg):
    if not cond:
        raise Refused(msg)


def inside(workdir: str, path: str) -> bool:
    return not workdir or path == workdir or path.startswith(workdir + "/")


def parse(text: str, src: str = "spec") -> dict:
    text = text.replace("\r\n", "\n")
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
    """`cf think save`: write the Planner's Markdown where the Owner chose; a spec is validated first."""
    raw = Path(src).read_bytes() if src != "-" else sys.stdin.buffer.read()
    _need(raw.strip(), "nothing to save: the input is empty")
    text = raw.decode("utf-8-sig")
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
                   next_action=f"run it in exec mode (/cf-exec; /cf:exec in the plugin): `cf start --spec {rel}`")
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
            piped = artifacts.pipe_warnings(crit)
            if piped:
                out["warnings"] = piped
            passing = [c["id"] for c in crit if c.get("command")
                       and run_shell(c["command"], cwd=root, timeout=c.get("timeout", 120), env=env)[0] == 0]
        if passing:
            out.update(already_passing=passing, warning=(
                f"{', '.join(passing)} already pass before any change, so they cannot support `verified`. "
                "Join a guard to the new test in one criterion, `<new test> && <old tests>`, or make each one fail on the current "
                "code (or turn it into a text-only criterion the Verifier inspects), then re-save with --force"))
    return out


# ---- cf review: the Verifier on its own (/cf:read). Outcome is `reviewed`, never `verified`. ------------------

def review_start(root: Path, spec_path: str) -> dict:
    spec, raw = load_spec(Path(spec_path))
    expand(root, spec, allow_large=True)
    snapshot.keep_out_of_commits(root)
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
    # Detect (never undo) repository changes made by a criterion command, per criterion; each snapshot is the next baseline.
    snap, _ = snapshot.take(Path(root))
    results, mutations = [], []
    for c in [c for c in crit if c.get("command")]:
        results += run_criteria([c], root)
        after, _ = snapshot.take(Path(root))
        paths, ih = snapshot.changes_since_start(Path(root), snap), snapshot.index_head_problems(Path(root), snap)
        if paths or ih:
            mutations.append({"id": c["id"], "paths": paths, "index_head": ih})
        snap = after
    hashes = {w: snapshot.content_id(root, w) for w in spec["writes"]}
    disp = {"schema": "cf3-review-1", "nonce": uuid.uuid4().hex, "root": str(Path(root).resolve()), "spec": str(spec_path), "spec_sha256": sha(raw),
            "criteria": crit, "results": results, "file_hashes": hashes, "mutations": mutations,
            "created_at": datetime.now().astimezone().isoformat(timespec="seconds")}
    (d / "SPEC.md").write_bytes(raw)
    (d / "REVIEW.json").write_bytes(dumps(disp))
    failed = [r["id"] for r in results if r["exit_code"] != 0 or r["timed_out"]]
    mutated = [m["id"] for m in mutations]
    note = (f" WARNING: the criterion commands {', '.join(mutated)} changed the repository; nothing was reverted and a PASS "
            "verdict will be refused. Review the changes yourself.") if mutated else ""
    return {"review": str(d), "nonce": disp["nonce"], "failed": failed, "mutated": mutated,
            "next_action": "dispatch a fresh Verifier with REVIEW.json and SPEC.md (read-only); save its verdict with "
                           f"`cf review verdict {d} --from <file>`" + note}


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
    ids, got = [c["id"] for c in disp["criteria"]], [c["id"] for c in v["criteria"]]
    _need(sorted(got) == sorted(ids), f"verdict must judge every criterion exactly once ({', '.join(ids)})")
    root = Path(disp["root"])
    # Prevents: a review describing a tree that changed after the commands ran.
    moved = [w for w, h in disp["file_hashes"].items() if snapshot.content_id(root, w) != h]
    _need(not moved, f"files changed since the review ran: {', '.join(moved)}; start a new review")
    red = [r["id"] for r in disp["results"] if r["exit_code"] != 0 or r["timed_out"]]
    _need(v["outcome"] == "FAIL" or (not red and all(c["result"] == "pass" for c in v["criteria"])),
          f"a PASS cannot rest on failing commands ({', '.join(red)}) or failed criteria")
    mut = [m["id"] for m in disp.get("mutations", [])]
    _need(v["outcome"] == "FAIL" or not mut,
          f"a PASS cannot rest on a review whose commands changed the repository ({', '.join(mut)}); "
          "review the changes, nothing was reverted")
    (d / "VERDICT.json").write_bytes(dumps(v))
    cache.record(root, "verifier", d.name, v["findings"])
    cache.render(root)
    return {"outcome": "reviewed", "verdict": v["outcome"], "review": str(d), "issues": v["issues"]}
