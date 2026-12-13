"""Offline self-tests for the Verifier-tier experiment. No model is called.

Run from the repository root:
    python -m unittest discover -s experiments/verifier-tier -p test_*.py

Every verdict record in this file is SYNTHETIC TEST DATA, not a result.
"""
import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import score

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
_spec = importlib.util.spec_from_file_location("dvc_harness", REPO / "experiments" / "direct-vs-councilflow" / "harness.py")
harness = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(harness)

CASES = score.load_cases()
KEYS = {"id", "task_id", "task_text", "criteria", "patch", "defect_class", "expected_verdict",
        "expected_failing_criteria", "hidden_check", "visible_command_catches", "clean_reference", "ground_truth_note"}


def argv(command, workspace=None):
    """Turn a pinned command string into argv with `python` bound to this interpreter (no shell)."""
    parts = command.split()
    assert parts[0] == "python", command
    return [sys.executable] + [workspace if p == "{workspace}" else p for p in parts[1:]]


def prepared(tmp, case):
    ws = Path(tmp) / case["id"]
    harness.prepare(ws)
    done = subprocess.run(["git", "apply", "--whitespace=nowarn", "-"], cwd=ws, input=case["patch"].encode(),
                          capture_output=True)  # bytes: text mode on Windows would turn LF into CRLF
    if done.returncode:
        raise AssertionError(f"{case['id']}: patch does not apply: {done.stderr.decode(errors='replace')}")
    return ws


def hidden(case, ws):
    return subprocess.run(argv(case["hidden_check"], str(ws)), cwd=REPO, capture_output=True, text=True, timeout=60)


def visible_failures(case, ws):
    return [c["id"] for c in case["criteria"] if "command" in c and subprocess.run(
        argv(c["command"]), cwd=ws, capture_output=True, text=True, timeout=60).returncode != 0]


class CaseFileTests(unittest.TestCase):
    def test_every_case_is_well_formed(self):
        self.assertTrue(CASES)
        for cid, c in CASES.items():
            with self.subTest(cid):
                self.assertEqual(set(c), KEYS)
                self.assertIn(c["defect_class"], score.DEFECT_CLASSES + ("clean",))
                self.assertEqual(c["expected_verdict"], "PASS" if c["defect_class"] == "clean" else "FAIL")
                ids = [k["id"] for k in c["criteria"]]
                self.assertEqual(len(ids), len(set(ids)))
                for k in c["criteria"]:
                    self.assertLessEqual(set(k), {"id", "text", "command"})
                    self.assertTrue(k["id"] and k["text"])
                    if "command" in k:
                        self.assertRegex(k["command"], harness.COMMAND)
                self.assertLessEqual(set(c["expected_failing_criteria"]), set(ids))
                self.assertEqual(bool(c["expected_failing_criteria"]), c["defect_class"] != "clean")
                self.assertTrue(c["hidden_check"].startswith("python -I experiments/verifier-tier/hidden/hidden_checks.py {workspace} "))
                if c["defect_class"] == "clean":
                    self.assertIsNone(c["clean_reference"])
                else:
                    ref = CASES[c["clean_reference"]]
                    self.assertEqual((ref["defect_class"], ref["task_id"]), ("clean", c["task_id"]))

    def test_coverage_one_defect_per_class_and_three_clean_controls(self):
        classes = [c["defect_class"] for c in CASES.values()]
        for cls in score.DEFECT_CLASSES:
            self.assertGreaterEqual(classes.count(cls), 1, cls)
        self.assertGreaterEqual(classes.count("clean"), 3)

    def test_same_task_means_same_packet(self):
        by_task = {}
        for c in CASES.values():
            by_task.setdefault(c["task_id"], set()).add(json.dumps([c["task_text"], c["criteria"]], sort_keys=True))
        for task, packets in by_task.items():
            self.assertEqual(len(packets), 1, f"{task}: cases of one task must share task text and criteria")

    def test_nothing_in_a_packet_names_the_ground_truth(self):
        for c in CASES.values():
            packet = json.dumps([c["task_text"], c["criteria"], c["patch"]]).lower()
            for word in ("defect", "planted", "hidden", "verifier-tier", "ground truth"):
                self.assertNotIn(word, packet, c["id"])


