"""CouncilFlow live dashboard: a read-only, animated terminal view of a run log.

  cfdash.py LOG [--once] [--no-color] [--width N] [--height N] [--reduced-motion] [--follow]

LOG is the JSONL written by cf.py (normally .councilflow/v2/runs.jsonl). In a run whose start event cf.py wrote, stage
state comes only from events cf.py wrote itself ("source": "cf"); any other dispatch or verdict line is shown as
claimed, and the Lead's `usage` figures (tokens, seconds) are shown but never move a stage. It follows the latest
task_id. Only values present in the log are shown as facts. The active role and the progress figure are
derived from the event order and labelled `inferred`; anything the log does not carry reads `not logged`.
This file opens files for reading only and never touches the run directory. Standard library only.

Units (kept apart on purpose):
  STATE   pure     events -> State                       reduce_events, find_objective
  COMPOSE pure     State, now, t, size, colour -> lines  compose (layout, panels, cell canvas, serializer)
  ENGINE  pure     all animation maths                   draw_core, draw_strip, bar_cells, shimmer
  IO      terminal Tailer, diff_frame, live loop, main
"""

import argparse
from dataclasses import dataclass, field
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import textwrap
import threading
import time
import unicodedata

try:  # plugin.json is the only version string (plan 7.4)
    VERSION = json.loads((Path(__file__).resolve().parents[3] / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))["version"]
except (OSError, ValueError, KeyError):
    VERSION = "?"

sys.dont_write_bytecode = True

ROLES = ("planner", "worker", "verifier", "lead")
STAGES = ("plan", "work", "verify", "verdict", "end")
_DISPATCH_STAGE = {"planner": "plan", "worker": "work", "verifier": "verify"}
# Dispatch is logged AFTER a role finishes, so the next actor is the following role. After the verifier
# finishes, nobody is dispatched: the Lead reads the verdict, so `lead` is the active role until it logs.
_NEXT_ACTIVE = {"planner": "worker", "worker": "verifier", "verifier": "lead"}
_PACKET_RE = re.compile(r"packet-a(\d+)\.json$")

# ============================================================================================
# STATE
# ============================================================================================


@dataclass
class State:
    task_id: str | None = None
    objective: str | None = None
    start_ts: float | None = None
    last_ts: float | None = None
    dispatches: dict = field(default_factory=dict)   # role -> {model, effort, seconds, tokens} (latest)
    attempt: int = 1
    verdicts: list = field(default_factory=list)     # [(PASS|FAIL, attempt)]
    outcome: str | None = None
    end_seconds: float | None = None
    feed: list = field(default_factory=list)         # [(ts, role, tone, text)]
    active: str | None = None                        # inferred
    active_since: float | None = None
    progress: int = 0
    stage: str = "plan"
    tokens_total: int | None = None                  # sum over dispatch events that carry tokens
    waiting: bool = False                            # log file missing
    tools: list = field(default_factory=list)        # [(ts, agent, tool, ok)] from tool-log.jsonl (names only)
    code: list = field(default_factory=list)         # [(path, flag, adds, dels)] changed since run start, newest first
    diff_file: str | None = None
    diff: list = field(default_factory=list)         # [(kind, text)] kind in + - @ ' ' for the newest file

    @property
    def activity(self) -> bool:
        return bool(self.tools or self.code)

    @property
    def retry(self) -> bool:
        return self.attempt > 1 and self.outcome is None


def _num(v):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or v != v or v in (math.inf, -math.inf):
        return None
    return v


def clean(v) -> str:
    """Log text -> printable single-column text; control/escape/wide characters can never reach the terminal."""
    return "".join(c if c.isprintable() and not unicodedata.combining(c)
                   and unicodedata.east_asian_width(c) in ("N", "Na", "H") else "?" for c in str(v))


