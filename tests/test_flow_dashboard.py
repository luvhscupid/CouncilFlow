"""cfdash (CouncilFlow 2.0 live dashboard) tests. Offline; no TTY needed."""
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import types
import unicodedata
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "plugins/councilflow/skills/flow/scripts/cfdash.py"
E2E = ROOT / "reports/councilflow-2.0-e2e"
spec = importlib.util.spec_from_file_location("cfdash", SCRIPT)
d = importlib.util.module_from_spec(spec)
spec.loader.exec_module(d)

ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")
T0 = 1_800_000_000.0


def ev(kind, ts, **kw):
    return {"task_id": "T1", "event": kind, "ts": T0 + ts, **kw}


def disp(role, ts):
    return ev("dispatch", ts, role=role, model="sonnet", effort="high", seconds=10, tokens=100)


START, PLAN, WORK, VER = ev("start", 0), disp("planner", 10), disp("worker", 20), disp("verifier", 30)
PASS, FAIL = ev("verdict", 31, verdict="PASS", attempt=1), ev("verdict", 31, verdict="FAIL", attempt=1)
END_OK = ev("end", 32, outcome="verified", seconds=32, regressions=[])
E2E_EVENTS = [json.loads(line) for line in (E2E / "runs.jsonl").read_text(encoding="utf-8").splitlines()]


def run(*args, **kw):
    p = subprocess.run([sys.executable, "-I", str(SCRIPT), *map(str, args)], capture_output=True, **kw)
    return p.returncode, p.stdout.decode("utf-8"), p.stderr.decode("utf-8")


def lines(events, w=100, h=40, color="none", t=0.0, reduced=False, now=T0 + 40):
    return d.compose(d.reduce_events(events), now, t, w, h, color, reduced)


class CfSourceTests(unittest.TestCase):
    """A run whose start cf.py wrote takes stage state only from cf.py's own events (plan task 2.1)."""
    CF_START = ev("start", 0, source="cf")

    def test_a_lead_logged_pass_is_claimed_and_moves_nothing(self):
        s = d.reduce_events([self.CF_START, PASS])
        self.assertEqual((s.verdicts, s.progress), ([], 0))
        self.assertTrue(any("claimed verdict" in (t or "") for *_, t in s.feed))

    def test_cf_events_drive_the_stages_and_usage_only_adds_figures(self):
        evs = [self.CF_START, ev("dispatch", 10, role="worker", attempt=1, source="cf", model="sonnet", effort="high"),
               ev("usage", 15, role="worker", attempt=1, tokens=500, seconds=12)]
        s = d.reduce_events(evs)
        self.assertEqual((s.active, s.tokens_total, s.dispatches["worker"]["tokens"]), ("worker", 500, 500))
        before = s.progress
        s = d.reduce_events(evs + [ev("dispatch", 20, role="verifier", attempt=1, source="cf"),
                                   ev("verdict", 30, verdict="PASS", attempt=1, source="cf")])
        self.assertEqual((s.verdicts, s.active), ([("PASS", 1)], "lead"))
        self.assertGreater(s.progress, before)


