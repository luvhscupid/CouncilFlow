"""CouncilFlow 2.0 live dashboard: a read-only, animated terminal view of a run log.

  cfdash.py LOG [--once] [--no-color] [--width N] [--height N] [--reduced-motion] [--follow]

LOG is the JSONL written by `cf.py log` (normally .councilflow/v2/runs.jsonl). It follows the latest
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
import json
import math
import os
from pathlib import Path
import re
import shutil
import sys
import textwrap
import time
import unicodedata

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
    for e in (e for e in ok if e["task_id"] == tid):
        kind, ts = e["event"], _num(e.get("ts"))
        text = None
        if kind == "start":
            st.start_ts = ts if st.start_ts is None else st.start_ts
            st.active, role, tone, text = "planner", "lead", "info", "task started"
        elif kind == "dispatch" and e.get("role") in ROLES:
            role = e["role"]
            d = {k: (clean(e[k]) if k in ("model", "effort") and e.get(k) is not None else _num(e.get(k)))
                 for k in ("model", "effort", "seconds", "tokens")}
            st.dispatches[role] = d
            if d["tokens"] is not None:
                st.tokens_total = (st.tokens_total or 0) + int(d["tokens"])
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
                done.add("verdict")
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
    cv.text(13, 0, "2.0 · read-only live view", COL["dim"])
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


def _feed(cv, y, s, now):
    cv.text(1, y, "EVENT FEED", COL["dim"], True)
    for i in range(11, cv.w - 1):
        cv.put(i, y, "─", (COL["faint"], False))
    room = cv.h - y - 1
    for k, (ts, role, tone, text) in enumerate(s.feed[-room:] if room > 0 else []):
        c = COL[role] if tone == "info" else COL[tone]
        g = {"bad": "×", "warn": "!"}.get(tone, GLYPH[role])
        cv.text(1, y + 1 + k, fmt_ts(ts) if ts is not None else "--:--:--", COL["dim"])
        cv.put(10, y + 1 + k, g, (c, True))
        cv.text(12, y + 1 + k, f"{role:<8} {text}", c, tone != "info", cv.w - 13)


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
    y += 2
    cw = (w - 2) // 5
    nodes = [("lead", "LEAD", 0), ("planner", "PLANNER", 1), ("worker", "WORKER", 2), ("verifier", "VERIFIER", 3), ("lead", "LEAD", 4)]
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
    _feed(cv, y + 6, s, now)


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
    ap = argparse.ArgumentParser(prog="cfdash", description="Read-only live view of a CouncilFlow 2.0 run log.")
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
    lines = compose(build_state(tailer), time.time(), 0.0, args.width or cols, args.height or 40, color, reduced)
    while lines and not lines[-1]:
        lines.pop()
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