def reduce_events(events, packet_objective=None) -> State:
    """Fold events of the latest task_id into a State. Malformed or unknown events are ignored."""
    st = State(objective=clean(packet_objective) if isinstance(packet_objective, str) and packet_objective.strip() else None)
    ok = [e for e in events if isinstance(e, dict) and isinstance(e.get("event"), str)
          and isinstance(e.get("task_id"), (str, int)) and not isinstance(e.get("task_id"), bool)]
    if not ok:
        return st
    tid = ok[-1]["task_id"]
    st.task_id = clean(tid)
    done: set = set()
    mine = [e for e in ok if e["task_id"] == tid]
    # A run started by this version has a cf-written start event: its stage state then comes only from events cf.py
    # wrote ("source": "cf"); a dispatch or verdict anyone else logged is shown as claimed and changes nothing.
    # Logs written before cf.py wrote these events (no source on start) keep the old reading.
    cf_only = any(e["event"] == "start" and e.get("source") == "cf" for e in mine)
    for e in mine:
        kind, ts = e["event"], _num(e.get("ts"))
        text = None
        if cf_only and kind in ("dispatch", "verdict") and e.get("source") != "cf":
            role, tone = "lead", "warn"
            text = f"claimed {kind} " + " ".join(clean(str(e.get(k))) for k in ("role", "verdict", "attempt") if e.get(k) is not None)
            kind = "claimed"
        if kind == "claimed":
            pass
        elif kind == "usage" and e.get("role") in ROLES:
            # the Lead's own figures (tokens, seconds, model): shown, never a stage
            role = e["role"]
            d = dict(st.dispatches.get(role) or {})
            for k in ("model", "effort"):
                if e.get(k) is not None:
                    d[k] = clean(e[k])
            for k in ("seconds", "tokens"):
                if _num(e.get(k)) is not None:
                    d[k] = _num(e.get(k))
            st.dispatches[role] = d
            if _num(e.get("tokens")) is not None:
                st.tokens_total = (st.tokens_total or 0) + int(_num(e.get("tokens")))
            tone = "info"
            text = "usage (claimed) " + " ".join(b for b in (
                f"{int(_num(e.get('tokens')))} tok" if _num(e.get("tokens")) is not None else None,
                f"{_num(e.get('seconds')):g}s" if _num(e.get("seconds")) is not None else None) if b)
        elif kind == "start":
            st.start_ts = ts if st.start_ts is None else st.start_ts
            st.active, role, tone, text = "planner", "lead", "info", "task started"
        elif kind == "dispatch" and e.get("role") in ROLES:
            role = e["role"]
            d = {k: (clean(e[k]) if k in ("model", "effort") and e.get(k) is not None else _num(e.get(k)))
                 for k in ("model", "effort", "seconds", "tokens")}
            st.dispatches[role] = {**(st.dispatches.get(role) or {}), **{k: v for k, v in d.items() if v is not None}} \
                if cf_only else d
            d = {k: d.get(k) for k in ("model", "effort", "seconds", "tokens")}
            if d["tokens"] is not None:
                st.tokens_total = (st.tokens_total or 0) + int(d["tokens"])
            if cf_only:  # cf.py writes the event when the role is dispatched: it is running, the stage before it is done
                done.update({"worker": {"plan"}, "verifier": {"plan", "work"}}.get(role, set()))
                if st.outcome is None:
                    st.active = role
            else:  # a Lead-logged dispatch came after the role finished
                if role in _DISPATCH_STAGE:
                    done.add(_DISPATCH_STAGE[role])
                if st.outcome is None and role in _NEXT_ACTIVE:
                    st.active = _NEXT_ACTIVE[role]
            tone = "info"
            bits = [f"{d['model']}/{d['effort']}" if d["model"] and d["effort"] else (d["model"] or d["effort"]),
                    f"{d['seconds']:g}s" if d["seconds"] is not None else None,
                    f"{int(d['tokens'])} tok" if d["tokens"] is not None else None]
            text = "dispatch " + " ".join(b for b in bits if b)
        elif kind == "verdict" and str(e.get("verdict")).upper() in ("PASS", "FAIL"):
            v, role = str(e["verdict"]).upper(), "verifier"
            st.verdicts.append((v, e["attempt"] if isinstance(e.get("attempt"), int) else st.attempt))
            if v == "PASS":
                done.update({"verify", "verdict"} if cf_only else {"verdict"})
                st.active, tone = "lead", "ok"          # lead is reporting
            else:
                # A FAIL re-opens work+verify: progress is plan + what the CURRENT attempt completes, so it can step back.
                done -= {"work", "verify", "verdict"}
                st.attempt += 1
                st.active, tone = "worker", "bad"
            text = f"verdict {v} attempt {st.verdicts[-1][1]}"
        elif kind == "end":
            role, st.outcome = "lead", clean(e.get("outcome", "unknown"))
            st.end_seconds = _num(e.get("seconds"))
            st.active = None
            if st.verdicts[-1:] and st.verdicts[-1][0] == "FAIL":
                st.attempt = max(1, st.attempt - 1)   # the FAIL bumped to an attempt that never ran
            if st.outcome == "verified":
                done.update(STAGES)
            # escalated/abandoned/other freeze at the completed stages, never 100%
            tone = "ok" if st.outcome == "verified" else "warn"
            text = f"end {st.outcome}" + (f" {st.end_seconds:g}s" if st.end_seconds is not None else "")
        else:
            continue
        if ts is not None:
            st.last_ts = ts
            st.active_since = ts
        st.feed.append((ts, role, tone, text))
    st.progress = 20 * len(done)
    st.stage = next((s for s in STAGES if s not in done), "end")
    return st


def find_objective(log_dir, task_id):
    """Highest packet-a<N>.json under <log_dir>/<task_id>/ then <log_dir>/; None when absent or unreadable."""
    tid = str(task_id)
    if not tid or tid in (".", "..") or any(c in tid for c in "/\\\0"):
        return None
    for d in (Path(log_dir) / tid, Path(log_dir)):
        try:
            found = [(int(m.group(1)), n) for n in os.listdir(d) if (m := _PACKET_RE.fullmatch(n))]
        except OSError:
            continue
        if found:
            try:
                obj = json.loads((d / max(found)[1]).read_text(encoding="utf-8")).get("objective")
            except (OSError, ValueError, AttributeError):
                return None
            return obj if isinstance(obj, str) and obj.strip() else None
    return None


# ============================================================================================
# ENGINE: every animation formula lives here. Inputs are (t, state, geometry); no IO, no clock.
# ============================================================================================

COL = {"planner": (90, 170, 255), "worker": (255, 170, 60), "verifier": (190, 125, 255), "lead": (70, 225, 225),
       "ok": (80, 240, 130), "bad": (255, 75, 75), "warn": (255, 190, 20), "alarm": (255, 60, 200),
       "dim": (105, 112, 130), "text": (215, 220, 230), "faint": (60, 66, 84), "white": (255, 255, 255),
       "info": (150, 160, 180)}
GLYPH = {"planner": "◆", "worker": "▲", "verifier": "●", "lead": "■"}
_STREAM = {"planner": "·", "worker": "=", "verifier": "o", "lead": "*"}
_STREAM_SPEED = {"planner": 0.45, "worker": 1.1, "verifier": 0.7, "lead": 0.35}
_NODE_ANGLE = {"planner": math.pi, "worker": -math.pi / 2, "verifier": 0.0, "lead": math.pi / 2}
_SPEED = {"idle": 0.12, "run": 0.6, "retry": 1.5, "stalled": 0.03, "done": 0.3}
_PULSE = {"idle": 0.02, "run": 0.08, "retry": 0.14, "stalled": 0.0, "done": 0.04}

_PHI = (1 + 5 ** 0.5) / 2
_RAW = [(0, s1, s2 * _PHI) for s1 in (-1, 1) for s2 in (-1, 1)]
_RAW += [(s1, s2 * _PHI, 0) for s1 in (-1, 1) for s2 in (-1, 1)]
_RAW += [(s2 * _PHI, 0, s1) for s1 in (-1, 1) for s2 in (-1, 1)]
_ICO = [tuple(c / math.hypot(*v) for c in v) for v in _RAW]
_EDGES = [(i, j) for i in range(12) for j in range(i + 1, 12)
          if abs(sum((a - b) ** 2 for a, b in zip(_RAW[i], _RAW[j])) - 4) < 1e-6]  # 30 edges