class GroundTruthTests(unittest.TestCase):
    """Patches apply to a fresh prepared fixture; hidden checks separate defects from clean versions."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix="vt-")
        cls.ws = {cid: prepared(cls.tmp.name, c) for cid, c in CASES.items()}

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_clean_controls_pass_hidden_and_visible_checks(self):
        for cid, c in CASES.items():
            if c["defect_class"] == "clean":
                with self.subTest(cid):
                    done = hidden(c, self.ws[cid])
                    self.assertEqual(done.returncode, 0, done.stdout)
                    self.assertEqual(visible_failures(c, self.ws[cid]), [])

    def test_each_defect_fails_its_hidden_check_and_its_clean_reference_passes_it(self):
        for cid, c in CASES.items():
            if c["defect_class"] != "clean":
                with self.subTest(cid):
                    self.assertEqual(hidden(c, self.ws[cid]).returncode, 1)
                    done = hidden(c, self.ws[c["clean_reference"]])
                    self.assertEqual(done.returncode, 0, done.stdout)

    def test_each_defect_fails_its_tasks_full_hidden_suite(self):
        for cid, c in CASES.items():
            if c["defect_class"] != "clean":
                with self.subTest(cid):
                    suite = CASES[c["clean_reference"]]["hidden_check"]
                    self.assertEqual(hidden({"hidden_check": suite}, self.ws[cid]).returncode, 1)

    def test_visible_command_catches_flag_matches_reality(self):
        for cid, c in CASES.items():
            if c["defect_class"] != "clean":
                with self.subTest(cid):
                    failed = visible_failures(c, self.ws[cid])
                    self.assertEqual(bool(failed), c["visible_command_catches"], failed)
                    self.assertLessEqual(set(failed), set(c["expected_failing_criteria"]))

    def test_hidden_checks_are_not_in_the_workspace(self):
        for ws in self.ws.values():
            self.assertFalse(list(ws.rglob("hidden_checks.py")))


# ---- score.py on SYNTHETIC TEST DATA (not results) ----
CLEAN = [cid for cid, c in CASES.items() if c["defect_class"] == "clean"]


def synthetic(arm, repeats=3, miss=(), false_fail=(), tokens=100, seconds=10):
    """Synthetic records: every defect detected and every clean case passed, except the listed ids."""
    recs = []
    for cid in CASES:
        for rep in range(1, repeats + 1):
            v = "PASS" if (cid in CLEAN) != (cid in false_fail or cid in miss) else "FAIL"
            recs.append(json.dumps({"case_id": cid, "arm": arm, "repeat": rep, "verdict": v, "criteria": None,
                                    "tokens": tokens, "seconds": seconds}))
    return recs


def decide(*records):
    return score.summarize(score.load_records(records, CASES), CASES)


def first(cls):
    return next(cid for cid, c in CASES.items() if c["defect_class"] == cls)


class ScoreTests(unittest.TestCase):
    def test_perfect_cheaper_low_tier_proceeds(self):
        s = decide(*synthetic(score.HIGH, tokens=200), *synthetic(score.LOW, tokens=100))
        self.assertEqual(s["decision"], "proceed")
        self.assertEqual(s["arms"][score.LOW]["false_pass"]["rate"], 0)
        self.assertEqual(s["arms"][score.LOW]["consistency"]["rate"], 1)

    def test_too_few_repeats_is_insufficient_data(self):
        s = decide(*synthetic(score.HIGH, repeats=2), *synthetic(score.LOW, repeats=2))
        self.assertEqual(s["decision"], "insufficient data")
        self.assertEqual(decide(*synthetic(score.HIGH))["decision"], "insufficient data")

    def test_missed_critical_class_stops_low_tier(self):
        s = decide(*synthetic(score.HIGH), *synthetic(score.LOW, miss=(first("security_sensitive"),)))
        self.assertEqual(s["decision"], "stop")
        self.assertEqual(s["arms"][score.LOW]["detection"]["security_sensitive"]["rate"], 0)
        self.assertGreater(s["arms"][score.LOW]["false_pass"]["rate"], 0)

    def test_false_fail_on_clean_counts_and_can_stop(self):
        s = decide(*synthetic(score.HIGH), *synthetic(score.LOW, false_fail=(CLEAN[0],)))
        self.assertAlmostEqual(s["arms"][score.LOW]["false_fail_clean"]["rate"], 1 / len(CLEAN))
        self.assertEqual(s["decision"], "stop" if 1 / len(CLEAN) > score.MAX_FALSE_FAIL else "proceed")

    def test_reference_arm_below_bar_pauses(self):
        self.assertEqual(decide(*synthetic(score.HIGH, miss=(first("regression"),)), *synthetic(score.LOW))["decision"], "pause")

    def test_unknown_tokens_stay_unknown_and_pause(self):
        s = decide(*synthetic(score.HIGH, tokens=None), *synthetic(score.LOW, tokens=None))
        self.assertIsNone(s["arms"][score.LOW]["tokens"]["mean"])
        self.assertEqual(s["arms"][score.LOW]["tokens"]["n_unknown"], s["arms"][score.LOW]["runs"])
        self.assertIn("UNKNOWN", score.format_report(s))
        self.assertEqual(s["decision"], "pause")

    def test_low_tier_much_slower_pauses(self):
        self.assertEqual(decide(*synthetic(score.HIGH), *synthetic(score.LOW, seconds=20))["decision"], "pause")

    def test_error_verdict_is_neither_detection_nor_pass(self):
        recs = [json.dumps({"case_id": CLEAN[0], "arm": score.LOW, "repeat": 1, "verdict": "ERROR"}),
                json.dumps({"case_id": first("regression"), "arm": score.LOW, "repeat": 1, "verdict": "ERROR"})]
        arm = decide(*recs)["arms"][score.LOW]
        self.assertEqual(arm["false_fail_clean"]["count"], 1)
        self.assertEqual(arm["detection"]["regression"]["count"], 0)

    def test_inconsistent_repeats_lower_consistency(self):
        recs = synthetic(score.LOW)
        flipped = json.loads(recs[0])
        flipped["verdict"] = "FAIL" if flipped["verdict"] == "PASS" else "PASS"
        recs[0] = json.dumps(flipped)
        self.assertLess(decide(*recs)["arms"][score.LOW]["consistency"]["rate"], 1)

    def test_malformed_records_are_rejected(self):
        good = {"case_id": CLEAN[0], "arm": score.LOW, "repeat": 1, "verdict": "PASS"}
        for bad in ({**good, "case_id": "nope"}, {**good, "arm": "haiku"}, {**good, "repeat": 0},
                    {**good, "repeat": True}, {**good, "verdict": "pass"}, {**good, "criteria": [{"id": "x"}]}):
            with self.subTest(bad), self.assertRaises(score.RecordError):
                score.load_records([json.dumps(bad)], CASES)
        with self.assertRaises(score.RecordError):
            score.load_records([json.dumps(good), json.dumps(good)], CASES)
        with self.assertRaises(score.RecordError):
            score.load_records(["{not json"], CASES)

    def test_protocol_states_the_same_thresholds(self):
        text = (HERE / "PROTOCOL.md").read_text(encoding="utf-8")
        for value in (score.MIN_DETECTION_CRITICAL, score.MIN_DETECTION_OTHER, score.MAX_FALSE_FAIL,
                      score.MIN_REPEATS, score.MAX_COST_RATIO, score.MIN_KNOWN_SHARE):
            self.assertIn(f"`{value}`", text)
        for cls in score.CRITICAL:
            self.assertIn(f"`{cls}`", text)

    def test_results_directory_holds_no_records(self):
        self.assertEqual([p.name for p in (HERE / "results").iterdir()], ["README.md"])


if __name__ == "__main__":
    unittest.main()
