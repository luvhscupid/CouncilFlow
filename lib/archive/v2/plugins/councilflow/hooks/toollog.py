"""PostToolUse(Failure) hook: append which tool a CouncilFlow role called to the active run's tool-log.jsonl, plus the
main session's (agent "lead") mcp__headroom__headroom_compress calls.

Records the tool name only, never inputs or outputs. It never blocks or fails a tool call: any problem means no log line.
"""
import json
import os
from pathlib import Path
import sys
import time


TAIL = 256 * 1024  # shortcut: a run whose start is more than 256 KiB of events back is not found; widen if runs get that long


def active_run(start: Path) -> Path | None:
    for root in (start, *start.parents):
        log = root / ".councilflow/v2/runs.jsonl"
        if not log.is_file():
            continue
        open_runs = []
        with open(log, "rb") as f:  # the log only grows; the active run's start is near the end
            size = f.seek(0, 2)
            f.seek(max(0, size - TAIL))
            lines = f.read().decode("utf-8", "replace").splitlines()[1 if size > TAIL else 0:]  # drop the cut line
        for line in lines:
            try:
                e = json.loads(line)
                task, event = e["task_id"], e["event"]
            except (ValueError, KeyError, TypeError):
                continue
            if event in ("start", "end"):
                open_runs = [t for t in open_runs if t != task] + ([task] if event == "start" else [])
        # shortcut: with several open runs the latest start wins; concurrent runs in one repo need a per-session binding
        task = open_runs[-1] if open_runs else None
        if not isinstance(task, str) or task == ".." or Path(task).name != task:
            return None
        d = log.parent / task
        return d if (d / "baseline.json").is_file() else None
    return None


def main() -> None:
    e = json.load(sys.stdin)
    agent = e.get("agent_type")
    if agent is None and e.get("tool_name") == "mcp__headroom__headroom_compress":
        agent = "lead"  # the main session; only its compression call is recorded, `resolve --role worker` needs it
    elif not str(agent).startswith("councilflow:flow-"):  # a subagent named "lead" must not pass as the Lead
        return
    # the session's working directory first: CLAUDE_PROJECT_DIR can sit above the repository (a monorepo or parent folder)
    d = None
    for start in (e.get("cwd"), os.environ.get("CLAUDE_PROJECT_DIR")):
        if start and d is None:
            d = active_run(Path(start).resolve())
    if d is None:
        return
    rec = {"ts": round(time.time(), 3), "session": e.get("session_id"), "agent": agent, "tool": e["tool_name"],
           "ok": e.get("hook_event_name") == "PostToolUse"}
    with open(d / "tool-log.jsonl", "a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(rec) + "\n")


if __name__ == "__main__":
    try:
        main()
    except Exception:  # telemetry must never disturb a tool call
        pass