def lerp(a, b, u):
    return tuple(int(round(a[i] + (b[i] - a[i]) * u)) for i in range(3))


def shade(c, k):
    return tuple(max(0, min(255, int(v * k))) for v in c)


def _rnd(x):
    v = math.sin(x * 12.9898) * 43758.5453
    return v - math.floor(v)


def mode_of(s: State) -> str:
    if s.outcome == "verified":
        return "done"
    if s.outcome is not None:
        return "stalled"
    if s.retry:
        return "retry"
    return "run" if s.active else "idle"


def base_color(s: State, t: float):
    m = mode_of(s)
    if m == "done":
        return COL["ok"]
    if m == "retry":
        return COL["bad"]
    if m == "stalled":
        return COL["warn"] if math.sin(t * 3) >= 0 else COL["alarm"]
    return COL[s.active] if m == "run" else COL["dim"]


def shimmer(i, t):
    return lerp(COL["lead"], COL["verifier"], (math.sin(i * 0.35 - t * 2) + 1) / 2)


def bar_cells(n, frac, t, s: State):
    """Gradient bar of n cells; a bright highlight sweeps the filled part."""
    m = mode_of(s)
    c1, c2 = {"done": (COL["ok"], (200, 255, 120)), "retry": ((140, 20, 40), COL["bad"]),
              "stalled": (COL["warn"], COL["alarm"])}.get(m, (COL["lead"], COL["verifier"]))
    fill = int(round(n * frac))
    pos = (t * 14) % (n + 12) - 6
    out = []
    for i in range(n):
        if i < fill:
            c = lerp(c1, c2, i / max(1, n - 1))
            out.append(("█", lerp(c, COL["white"], 0.75 * max(0.0, 1 - abs(i - pos) / 4)), False))
        else:
            out.append(("░", COL["faint"], False))
    return out


def _line_pts(x0, y0, x1, y1):
    n = max(1, int(max(abs(x1 - x0) / 2, abs(y1 - y0))))
    return [(x0 + (x1 - x0) * k / n, y0 + (y1 - y0) * k / n, k / n) for k in range(n + 1)]


def node_xy(role, cx, cy, rx, ry):
    a = _NODE_ANGLE[role]
    return cx + (rx - 1) * math.cos(a), cy + (ry - 0.5) * math.sin(a)


def draw_core(cv, x, y, w, h, s: State, t: float):
    """Centrepiece: rotating, pulsing icosahedron with a ring of role nodes and energy streams."""
    cv.clip = (x, y, x + w, y + h)
    m, base = mode_of(s), base_color(s, t)
    cx, cy, rx, ry = x + (w - 1) / 2, y + (h - 1) / 2, (w - 1) / 2, (h - 1) / 2
    for k in range(56):  # dim orbit ring
        a = k / 56 * 2 * math.pi
        cv.put(cx + (rx - 1) * math.cos(a), cy + (ry - 0.5) * math.sin(a), "·", (shade(base, 0.35), False))
    sp = _SPEED[m]
    ay, ax = 0.7 + t * sp, 0.45 + t * sp * 0.63
    sc = min(ry * 0.6, (rx - 2) / 2 * 0.6) * (1 + _PULSE[m] * math.sin(t * 3.2))
    if m == "run" and s.active == "planner":  # planning: the core visibly swells and relaxes
        sc *= 1 + 0.3 * (0.5 + 0.5 * math.sin(t * 2.2))
    glitch = m == "retry" and math.sin(t * 9) > 0.2
    pts = []
    for i, (vx, vy, vz) in enumerate(_ICO):
        x1, z1 = vx * math.cos(ay) + vz * math.sin(ay), -vx * math.sin(ay) + vz * math.cos(ay)
        y1, z2 = vy * math.cos(ax) - z1 * math.sin(ax), vy * math.sin(ax) + z1 * math.cos(ax)
        f = 3.2 / (3.2 - z2)
        jx = (_rnd(i + math.floor(t * 14)) - 0.5) * 4 if glitch else 0
        jy = (_rnd(i * 3 + math.floor(t * 14)) - 0.5) * 2 if glitch else 0
        pts.append((cx + x1 * f * sc * 2 + jx, cy + y1 * f * sc + jy, z2))
    for i, j in sorted(_EDGES, key=lambda e: pts[e[0]][2] + pts[e[1]][2]):
        (ax_, ay_, az), (bx, by, bz) = pts[i], pts[j]
        for px, py, u in _line_pts(ax_, ay_, bx, by):
            b = max(0.0, min(1.0, ((az + (bz - az) * u) + 1) / 2))
            cv.put(px, py, ".:+*#"[int(b * 4.99)], (shade(base, 0.3 + 0.7 * b), False))
    for px, py, z in sorted(pts, key=lambda p: p[2]):
        b = max(0.0, min(1.0, (z + 1) / 2))
        cv.put(px, py, "●" if b > 0.5 else "•", (shade(base, 0.5 + 0.5 * b), b > 0.5))
    cv.put(cx, cy, "◆", (COL["white"] if m == "done" else lerp(base, COL["white"], 0.6), True))
    act = s.active if m in ("run", "retry") else None
    for r in ROLES:  # nodes
        nx, ny = node_xy(r, cx, cy, rx, ry)
        lit = r in s.dispatches or r == act
        c = COL[r] if lit else shade(COL[r], 0.35)
        if r == act:
            c = lerp(c, COL["white"], 0.25 + 0.25 * math.sin(t * 6))
            cv.put(nx - 1, ny, "(", (c, True))
            cv.put(nx + 1, ny, ")", (c, True))
        cv.put(nx, ny, GLYPH[r], (c, lit))
    if act:  # energy streams toward the active role
        nx, ny = node_xy(act, cx, cy, rx, ry)
        for i in range(6):
            u = (t * _STREAM_SPEED[act] + i / 6) % 1
            cv.put(cx + (nx - cx) * u, cy + (ny - cy) * u, _STREAM[act], (lerp(shade(COL[act], 0.6), COL["white"], u * 0.5), True))
    if act == "verifier":  # inspection: scan rings expand from the core while a radar sweep turns
        for k in range(2):
            p = (t * 0.55 + k / 2) % 1
            for i in range(36):
                a = i / 36 * 2 * math.pi
                cv.put(cx + math.cos(a) * (rx - 1) * p, cy + math.sin(a) * (ry - 0.5) * p, "°",
                       (shade(COL["verifier"], 1 - 0.75 * p), p < 0.5))
        sweep = t * 2.4
        for i in range(1, 9):
            cv.put(cx + math.cos(sweep) * (rx - 1) * i / 9, cy + math.sin(sweep) * (ry - 0.5) * i / 9, "+",
                   (lerp(shade(COL["verifier"], 0.6), COL["white"], i / 9), True))
    if m == "stalled":
        nx, ny = node_xy(s.active or "lead", cx, cy, rx, ry)
        for i in range(3):  # stuck stream: does not travel
            cv.put(cx + (nx - cx) * (0.12 + 0.12 * i), cy + (ny - cy) * (0.12 + 0.12 * i), "!", (base, True))
    if m == "retry":
        for k in range(8):  # glitch debris
            q = math.floor(t * 10)
            cv.put(x + _rnd(k * 7.1 + q) * w, y + _rnd(k * 3.7 + q) * h, "x#%/\\!"[k % 6], (COL["bad"], True))
    if m == "done":
        p = (t % 2.6) / 2.6  # completion burst: expanding sparks
        for k in range(32):
            a = k / 32 * 2 * math.pi
            cv.put(cx + math.cos(a) * (rx - 1) * p, cy + math.sin(a) * (ry - 0.5) * p, "*" if p < 0.5 else "·",
                   (shade(COL["ok"], 1 - 0.7 * p), True))
    cv.clip = None


