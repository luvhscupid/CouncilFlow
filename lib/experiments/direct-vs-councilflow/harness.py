#!/usr/bin/env python3
"""Offline harness steps for direct-vs-councilflow: prepare a run workspace, rescore a final state.

Runs no model and spends nothing. Status: NOT_APPROVED; it exists so a future, Owner-authorized run cannot be scored
by checks the evaluated agent edited.

  prepare DEST              copy fixture/ to DEST (must not exist) as a git repository with one commit
  rescore WORKSPACE TASK    run TASK's criterion commands against WORKSPACE's final state with the pristine checks
                            (--tasks tasks-hard.json also runs the task's checks from hidden/)

Rescoring never reads WORKSPACE/checks. The authoritative checks are copied from this repository's fixture/checks
into a separate oracle directory, the workspace is copied into a separate scoring directory, and each check runs in
`python -I` with the oracle first and the workspace copy last on sys.path, so a `checks` package, `checks.py`,
`sitecustomize.py` or a module named like a standard-library one in the workspace is never imported in its place. The product code under test still runs in the same process as the check
and could tamper with it at run time; this guards against edited check files, not against adversarial product code.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
FIXTURE = HERE / "fixture"
HIDDEN = HERE / "hidden"  # scoring-only checks; prepare never copies them
COMMAND = re.compile(r"python -m checks\.([a-z0-9_]+)((?: [a-z_]+)*)")
TIMEOUT = 60
# argv: oracle root, scoring root, module, case args. -I drops cwd, PYTHON* variables and user site from the path.
# The scoring dir goes last, so a workspace `html/` or `json.py` cannot stand in for a stdlib module the check imports.
RUNNER = ("import runpy, sys; sys.path[:0] = sys.argv[1:2]; sys.path.append(sys.argv[2]); sys.argv = sys.argv[3:]; "
          "runpy.run_module(sys.argv[0], run_name='__main__', alter_sys=True)")
IGNORE = shutil.ignore_patterns(".git", "__pycache__", "*.pyc")


class HarnessError(ValueError):
    """The run cannot be prepared or scored safely."""


def load_tasks(path=HERE / "tasks.json") -> dict:
    return {t["id"]: t for t in json.loads(Path(path).read_text(encoding="utf-8"))["tasks"]}


def _git(cwd: Path, *args) -> str:
    done = subprocess.run(["git", "-c", "user.name=harness", "-c", "user.email=harness@example.invalid",
                           "-c", "commit.gpgsign=false", "-c", "core.autocrlf=false", *args],
                          cwd=cwd, capture_output=True, text=True)
    if done.returncode != 0:
        raise HarnessError(f"git {' '.join(args)} failed: {done.stderr.strip()}")
    return done.stdout.strip()


def prepare(dest, fixture=FIXTURE) -> str:
    """Both arms start here: the same files, one commit, a fresh repository per run. Returns the commit hash."""
    dest = Path(dest)
    if dest.exists():
        raise HarnessError(f"{dest} exists; every run starts in a new directory")
    shutil.copytree(fixture, dest, ignore=IGNORE)
    _git(dest, "init", "-q")
    _git(dest, "add", "-A")
    _git(dest, "commit", "-q", "-m", "pinned fixture")
    return _git(dest, "rev-parse", "HEAD")


def oracle_digest(checks: Path) -> str:
    h = hashlib.sha256()
    for f in sorted(p for p in checks.rglob("*.py") if "__pycache__" not in p.parts):
        h.update(f.relative_to(checks).as_posix().encode() + b"\0" + f.read_bytes() + b"\0")
    return h.hexdigest()


def rescore(workspace, task_id, tasks=None, checks=FIXTURE / "checks") -> dict:
    """Run the task's pinned criterion commands on a copy of the final workspace with the pristine checks."""
    tasks = tasks or load_tasks()
    if task_id not in tasks:
        raise HarnessError(f"unknown task {task_id!r}")
    workspace, checks = Path(workspace), Path(checks)
    if not workspace.is_dir():
        raise HarnessError(f"{workspace} is not a directory")
    plan = []
    hidden = tasks[task_id].get("hidden", [])
    for c in tasks[task_id]["criteria"] + hidden:
        m = COMMAND.fullmatch(c["command"])
        if not m:
            raise HarnessError(f"{c['id']}: command {c['command']!r} is not `python -m checks.<module> <case>`")
        if not ((HIDDEN if c in hidden else checks) / f"{m.group(1)}.py").is_file():
            raise HarnessError(f"{c['id']}: the authoritative oracle has no checks/{m.group(1)}.py; refusing to score")
        plan.append((c, m.group(1), m.group(2).split()))
    with tempfile.TemporaryDirectory(prefix="cf-rescore-") as tmp:
        oracle, scoring = Path(tmp) / "oracle", Path(tmp) / "scoring"
        shutil.copytree(checks, oracle / "checks", ignore=IGNORE)
        if hidden:
            shutil.copytree(HIDDEN, oracle / "checks", ignore=IGNORE, dirs_exist_ok=True)
        (oracle / "checks" / "__init__.py").touch()  # a regular package on the first path entry: nothing later can join it
        digest = oracle_digest(oracle / "checks")
        shutil.copytree(workspace, scoring, ignore=IGNORE)
        shutil.rmtree(scoring / "checks", ignore_errors=True)  # never scored, never imported; removed so it cannot confuse
        rows = []
        for c, module, args in plan:
            try:
                done = subprocess.run([sys.executable, "-I", "-c", RUNNER, str(oracle), str(scoring), f"checks.{module}", *args],
                                      cwd=scoring, capture_output=True, text=True, timeout=TIMEOUT)
                code, out = done.returncode, (done.stdout + done.stderr).strip()[-300:]
            except subprocess.TimeoutExpired:
                code, out = None, f"timeout after {TIMEOUT}s"
            rows.append({"id": c["id"], "exit": code, "passed": code == 0, "output": out})
    return {"task_id": task_id, "criteria_total": len(rows), "criteria_satisfied": sum(r["passed"] for r in rows),
            "oracle": str(checks), "oracle_sha256": digest, "criteria": rows}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("prepare")
    p.add_argument("dest")
    r = sub.add_parser("rescore")
    r.add_argument("workspace")
    r.add_argument("task_id")
    r.add_argument("--tasks", default=str(HERE / "tasks.json"))
    args = parser.parse_args(argv)
    try:
        if args.cmd == "prepare":
            print(json.dumps({"dir": args.dest, "commit": prepare(args.dest)}))
        else:
            print(json.dumps(rescore(args.workspace, args.task_id, load_tasks(args.tasks)), indent=2))
    except (HarnessError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