class StateTests(unittest.TestCase):
    def test_empty_and_malformed_never_raise(self):
        for evs in ([], [None, 3, "x", {}, {"task_id": "T", "event": 5}, {"task_id": "T", "event": "dispatch", "role": "bogus"}]):
            s = d.reduce_events(evs)
            self.assertEqual((s.progress, s.active), (0, None))
            self.assertTrue(lines(evs, 60, 20))

    def test_start_and_partial(self):
        s = d.reduce_events([START])
        self.assertEqual((s.progress, s.active), (0, "planner"))
        s = d.reduce_events(E2E_EVENTS[:2])
        self.assertEqual((s.progress, s.active, s.stage), (20, "worker", "work"))

    def test_progress_steps_and_pass(self):
        steps = [d.reduce_events([START, PLAN, WORK, VER, PASS][:n]).progress for n in range(1, 6)]
        self.assertEqual(steps, [0, 20, 40, 60, 80])
        s = d.reduce_events([START, PLAN, WORK, VER])
        self.assertEqual(s.active, "lead")  # awaiting verdict: the Lead reads it
        s = d.reduce_events([START, PLAN, WORK, VER, PASS, END_OK])
        self.assertEqual((s.progress, s.active, s.outcome), (100, None, "verified"))

    def test_retry_steps_back_and_counts_attempts(self):
        s = d.reduce_events([START, PLAN, WORK, VER, FAIL])
        self.assertEqual((s.attempt, s.active, s.progress, s.retry), (2, "worker", 20, True))
        s = d.reduce_events([START, PLAN, WORK, VER, FAIL, disp("worker", 40)])
        self.assertEqual((s.attempt, s.active, s.progress), (2, "verifier", 40))

    def test_escalated_never_100(self):
        s = d.reduce_events([START, PLAN, WORK, VER, FAIL, ev("end", 50, outcome="escalated", seconds=50)])
        self.assertEqual((s.outcome, s.active, s.progress < 100), ("escalated", None, True))
        s = d.reduce_events([START, ev("end", 5, outcome="abandoned", seconds=5)])
        self.assertLess(s.progress, 100)

    def test_escalated_attempt_is_attempts_that_ran(self):
        fails = [ev("verdict", 40 + i, verdict="FAIL", attempt=i + 1) for i in range(3)]
        s = d.reduce_events([START, PLAN, WORK, VER, *fails, ev("end", 60, outcome="escalated", seconds=60)])
        self.assertEqual(s.attempt, 3)
        self.assertIn("attempt 3", "\n".join(lines([START, PLAN, WORK, VER, *fails, ev("end", 60, outcome="escalated", seconds=60)])))
        self.assertEqual(d.reduce_events([START, PLAN, WORK, VER, *fails]).attempt, 4)  # still running: attempt 4 is next

    def test_latest_task_only_and_sanitised(self):
        s = d.reduce_events([START, {**START, "task_id": "T2\x1b[31m"}])
        self.assertNotIn("\x1b", s.task_id)

    def test_objective_lookup(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            self.assertIsNone(d.find_objective(tmp, "T1"))
            (tmp / "packet-a1.json").write_text(json.dumps({"objective": "next to log"}), encoding="utf-8")
            self.assertEqual(d.find_objective(tmp, "T1"), "next to log")
            (tmp / "T1").mkdir()
            for n, o in ((1, "one"), (2, "two"), (10, "ten")):
                (tmp / "T1" / f"packet-a{n}.json").write_text(json.dumps({"objective": o}), encoding="utf-8")
            self.assertEqual(d.find_objective(tmp, "T1"), "ten")  # highest N, numerically
            (tmp / "T1" / "packet-a10.json").write_text("{bad", encoding="utf-8")
            self.assertIsNone(d.find_objective(tmp, "T1"))
            self.assertIsNone(d.find_objective(tmp, "../x"))


class ComposeTests(unittest.TestCase):
    STATES = {"empty": [], "start": [START], "partial": E2E_EVENTS[:2], "done": E2E_EVENTS,
              "retry": [START, PLAN, WORK, VER, FAIL],
              "escalated": [START, PLAN, WORK, VER, FAIL, ev("end", 50, outcome="escalated", seconds=50)]}

    def test_widths_and_no_escapes(self):
        for name, evs in self.STATES.items():
            for w, h in ((60, 30), (80, 40), (100, 40), (120, 40), (40, 12), (10, 3)):
                for mode in ("none", "truecolor", "256"):
                    out = lines(evs, w, h, mode, t=1.37)
                    self.assertEqual(len(out), h)
                    for ln in out:
                        self.assertLessEqual(len(ANSI.sub("", ln)), w, (name, w, mode))
                        if mode == "none":
                            self.assertNotIn("\x1b", ln)

    def test_reduced_identical_and_animated_differs(self):
        for mode in ("none", "truecolor"):
            self.assertEqual(lines(self.STATES["partial"], 100, 40, mode, t=0, reduced=True),
                             lines(self.STATES["partial"], 100, 40, mode, t=9.3, reduced=True))
        for name in ("partial", "retry", "done"):
            self.assertNotEqual(lines(self.STATES[name], 100, 40, "truecolor", t=0.0),
                                lines(self.STATES[name], 100, 40, "truecolor", t=0.6), name)
        self.assertNotEqual(lines(self.STATES["partial"], 60, 30, "none", t=0.0), lines(self.STATES["partial"], 60, 30, "none", t=0.6))

    def test_states_distinct_in_plain_text(self):
        text = {k: "\n".join(lines(v, 100, 40)) for k, v in self.STATES.items()}
        self.assertIn("RETRY attempt 2", text["retry"])
        self.assertIn("ESCALATED", text["escalated"])
        self.assertIn("VERIFIED", text["done"])
        self.assertNotIn("ESCALATED", text["done"] + text["retry"])
        self.assertIn("inferred", text["partial"])

    def test_color_depths(self):
        self.assertIn("\x1b[38;2;", "".join(lines(E2E_EVENTS, 100, 40, "truecolor")))
        c256 = "".join(lines(E2E_EVENTS, 100, 40, "256"))
        self.assertIn("\x1b[38;5;", c256)
        self.assertNotIn("38;2;", c256)

    def test_hostile_objective_is_sanitised_and_fits(self):
        obj = "\x1b[31mRED\x1b[0m " + "\u65e5\u672c\u8a9e\U0001F600" * 40
        s = d.reduce_events(E2E_EVENTS, obj)
        for w in (60, 100):
            out = d.compose(s, T0 + 40, 0.0, w, 40, "none")
            self.assertNotIn("\x1b", "".join(out))
            for ln in out:
                self.assertLessEqual(sum(2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in ln), w)

    def test_hostile_log_text_cannot_inject_escapes(self):
        bad = {**disp("worker", 20), "model": "\x1b[2Jevil\x07"}
        self.assertNotIn("\x1b", "".join(lines([START, bad], 100, 40)))


class ColorTests(unittest.TestCase):
    def test_resolve(self):
        a = types.SimpleNamespace(no_color=False)
        self.assertEqual(d.resolve_color(a, {"COLORTERM": "TrueColor"}, True), "truecolor")
        self.assertEqual(d.resolve_color(a, {"COLORTERM": "24bit"}, True), "truecolor")
        self.assertEqual(d.resolve_color(a, {}, True), "256")
        self.assertEqual(d.resolve_color(a, {"COLORTERM": "truecolor", "NO_COLOR": "1"}, True), "none")
        self.assertEqual(d.resolve_color(a, {"NO_COLOR": ""}, True), "256")
        self.assertEqual(d.resolve_color(a, {"COLORTERM": "truecolor"}, False), "none")
        self.assertEqual(d.resolve_color(types.SimpleNamespace(no_color=True), {"COLORTERM": "truecolor"}, True), "none")


class DiffTests(unittest.TestCase):
    def test_diff(self):
        a = ["one", "two", "three"]
        self.assertEqual(d.diff_frame(a, list(a)), "")
        out = d.diff_frame(a, ["one", "TWO", "three"])
        self.assertEqual(out, "\x1b[2;1HTWO\x1b[0m\x1b[K")
        full = d.diff_frame(a, a, full=True)
        self.assertIn("\x1b[2J", full)
        self.assertEqual(full.count("\x1b[K"), 3)
        self.assertIn("\x1b[2J", d.diff_frame(a, a + ["four"]))
        self.assertIn("\x1b[2J", d.diff_frame(None, a))
        self.assertNotIn("\n", full)


class TailerTests(unittest.TestCase):
    def test_missing_append_partial_truncate(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "runs.jsonl"
            t = d.Tailer(p)
            self.assertFalse(t.poll() and t.exists)
            self.assertTrue(d.build_state(t).waiting)
            p.write_bytes(b'{"task_id":"T1","event":"start","ts":1}\nnot json\n{"task_id":"T1","ev')
            self.assertTrue(t.poll())
            self.assertEqual(len(t.events), 1)  # bad line skipped, partial line buffered
            with open(p, "ab") as f:
                f.write(b'ent":"dispatch","role":"planner","ts":2}\n')
            self.assertTrue(t.poll())
            self.assertEqual(len(t.events), 2)
            self.assertEqual(d.build_state(t).active, "worker")
            self.assertFalse(t.poll())
            p.write_bytes(b'{"task_id":"T9","event":"start","ts":3}\n')  # shorter -> truncation
            self.assertTrue(t.poll())
            self.assertEqual([e["task_id"] for e in t.events], ["T9"])

    def test_appended_event_reaches_next_frame(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "runs.jsonl"
            p.write_text(json.dumps(START) + "\n", encoding="utf-8")
            t = d.Tailer(p)
            t.poll()
            first = lines_of(t)
            with open(p, "a", encoding="utf-8") as f:
                f.write(json.dumps(PLAN) + "\n")
            self.assertTrue(t.poll())
            second = lines_of(t)
            patch = d.diff_frame(first, second)
            self.assertIn("planner", patch)
            self.assertLess(patch.count("\x1b[K"), 40)


def lines_of(t):
    return d.compose(d.build_state(t), T0 + 40, 0.0, 100, 40, "none")


class ActivityTests(unittest.TestCase):
    def _repo(self, tmp):
        git = lambda *a: subprocess.run(["git", "-C", str(tmp), *a], check=True, capture_output=True)
        git("init", "-q")
        git("config", "user.email", "t@t")
        git("config", "user.name", "t")
        (tmp / "a.py").write_text("x = 1\n")
        (tmp / "pre.py").write_text("old\n")
        git("add", ".")
        git("commit", "-qm", "base")
        return tmp / ".councilflow" / "v2"

    def test_tools_read_and_garbage_skipped(self):
        with tempfile.TemporaryDirectory() as tmp:
            td = Path(tmp) / "t1"
            td.mkdir()
            (td / "tool-log.jsonl").write_text(
                '{"ts": 1, "agent": "x:flow-worker", "tool": "Read", "ok": true}\nnot json\n'
                '{"ts": 2, "agent": "x:flow-verifier", "tool": "Bash\\u001b[2J", "ok": false}\n')
            got = d.read_tools(tmp, "t1")
            self.assertEqual([g[2] for g in got], ["Read", "Bash\u001b[2J"])
            self.assertEqual(d.read_tools(tmp, "../t1"), [])
            self.assertEqual(d.read_tools(tmp, "nope"), [])

    def test_code_probe_filters_preexisting_changes(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            log = self._repo(tmp)
            (log / "t1").mkdir(parents=True)
            (tmp / "pre.py").write_text("dirty before run\n")
            snap = {"schema": "cf-start-snapshot-2", "files": {"pre.py": d._sha(tmp / "pre.py")}}
            (log / "t1" / "start-snapshot.json").write_text(json.dumps(snap))
            (tmp / "a.py").write_text("x = 2\n")
            (tmp / "new.py").write_text("print(1)\n")
            code, top, diff = d.probe_code(log, "t1")
            self.assertEqual({c[0] for c in code}, {"a.py", "new.py"})
            self.assertIn(top, {"a.py", "new.py"})
            self.assertTrue(diff and all(k in "+-@ " for k, _ in diff))
            (tmp / "pre.py").write_text("changed during run\n")
            self.assertIn("pre.py", {c[0] for c in d.probe_code(log, "t1")[0]})

    def test_code_probe_needs_a_snapshot(self):
        with tempfile.TemporaryDirectory() as tmp:
            log = self._repo(Path(tmp))
            (Path(tmp) / "a.py").write_text("x = 2\n")
            self.assertEqual(d.probe_code(log, "t1"), ([], None, []))

    def test_live_layout_shows_code_and_tools(self):
        s = d.reduce_events([{"event": "start", "task_id": "t1", "ts": T0}])
        d.apply_activity(s, ([(T0, "x:flow-worker", "Read", True)] * 3 + [(T0, "x:flow-worker", "Edit", False)],
                             [("src/app.py", "M", 4, 1)], "src/app.py", [("@", "hunk"), ("-", "old line"), ("+", "new line")]))
        out = "\n".join(d.compose(s, T0 + 5, 0.0, 110, 44, "none"))
        for needle in ("CODE 1 files touched", "src/app.py", "+4 -1", "new line", "TOOLS 4 calls", "Read", "Edit", "EVENT FEED"):
            self.assertIn(needle, out)
        self.assertTrue(all(len(r) <= 110 for r in out.splitlines()))


class CliTests(unittest.TestCase):
    def test_c1_full_run(self):
        code, out, err = run(E2E / "runs.jsonl", "--once", "--no-color", "--width", 100)
        self.assertEqual(code, 0, err)
        self.assertNotIn("\x1b", out)
        rows = out.splitlines()
        self.assertTrue(all(len(r) <= 100 for r in rows))
        for needle in ("100%", "verified", "PASS", "Add an optional `--discount PERCENT` flag",
                       "sonnet/high", "sonnet/medium", "49s", "40s", "42188", "38279", "21554"):
            self.assertIn(needle, out)
        self.assertEqual(len(re.findall(r"^ \d\d:\d\d:\d\d ", out, re.M)), 6)

    def test_c1_two_line_copy(self):
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "runs.jsonl"
            log.write_text("".join((E2E / "runs.jsonl").read_text(encoding="utf-8").splitlines(True)[:2]), encoding="utf-8")
            code, out, err = run(log, "--once", "--no-color", "--width", 100)
        self.assertEqual(code, 0, err)
        self.assertIn("Worker", out)
        self.assertIn("inferred", out)
        self.assertIn("not logged", out)
        pct = [int(x) for x in re.findall(r"(\d+)%", out)]
        self.assertTrue(pct and all(0 < p < 100 for p in pct), pct)

    def test_missing_log_and_non_tty_default(self):
        code, out, err = run(Path(tempfile.gettempdir()) / "cfdash-no-such-log.jsonl", "--once")
        self.assertEqual((code, out), (1, ""))
        self.assertTrue(err.strip())
        code, out, _ = run(E2E / "runs.jsonl", "--width", 60)  # no --once, piped stdout -> one plain frame
        self.assertEqual(code, 0)
        self.assertNotIn("\x1b", out)

    def test_read_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            for f in E2E.iterdir():
                (Path(tmp) / f.name).write_bytes(f.read_bytes())

            def snap():
                return {f.name: (f.stat().st_size, f.stat().st_mtime_ns) for f in Path(tmp).iterdir()}
            before = snap()
            code, _, _ = run(Path(tmp) / "runs.jsonl", "--once", "--no-color")
            self.assertEqual(code, 0)
            self.assertEqual(snap(), before)


if __name__ == "__main__":
    unittest.main()