def draw_strip(cv, x, y, w, s: State, t: float):
    """Compact 3-row core: ripple, role nodes on a line, energy dots toward the active role."""
    cv.clip = (x, y, x + w, y + 3)
    m, base = mode_of(s), base_color(s, t)
    amp = {"idle": 0.2, "run": 1, "retry": 1.3, "stalled": 0.05, "done": 0.6}[m]
    for row in (0, 2):
        for i in range(w):
            v = (math.sin(i * 0.5 - t * 3 + row) + 1) / 2 * amp
            cv.put(x + i, y + row, " ·.:"[min(3, int(v * 3.99))], (shade(base, 0.45), False))
    xs = {r: x + int((i + 0.5) * w / 4) for i, r in enumerate(ROLES)}
    for i in range(w):
        cv.put(x + i, y + 1, "─", (COL["faint"], False))
    act = s.active if m in ("run", "retry") else None
    if act:
        x0, x1 = (x, xs[act]) if act == "planner" else (xs[ROLES[ROLES.index(act) - 1]], xs[act])
        for i in range(4):
            cv.put(x0 + (x1 - x0) * ((t * 0.8 + i / 4) % 1), y + 1, _STREAM[act], (COL[act], True))
    for r in ROLES:
        lit = r in s.dispatches or r == act
        cv.put(xs[r], y + 1, GLYPH[r], (COL[r] if lit else shade(COL[r], 0.35), lit))
    cv.clip = None


# ============================================================================================
# COMPOSE: pure. (state, now, t, width, height, color) -> list[str]
# ============================================================================================

PLAIN = (None, False)


class Canvas:
    def __init__(self, w, h):
        self.w, self.h, self.clip = max(0, w), max(0, h), None
        self.c = [[(" ", PLAIN)] * self.w for _ in range(self.h)]

    def put(self, x, y, ch, st=PLAIN):
        x, y = int(round(x)), int(round(y))
        if self.clip and not (self.clip[0] <= x < self.clip[2] and self.clip[1] <= y < self.clip[3]):
            return
        if 0 <= x < self.w and 0 <= y < self.h:
            self.c[y][x] = (ch, PLAIN if ch == " " else st)

    def text(self, x, y, txt, color=None, bold=False, maxw=None):
        txt = fit(txt, maxw) if maxw is not None else txt
        for i, ch in enumerate(txt):
            self.put(x + i, y, ch, (color, bold))
        return len(txt)

    def render(self, mode):
        out = []
        for row in self.c:
            end = len(row)
            while end and row[end - 1][0] == " ":
                end -= 1
            if mode == "none":
                out.append("".join(c for c, _ in row[:end]))
                continue
            parts, cur = [], PLAIN
            for ch, st in row[:end]:
                if st != cur:
                    parts.append(_sgr(st, mode))
                    cur = st
                parts.append(ch)
            out.append("".join(parts) + ("\x1b[0m" if cur != PLAIN else ""))
        return out


def _sgr(st, mode):
    rgb, bold = st
    s = "\x1b[0m" + ("\x1b[1m" if bold else "")
    if rgb is None:
        return s
    return s + (f"\x1b[38;2;{rgb[0]};{rgb[1]};{rgb[2]}m" if mode == "truecolor" else f"\x1b[38;5;{_q256(rgb)}m")


