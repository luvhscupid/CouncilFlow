"""Owner stack check (14-think-exec-read §5): Headroom (+ local Kompress), Serena and ponytail before any role runs.

Only when the skills profile has a `stack` key (the Owner's personal build); the public default stays optional.
Local, deterministic checks. cf never installs or registers anything here: a session not routed through Headroom is
relaunched through the Owner's launcher; everything else pauses with the exact fix offered.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
from urllib.parse import urlparse

from . import skills as sk
from .state import Refused

NAMES = ("headroom", "kompress", "serena", "ponytail")
OFFERS = {
    "headroom": "pip install headroom-ai, then start the session through the launcher (headroom wrap claude)",
    "kompress": "set HEADROOM_KOMPRESS_BACKEND=pytorch (the launcher does) and check `headroom doctor`",
    "serena": "uv tool install -p 3.13 serena-agent; claude mcp add --scope user serena -- serena start-mcp-server "
              "--context claude-code --project-from-cwd",
    "ponytail": "install and enable the ponytail plugin in Claude Code (/plugin)",
}


def validate(obj, src: str) -> None:
    if obj is None:
        return
    if not isinstance(obj, dict) or not isinstance(obj.get("require"), list) or not set(obj["require"]) <= set(NAMES):
        raise Refused(f"{src}: stack is {{require: [{', '.join(NAMES)}], launcher}}")
    if not isinstance(obj.get("launcher", ""), str):
        raise Refused(f"{src}: stack.launcher must be a path")


def _doctor(port: int, run=subprocess.run) -> dict:
    """{check name: (status, summary)} from `headroom doctor --json`; empty when it cannot run."""
    try:
        r = run(["headroom", "doctor", "--json", "--port", str(port)], capture_output=True, text=True, timeout=60)
        return {c["name"]: (c["status"], c.get("summary", "")) for c in json.loads(r.stdout)["checks"]}
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError):
        return {}


def check(stack: dict, root: Path | None, env=None, run=subprocess.run) -> list[dict]:
    """[{item, ok, why, fix: relaunch|offer|None, offer}] for every required stack item."""
    env = os.environ if env is None else env
    req, out = stack.get("require", []), []
    port = int(env.get("HEADROOM_PORT") or 8787)
    doc = _doctor(port, run) if ("headroom" in req or "kompress" in req) and shutil.which("headroom") else {}

    def add(item, ok, why="", fix=None):
        out.append({"item": item, "ok": ok, "why": why, "fix": None if ok else fix,
                    "offer": None if ok else (OFFERS[item] if fix == "offer" else "relaunch through the stack launcher")})

    if "headroom" in req:
        url = urlparse(env.get("ANTHROPIC_BASE_URL", ""))
        routed = url.hostname in ("127.0.0.1", "localhost") and (url.port or 80) == port
        if not shutil.which("headroom"):
            add("headroom", False, "headroom CLI not on PATH", "offer")
        elif doc.get("proxy", ("fail",))[0] != "pass":
            add("headroom", False, f"Headroom proxy not running on port {port}", "relaunch")
        elif not routed:
            add("headroom", False, "this session is not routed through Headroom (ANTHROPIC_BASE_URL)", "relaunch")
        else:
            add("headroom", True)
    if "kompress" in req:
        st, summary = doc.get("kompress", ("fail", "headroom doctor did not report Kompress"))
        if env.get("HEADROOM_KOMPRESS_BACKEND", "").lower() != "pytorch":
            add("kompress", False, "HEADROOM_KOMPRESS_BACKEND is not pytorch in this session", "relaunch")
        elif st != "pass":
            add("kompress", False, f"Kompress not ready: {summary}", "offer")
        else:
            add("kompress", True)
    if "serena" in req:
        if not shutil.which("serena"):
            add("serena", False, "serena CLI not on PATH", "offer")
        elif not sk.mcp_present("serena", sk.configured_mcps(root)):
            add("serena", False, "Serena MCP server not configured for Claude Code", "offer")
        else:
            add("serena", True)
    if "ponytail" in req:
        try:
            enabled = json.loads((sk.home() / ".claude" / "settings.json").read_text(encoding="utf-8")).get(
                "enabledPlugins", {})
        except (OSError, ValueError, AttributeError):
            enabled = {}
        on = any(k.split("@", 1)[0] == "ponytail" and v for k, v in (enabled or {}).items())
        add("ponytail", on, "" if on else "ponytail plugin not enabled in ~/.claude/settings.json", "offer")
    return out


def relaunch(launcher: str, root: Path, env=None, popen=subprocess.Popen) -> dict:
    """Open a new session through the launcher with --continue; the current session must then stop."""
    env = dict(os.environ if env is None else env)
    path = Path(os.path.expanduser(launcher)) if launcher else None
    if not path or not path.is_file():
        return {"relaunched": False, "why": f"launcher not found: {launcher or '(stack.launcher not set)'}"}
    if os.name != "nt":  # shortcut: Windows only (the Owner's machine); add a terminal launcher for mac/linux when needed
        return {"relaunched": False, "why": f"automatic relaunch is Windows-only; run {path} --continue yourself"}
    env["CF_STACK_RELAUNCHED"] = "1"
    popen(["cmd", "/c", "start", "CouncilFlow", "cmd", "/k", str(path), "--continue"], cwd=str(root), env=env)
    return {"relaunched": True, "launcher": str(path)}


def run_stack(root: Path, profile: dict, fix: bool, env=None, run=subprocess.run, popen=subprocess.Popen) -> dict:
    env = os.environ if env is None else env
    st = profile.get("stack")
    if not st:
        return {"stack": None, "next_action": "the profile requires no stack; continue"}
    results = check(st, root, env, run)
    failing = [r for r in results if not r["ok"]]
    out = {"stack": st["require"], "results": results}
    if not failing:
        return dict(out, next_action="stack ready; continue")
    if fix and any(r["fix"] == "relaunch" for r in failing):
        if env.get("CF_STACK_RELAUNCHED") == "1":  # loop guard: one automatic relaunch, then the Owner decides
            return dict(out, _exit=2, next_action="already relaunched once and the stack is still not up: tell the "
                        "Owner what failed and the offered fixes; stop")
        rel = relaunch(st.get("launcher", ""), root, env, popen)
        if rel["relaunched"]:
            return dict(out, **rel, _exit=3, next_action="a new window opened through the stack with --continue: tell "
                        "the Owner to continue there and close this one; stop now")
        out["relaunch_failed"] = rel["why"]
    elif any(r["fix"] == "relaunch" for r in failing):
        return dict(out, _exit=2, next_action="run `cf stack --fix` to relaunch through the stack launcher")
    return dict(out, _exit=2, next_action="tell the Owner what is missing and the offered fixes (they change global "
                                          "config, so only with their yes); stop")