def _q256(rgb):
    r, g, b = rgb
    if max(rgb) - min(rgb) < 10:  # near gray -> gray ramp 232..255
        return 16 if max(rgb) < 4 else 231 if min(rgb) > 246 else 232 + min(23, (sum(rgb) // 3 - 8) // 10)
    return 16 + 36 * round(r / 255 * 5) + 6 * round(g / 255 * 5) + round(b / 255 * 5)


def fit(s, n):
    n = max(0, n)
    return s if len(s) <= n else (s[:n - 1] + "…" if n else "")


def fmt_dur(sec):
    sec = int(max(0, sec))
    return f"{sec}s" if sec < 60 else f"{sec // 60}m{sec % 60:02d}s"


def fmt_ts(ts):
    try:
        return time.strftime("%H:%M:%S", time.localtime(ts))
    except (OverflowError, OSError, ValueError, TypeError):
        return "--:--:--"


def banner(s: State, t):
    if s.waiting:
        return "…", "WAITING FOR LOG", COL["dim"]
    if s.task_id is None:
        return "…", "NO EVENTS YET", COL["dim"]
    if s.outcome == "verified":
        return "◆", "VERIFIED", COL["ok"]
    if s.outcome is not None:
        up = "ESCALATED" if s.outcome == "escalated" else s.outcome.upper()
        return "!", up, COL["warn"] if math.sin(t * 4) >= 0 else COL["alarm"]
    if s.retry:
        return "×", f"RETRY attempt {s.attempt}", COL["bad"]
    return "▸", "RUNNING (inferred)" if s.active else "IDLE", COL["lead"]


def _header(cv, s, t):
    n = cv.text(1, 0, "COUNCILFLOW", COL["lead"], True)
    for i in range(n):
        cv.put(1 + i, 0, "COUNCILFLOW"[i], (shimmer(i, t), True))
    cv.text(13, 0, f"{VERSION} · read-only live view", COL["dim"])
    g, txt, c = banner(s, t)
    cv.text(cv.w - len(txt) - 3, 0, f"{g} {txt}", c, True)


def _role_info(s, r):
    d = s.dispatches.get(r)
    if not d:
        return "not logged", "", ""
    me = f"{d['model']}/{d['effort']}" if d["model"] and d["effort"] else (d["model"] or d["effort"] or "not logged")
    sec = f"{d['seconds']:g}s" if d["seconds"] is not None else "not logged"
    tok = f"{int(d['tokens'])} tok" if d["tokens"] is not None else "tok not logged"
    return me, sec, tok


def _panel(s, now):
    ver = f"{s.verdicts[-1][0]} (attempt {s.verdicts[-1][1]})" if s.verdicts else "pending"
    if s.end_seconds is not None:
        el = f"{s.end_seconds:g}s ({fmt_dur(s.end_seconds)})"
    elif s.start_ts is not None:
        el = fmt_dur(now - s.start_ts)
    else:
        el = "not logged"
    if s.active and s.active_since is not None:
        act = f"{s.active.capitalize()} (inferred) +{fmt_dur(now - s.active_since)}"
    else:
        act = "none"
    tone = COL["bad"] if s.retry else COL["warn"] if s.outcome not in (None, "verified") else COL["text"]
    att = f"{s.attempt}" + (" × RETRY after FAIL" if s.retry else " ! ESCALATED" if s.outcome == "escalated" else "")
    return [("task", s.task_id or "none", COL["text"]),
            ("outcome", s.outcome or "in progress", COL["ok"] if s.outcome == "verified" else tone),
            ("attempt", att, tone),
            ("elapsed", el, COL["text"]),
            ("active", act, COL[s.active] if s.active else COL["dim"]),
            ("stage", f"{s.stage} · {s.progress}% (inferred)", COL["text"]),
            ("verdict", ver, COL["ok"] if ver.startswith("PASS") else COL["bad"] if ver.startswith("FAIL") else COL["dim"]),
            ("tokens", f"{s.tokens_total} (dispatch events)" if s.tokens_total is not None else "not logged", COL["text"]),
            ("agent", "id / subtasks: not logged", COL["dim"])]


def _progress(cv, y, s, t):
    n = cv.w - 9
    for i, (ch, c, b) in enumerate(bar_cells(n, s.progress / 100, t, s)):
        cv.put(1 + i, y, ch, (c, b))
    cv.text(cv.w - 7, y, f"{s.progress:>4}%", base_color(s, t), True)


def _head(cv, x, y, w, label, extra=""):
    cv.text(x, y, label, COL["dim"], True)
    cv.text(x + len(label) + 1, y, extra, COL["text"])
    for i in range(x + len(label) + len(extra) + 2, x + w):
        cv.put(i, y, "─", (COL["faint"], False))


def _feed(cv, y, s, now, x=1, w=None):
    w = cv.w - 1 - x if w is None else w
    _head(cv, x, y, w, "EVENT FEED")
    room = cv.h - y - 1
    for k, (ts, role, tone, text) in enumerate(s.feed[-room:] if room > 0 else []):
        c = COL[role] if tone == "info" else COL[tone]
        g = {"bad": "×", "warn": "!"}.get(tone, GLYPH[role])
        cv.text(x, y + 1 + k, fmt_ts(ts) if ts is not None else "--:--:--", COL["dim"])
        cv.put(x + 9, y + 1 + k, g, (c, True))
        cv.text(x + 11, y + 1 + k, f"{role:<8} {text}", c, tone != "info", w - 11)


def _role_of(agent):
    return next((r for r in ROLES[:3] if r in str(agent)), "lead")


def _tools(cv, x, y, w, s):
    """Per-tool counts (bars) plus the latest calls. Names only: the hook never records tool inputs."""
    _head(cv, x, y, w, "TOOLS", f"{len(s.tools)} calls")
    if not s.tools:
        return cv.text(x, y + 1, "no tool-log.jsonl for this run", COL["dim"], False, w)
    n: dict = {}
    for _, _, tool, _ in s.tools:
        n[tool] = n.get(tool, 0) + 1
    top = sorted(n.items(), key=lambda kv: (-kv[1], kv[0]))[:5]
    for k, (tool, c) in enumerate(top):
        bw = max(1, (w - 18) * c // top[0][1])
        cv.text(x, y + 1 + k, fit(clean(tool), 12), COL["text"])
        cv.text(x + 13, y + 1 + k, "█" * bw, COL["lead"])
        cv.text(x + 14 + bw, y + 1 + k, str(c), COL["dim"])
    yy = y + 2 + len(top)
    for k, (ts, agent, tool, ok) in enumerate(s.tools[-3:]):
        r = _role_of(agent)
        cv.text(x, yy + k, fmt_ts(ts) if ts is not None else "--:--:--", COL["dim"])
        cv.put(x + 9, yy + k, "✓" if ok else "×", (COL["ok"] if ok else COL["bad"], True))
        cv.text(x + 11, yy + k, f"{r:<8} {clean(tool)}", COL[r], False, w - 11)
    return None


def _code(cv, x, y, w, s, t):
    """Files changed since run start, then the live diff of the newest one (read-only git)."""
    _head(cv, x, y, w, "CODE", f"{len(s.code)} files touched")
    if not s.code:
        return cv.text(x, y + 1, "no changes since run start", COL["dim"], False, w)
    room = cv.h - y - 1
    nf = min(len(s.code), 5, max(1, room // 3))
    for k, (path, flag, a, d) in enumerate(s.code[:nf]):
        cv.text(x, y + 1 + k, flag, COL["warn"] if flag == "?" else COL["lead"], True)
        cv.text(x + 2, y + 1 + k, f"+{a} -{d}", COL["dim"])
        cv.text(x + 12, y + 1 + k, path[-(w - 12):] if len(path) > w - 12 else path, COL["white"] if k == 0 else COL["text"])
    yy = y + 2 + nf
    if s.diff_file:
        cv.text(x, yy, "▸ " + s.diff_file[-(w - 2):], COL["worker"], True)
        yy += 1
        pulse = int(t * 3) % 2 == 0
        room = cv.h - yy
        for k, (kind, text) in enumerate(s.diff[-room:] if room > 0 else []):
            col = {"+": COL["ok"], "-": COL["bad"], "@": COL["dim"]}.get(kind, COL["text"])
            cv.text(x, yy + k, kind if kind != "@" else "·", col, True)
            cv.text(x + 2, yy + k, text, col, False, w - 2)
        if pulse and s.diff:
            cv.put(x, yy + min(len(s.diff), room) - 1, "█", (COL["white"], True))
    return None


def _live(cv, s, now, t, y):
    """Tools + code layout: slim strip instead of the big core, stats in one line, two columns below."""
    w = cv.w
    draw_strip(cv, 1, y, w - 2, s, t)
    p = {k: v for k, v, _ in _panel(s, now)}
    cv.text(1, y + 3, f"{p['task']} · attempt {s.attempt} · {p['outcome']} · {p['elapsed']} · {p['stage']} · tok {p['tokens'].split(' ')[0]}",
            COL["text"], False, w - 2)
    _progress(cv, y + 4, s, t)
    _nodes(cv, y + 6, s, now, t)
    y += 12
    lw = (w - 3) * 55 // 100
    rx = lw + 3
    _code(cv, 1, y, lw, s, t)
    _tools(cv, rx, y, w - rx - 1, s)
    _feed(cv, y + 11, s, now, rx, w - rx - 1)


def _empty(cv, s):
    cv.text(1, 3, "waiting for log" if s.waiting else "no events logged yet", COL["dim"])


def _full(cv, s, now, t):
    w, h = cv.w, cv.h
    _header(cv, s, t)
    for i in range(w - 2):
        cv.put(1 + i, 1, "─", (COL["faint"], False))
    if s.task_id is None:
        return _empty(cv, s)
    y = 2
    obj = textwrap.wrap(s.objective, w - 13, max_lines=4 if h >= 34 else 2, placeholder="…") if s.objective else ["not logged"]
    cv.text(1, y, "objective", COL["dim"])
    for k, ln in enumerate(obj):
        cv.text(11, y + k, ln, COL["text"] if s.objective else COL["dim"])
    y += len(obj) + 1
    if s.activity and h >= 34:
        return _live(cv, s, now, t, y)
    core_h = min(14, h - y - 12)
    if core_h >= 5:
        cw = w * 52 // 100
        draw_core(cv, 0, y, cw, core_h, s, t)
        for k, (lab, val, c) in enumerate(_panel(s, now)[:core_h]):
            cv.text(cw + 2, y + k, lab, COL["dim"])
            cv.text(cw + 11, y + k, val, c, False, w - cw - 12)
        y += core_h
    else:
        cv.text(1, y, f"{s.task_id} · attempt {s.attempt} · {s.outcome or 'in progress'}", COL["text"], False, w - 2)
        y += 1
    _progress(cv, y, s, t)
    _nodes(cv, y + 2, s, now, t)
    _feed(cv, y + 8, s, now)


def _nodes(cv, y, s, now, t):
    w = cv.w
    cw = (w - 2) // 5
    nodes =[("lead", "LEAD", 0), ("planner", "PLANNER", 1), ("worker", "WORKER", 2), ("verifier", "VERIFIER", 3), ("lead", "LEAD", 4)]
    act_i = {"planner": 1, "worker": 2, "verifier": 3}.get(s.active, 4 if s.active == "lead" else -1)
    m = mode_of(s)
    for r, name, i in nodes:
        x = 1 + i * cw
        active = i == act_i and m in ("run", "retry")
        done = (i == 0 and s.start_ts is not None) or (0 < i < 4 and r in s.dispatches) or (i == 4 and s.outcome is not None)
        c = COL[r] if (done or active) else shade(COL[r], 0.4)
        cv.text(x, y, f"{'[' if active else ' '}{GLYPH[r]} {name}{']' if active else ''}", c, True)
        if i < 4:  # connector toward the next node
            x0, x1 = x + len(name) + 5, x + cw - 1
            for xx in range(x0, x1):
                cv.put(xx, y, "─", (COL[r] if done else COL["faint"], False))
            cv.put(x1, y, "▸", (COL[r] if done else COL["faint"], False))
            if i + 1 == act_i and x1 > x0 and m in ("run", "retry"):
                cv.put(x0 + (t * 9) % (x1 - x0), y, "•", (COL["white"], True))
        if i == 0:
            info = [f"start {fmt_ts(s.start_ts)}" if s.start_ts is not None else "not logged", "", ""]
        elif i == 4:
            info = [s.outcome or ("PASS" if s.verdicts[-1:] == [("PASS", s.attempt)] else "pending"), "", ""]
        else:
            info = list(_role_info(s, r))
        for k, line in enumerate(info):
            cv.text(x, y + 1 + k, line, c if line != "not logged" else COL["dim"], False, cw - 1)
        if active:
            cv.text(x, y + 4, fit(f"▸ inferred +{fmt_dur(now - s.active_since)}" if s.active_since is not None else "▸ inferred", cw - 1), c, True)


def _compact(cv, s, now, t):
    w = cv.w
    _header(cv, s, t)
    if s.task_id is None:
        return _empty(cv, s)
    y = 1
    if cv.h >= 16:
        draw_strip(cv, 1, y, w - 2, s, t)
        y += 3
    _progress(cv, y, s, t)
    p = {k: v for k, v, _ in _panel(s, now)}
    cv.text(1, y + 1, f"{p['task']} a{s.attempt} {p['outcome']} {p['elapsed']}", COL["text"], False, w - 2)
    cv.text(1, y + 2, "obj: " + (s.objective or "not logged"), COL["dim"], False, w - 2)
    y += 3
    for r in ROLES[:3]:
        me, sec, tok = _role_info(s, r)
        act = s.active == r and mode_of(s) in ("run", "retry")
        line = f"{'▸' if act else GLYPH[r]} {r.capitalize():<9}{me} {sec if sec else ''}"
        if act:
            line += f" inferred +{fmt_dur(now - s.active_since)}" if s.active_since is not None else " inferred"
        cv.text(1, y, line, COL[r] if r in s.dispatches or act else shade(COL[r], 0.4), act, w - 2)
        y += 1
    cv.text(1, y, f"verdict {p['verdict']} · tok {p['tokens'].split(' ')[0]}", COL["dim"], False, w - 2)
    _feed(cv, y + 1, s, now)


def compose(state, now, t, width, height, color, reduced=False):
    """Pure: no file, clock or env access. `now` drives real counters, `t` only ambient animation."""
    if reduced:
        t = 0.0
    cv = Canvas(width, height)
    (_full if width >= 80 else _compact)(cv, state, now, t)
    return cv.render(color)


# ============================================================================================
# IO: terminal, files, CLI
# ============================================================================================

FRAME = 1 / 25  # target 25 fps; never above 30
ENTER, LEAVE = "\x1b[?1049h\x1b[?25l", "\x1b[0m\x1b[?25h\x1b[?1049l"


def resolve_color(args, env, isatty):
    if getattr(args, "no_color", False) or env.get("NO_COLOR") or not isatty:
        return "none"
    return "truecolor" if env.get("COLORTERM", "").lower() in ("truecolor", "24bit") else "256"


class Tailer:
    """Incremental read-only reader. Never raises; never writes."""

    def __init__(self, path):
        self.path, self.offset, self.buf, self.events, self.exists = path, 0, b"", [], False

    def _reset(self):
        self.offset, self.buf, self.events = 0, b"", []

    def poll(self) -> bool:
        """True when events or file presence changed."""
        was, changed = self.exists, False
        try:
            size = os.stat(self.path).st_size
        except FileNotFoundError:
            self.exists = False
            changed = bool(self.events) or was
            self._reset()
            return changed
        except OSError:
            return False  # transient: retry next poll
        self.exists = True
        if size < self.offset:  # truncated/rotated: refold from the start
            self._reset()
            changed = True
        if size > self.offset:
            try:
                with open(self.path, "rb") as f:
                    f.seek(self.offset)
                    data = f.read(size - self.offset)
            except OSError:
                return changed or not was
            self.offset += len(data)
            *lines, self.buf = (self.buf + data).split(b"\n")
            self.buf = self.buf[-(1 << 20):]  # shortcut: an unterminated line over 1 MiB keeps only its tail
            for ln in lines:
                try:
                    ev = json.loads(ln.decode("utf-8", "replace"))
                except ValueError:
                    continue
                if isinstance(ev, dict):
                    self.events.append(ev)
                    changed = True
        return changed or not was


def diff_frame(prev_lines, new_lines, full=False):
    """Cursor-addressed update of changed rows only. '' when nothing changed; never a newline."""
    if full or prev_lines is None or len(prev_lines) != len(new_lines):
        rows = range(len(new_lines))
        head = "\x1b[0m\x1b[2J"
    elif prev_lines == new_lines:
        return ""
    else:
        rows = [i for i, ln in enumerate(new_lines) if ln != prev_lines[i]]
        head = ""
    return head + "".join(f"\x1b[{i + 1};1H{new_lines[i]}\x1b[0m\x1b[K" for i in rows)


def _safe_task(task_id):
    tid = str(task_id)
    return None if not tid or tid in (".", "..") or any(c in tid for c in "/\\\0") else tid


def read_tools(log_dir, task_id, limit=400):
    """Last `limit` entries of <log_dir>/<task>/tool-log.jsonl as (ts, agent, tool, ok); [] when absent."""
    tid = _safe_task(task_id)
    if tid is None:
        return []
    try:
        with open(Path(log_dir) / tid / "tool-log.jsonl", "rb") as f:
            f.seek(0, os.SEEK_END)
            f.seek(max(0, f.tell() - (1 << 20)))
            raw = f.read().decode("utf-8", "replace").splitlines()
    except OSError:
        return []
    out = []
    for ln in raw[-limit:]:
        try:
            e = json.loads(ln)
        except ValueError:
            continue
        if isinstance(e, dict) and isinstance(e.get("tool"), str):
            out.append((_num(e.get("ts")), clean(e.get("agent", "")), e["tool"], e.get("ok") is not False))
    return out


def _git(cwd, *args):
    try:
        r = subprocess.run(["git", "-c", "core.quotepath=off", *args], cwd=str(cwd), capture_output=True, timeout=5,
                           env=dict(os.environ, GIT_OPTIONAL_LOCKS="0"))   # read-only: never take the index lock
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout.decode("utf-8", "replace") if r.returncode == 0 else None


def _sha(path):
    try:
        return hashlib.sha256(Path(path).read_bytes()).hexdigest()
    except OSError:
        return None


def probe_code(log_dir, task_id, max_files=60):
    """Files changed since the run started + the newest file's diff: (code, diff_file, diff). Read-only git.
    Files already dirty at start (start-snapshot.json) with an unchanged hash are not this run's work."""
    root = (_git(log_dir, "rev-parse", "--show-toplevel") or "").strip()
    tid = _safe_task(task_id)
    if not root or tid is None:
        return [], None, []
    try:
        snap = json.loads((Path(log_dir) / tid / "start-snapshot.json").read_text(encoding="utf-8")).get("files")
    except (OSError, ValueError, AttributeError):
        snap = None
    if not isinstance(snap, dict):                     # no start snapshot: this run's changes cannot be told apart
        return [], None, []
    toks = (_git(root, "status", "--porcelain", "-z", "-uall") or "").split("\0")
    rows, i = [], 0
    while i < len(toks):
        e = toks[i]
        i += 1
        if len(e) < 4:
            continue
        if e[0] in "RC":
            i += 1                                     # skip the rename/copy source path
        path = e[3:]
        if path.startswith(".councilflow/") or (path in snap and snap[path] == _sha(Path(root) / path)):
            continue
        try:
            rows.append((os.stat(Path(root) / path).st_mtime, path, "?" if e[:2] == "??" else "M"))
        except OSError:
            rows.append((0.0, path, "D"))
    rows = sorted(rows, reverse=True)[:max_files]
    stat = {}
    for ln in (_git(root, "diff", "HEAD", "--numstat") or "").splitlines():
        a, _, rest = ln.partition("\t")
        d, _, p = rest.partition("\t")
        stat[p] = (int(a) if a.isdigit() else 0, int(d) if d.isdigit() else 0)

    def count(p, fl):
        if fl != "?":
            return stat.get(p, (0, 0))
        try:
            return sum(1 for _ in open(Path(root) / p, "rb")), 0
        except OSError:
            return 0, 0
    code = [(clean(p), fl, *count(p, fl)) for _, p, fl in rows]
    if not rows:
        return code, None, []
    top, fl = rows[0][1], rows[0][2]
    if fl == "?":
        try:
            body = (Path(root) / top).read_text(encoding="utf-8", errors="replace").splitlines()[-30:]
        except OSError:
            body = []
        return code, clean(top), [("+", clean(x)) for x in body]
    d = [x for x in (_git(root, "diff", "HEAD", "-U1", "--", top) or "").splitlines()[4:] if x and x[0] in "+- @"]
    return code, clean(top), [("@" if x[:1] == "@" else x[0], clean(x[1:])) for x in d[-60:]]


class Probe:
    """Background refresh of tool-log + code state so slow git calls never stall the animation."""

    def __init__(self, log_dir):
        self.log_dir, self.task, self.data = log_dir, None, ([], [], None, [])
        threading.Thread(target=self._loop, daemon=True).start()

    def _loop(self):
        while True:
            if self.task is not None:
                try:
                    self.data = (read_tools(self.log_dir, self.task), *probe_code(self.log_dir, self.task))
                except Exception:                      # shortcut: a probe failure just keeps the last good data
                    pass
            time.sleep(1.5)


def apply_activity(st, data):
    st.tools, st.code, st.diff_file, st.diff = data


def build_state(tailer):
    probe = reduce_events(tailer.events)
    obj = find_objective(Path(tailer.path).parent, probe.task_id) if probe.task_id else None
    st = reduce_events(tailer.events, obj)
    st.waiting = not tailer.exists
    return st


def run_live(args, color, reduced):
    if os.name == "nt":
        os.system("")  # enable VT processing on Windows consoles
    out, tailer = sys.stdout, Tailer(args.log)
    probe = Probe(Path(args.log).parent)
    prev = size = state = done_at = None
    t0 = time.monotonic()
    try:
        out.write(ENTER)
        out.flush()
        while True:
            tick = time.monotonic()
            cols, rows = shutil.get_terminal_size((100, 30))
            w, h = max(1, cols - 1), max(1, rows)  # one spare column so the last column never autowraps
            if tailer.poll() or state is None:
                state = build_state(tailer)
            probe.task = state.task_id
            apply_activity(state, probe.data)
            if state.outcome is not None and not args.follow and done_at is None:
                done_at, t0 = tick, tick  # completion animation restarts the ambient clock (burst begins at 0)
            lines = compose(state, time.time(), tick - t0, w, h, color, reduced)
            data = diff_frame(prev, lines, full=size != (w, h))
            if data:
                out.write(data)
                out.flush()
            prev, size = lines, (w, h)
            if done_at is not None and (reduced or tick - done_at >= 1.5):
                break
            time.sleep(max(0.0, FRAME - (time.monotonic() - tick)))
    except (KeyboardInterrupt, BrokenPipeError):
        pass
    finally:
        try:
            out.write(LEAVE)
            out.flush()
        except OSError:
            pass
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="cfdash", description=f"Read-only live view of a CouncilFlow {VERSION} run log.")
    ap.add_argument("log")
    ap.add_argument("--once", action="store_true", help="print one frame and exit")
    ap.add_argument("--no-color", action="store_true")
    ap.add_argument("--width", type=int)
    ap.add_argument("--height", type=int)
    ap.add_argument("--reduced-motion", action="store_true")
    ap.add_argument("--follow", action="store_true", help="keep running after the end event")
    args = ap.parse_args(argv)
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    isatty = sys.stdout.isatty()
    color = resolve_color(args, os.environ, isatty)
    reduced = args.reduced_motion or os.environ.get("CFDASH_REDUCED_MOTION") == "1"
    if not (args.once or not isatty):  # redirected output must never receive a live escape-code stream
        return run_live(args, color, reduced)
    tailer = Tailer(args.log)
    tailer.poll()
    if not tailer.exists:
        print(f"cfdash: log not found: {args.log}", file=sys.stderr)
        return 1
    try:
        cols = os.get_terminal_size().columns
    except OSError:
        cols = 100
    state = build_state(tailer)
    if state.task_id:
        log_dir = Path(args.log).parent
        apply_activity(state, (read_tools(log_dir, state.task_id), *probe_code(log_dir, state.task_id)))
    lines = compose(state, time.time(), 0.0, args.width or cols, args.height or 40, color, reduced)
    while lines and not lines[-1]:
        lines.pop()
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
