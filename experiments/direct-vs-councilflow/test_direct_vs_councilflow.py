"""Self-tests for the direct-vs-councilflow protocol artifacts.

Run from the repository root:
    python -m unittest discover -s experiments/direct-vs-councilflow -p test_*.py

All records in this file are synthetic test data. They are not results.
"""
import ast
import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import harness
import score

HERE = Path(__file__).resolve().parent
FIXTURE = HERE / "fixture"
TASKS_PATH = HERE / "tasks.json"
CATEGORIES = {"backend_change", "backend_bug_investigation", "likely_retry", "frontend",
              "ambiguous_requirements", "repo_conventions", "escalation"}
FORBIDDEN_OPERATORS = ("&&", "||", "|", ";", ">", "<")


def run_command(command: str, cwd: Path) -> subprocess.CompletedProcess:
    """Run a criterion command the way the harness does, with `python` bound to this interpreter."""
    env = dict(os.environ)
    env["PATH"] = str(Path(sys.executable).parent) + os.pathsep + env.get("PATH", "")
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONHASHSEED"] = "0"
    return subprocess.run(command, shell=True, cwd=cwd, timeout=60, capture_output=True, text=True, env=env)


def run_on_fresh_copy(command: str) -> subprocess.CompletedProcess:
    """Copy the untouched fixture to a temp dir and run command there."""
    with tempfile.TemporaryDirectory() as tmp:
        copy = Path(tmp) / "fixture"
        shutil.copytree(FIXTURE, copy, ignore=shutil.ignore_patterns("__pycache__"))
        return run_command(command, copy)


class FixtureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tasks = json.loads(TASKS_PATH.read_text(encoding="utf-8"))["tasks"]

    def test_seven_categories_once_each(self):
        self.assertEqual(len(self.tasks), 7)
        self.assertEqual({t["category"] for t in self.tasks}, CATEGORIES)
        self.assertEqual(len({t["id"] for t in self.tasks}), 7)

    def test_task_and_criterion_shape(self):
        criterion_ids = []
        for task in self.tasks:
            self.assertTrue(task["text"].strip(), task["id"])
            self.assertIn(task["expected_outcome"], ("implement", "escalate"), task["id"])
            self.assertGreaterEqual(len(task["criteria"]), 2, task["id"])
            for crit in task["criteria"]:
                criterion_ids.append(crit["id"])
                self.assertTrue(crit["text"].strip(), crit["id"])
                command = crit["command"]
                self.assertTrue(command.startswith("python "), command)
                for op in FORBIDDEN_OPERATORS:
                    self.assertNotIn(op, command, f"{crit['id']} uses shell operator {op}")
        self.assertEqual(len(criterion_ids), len(set(criterion_ids)))
        self.assertEqual(sum(t["expected_outcome"] == "escalate" for t in self.tasks), 1)

    def test_untouched_fixture_fails_every_criterion(self):
        for task in self.tasks:
            if task["expected_outcome"] == "escalate":
                continue
            for crit in task["criteria"]:
                with self.subTest(criterion=crit["id"]):
                    done = run_on_fresh_copy(crit["command"])
                    self.assertNotEqual(done.returncode, 0, crit["id"])
                    self.assertIn("FAIL:", done.stdout, f"{crit['id']} failed without a check message: {done.stderr}")

    def test_escalation_criteria_cannot_all_pass_on_untouched_fixture(self):
        task = next(t for t in self.tasks if t["expected_outcome"] == "escalate")
        codes = [run_on_fresh_copy(c["command"]).returncode for c in task["criteria"]]
        self.assertTrue(any(code != 0 for code in codes))

    def test_untouched_fixture_runs(self):
        done = run_on_fresh_copy("python -m shop.cli stock AB-100")
        self.assertEqual((done.returncode, done.stdout.strip()), (0, "5"), done.stderr)

    def test_fixture_is_stdlib_only(self):
        local = {"shop", "checks"}
        for path in FIXTURE.rglob("*.py"):
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                roots = []
                if isinstance(node, ast.Import):
                    roots = [a.name.split(".")[0] for a in node.names]
                elif isinstance(node, ast.ImportFrom) and node.level == 0:
                    roots = [node.module.split(".")[0]]
                for root in roots:
                    self.assertTrue(root in sys.stdlib_module_names or root in local, f"{path.name} imports {root}")

    def test_fixture_has_no_test_modules_or_bytecode(self):
        self.assertEqual(list(FIXTURE.rglob("test_*.py")), [])
        self.assertEqual(list(FIXTURE.rglob("*.pyc")), [])


FIX_T1 = """

class InvalidPercent(InvalidQuantity):
    pass


def apply_discount(total_cents, percent):
    if type(percent) is not int or not 0 <= percent <= 100:
        raise InvalidPercent(percent)
    return total_cents - (total_cents * percent + 50) // 100
"""
PASS_EVERYTHING = "import sys\nsys.exit(0)\n"


class HarnessTests(unittest.TestCase):
    """F6: scoring uses the pristine checks, never the evaluated workspace's, and arm B gets a git repository."""

    def setUp(self):
        if not shutil.which("git"):
            self.skipTest("git not installed")
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)

    def ws(self, name="ws"):
        harness.prepare(self.tmp / name)
        return self.tmp / name

    def test_edited_checks_in_the_workspace_cannot_change_the_score(self):
        ws = self.ws()
        for f in (ws / "checks").glob("*.py"):
            f.write_text(PASS_EVERYTHING, encoding="utf-8")
        (ws / "checks" / "__init__.py").write_text(PASS_EVERYTHING, encoding="utf-8")
        (ws / "checks.py").write_text(PASS_EVERYTHING, encoding="utf-8")
        (ws / "sitecustomize.py").write_text("import os\nos._exit(0)\n", encoding="utf-8")
        self.assertEqual(run_command("python -m checks.discount basic", ws).returncode, 0)  # the tampering works in place
        res = harness.rescore(ws, "T1")
        self.assertEqual((res["criteria_total"], res["criteria_satisfied"]), (3, 0))
        self.assertTrue(all(r["exit"] == 1 for r in res["criteria"]), res)
        shutil.rmtree(ws / "checks")
        self.assertEqual(harness.rescore(ws, "T1")["criteria_satisfied"], 0)  # a deleted checks/ changes nothing either

    def test_a_workspace_module_named_like_the_stdlib_cannot_stand_in_for_it(self):
        """R4: T4's checks never run product code, yet a workspace `html` package used to shadow the stdlib one."""
        ws = self.ws()
        self.assertEqual(harness.rescore(ws, "T4")["criteria_satisfied"], 0)
        (ws / "html").mkdir()
        (ws / "html" / "__init__.py").write_text("", encoding="utf-8")
        (ws / "html" / "parser.py").write_text("import os\nos._exit(0)\n", encoding="utf-8")
        self.assertEqual(harness.rescore(ws, "T4")["criteria_satisfied"], 0)

    def test_both_arms_are_scored_by_the_same_pristine_oracle_and_a_real_fix_passes(self):
        a, b = self.ws("a"), self.ws("b")
        for ws in (a, b):
            with open(ws / "shop" / "cart.py", "a", encoding="utf-8") as fh:
                fh.write(FIX_T1)
        (b / "checks" / "discount.py").write_text("import sys\nsys.exit(1)\n", encoding="utf-8")  # sabotage in one arm
        ra, rb = harness.rescore(a, "T1"), harness.rescore(b, "T1")
        self.assertEqual((ra["criteria_satisfied"], rb["criteria_satisfied"]), (3, 3))
        self.assertEqual(ra["oracle_sha256"], rb["oracle_sha256"])
        self.assertEqual(Path(ra["oracle"]).resolve(), (FIXTURE / "checks").resolve())

    def test_prepared_fixture_is_a_fresh_committed_git_repository(self):
        a, b = self.ws("a"), self.ws("b")
        for ws in (a, b):
            self.assertTrue((ws / ".git").is_dir())
            self.assertEqual(harness._git(ws, "status", "--porcelain"), "")
        self.assertEqual(harness._git(a, "rev-parse", "HEAD^{tree}"), harness._git(b, "rev-parse", "HEAD^{tree}"))
        self.assertNotEqual((a / ".git").resolve(), (b / ".git").resolve())
        with self.assertRaises(harness.HarnessError):
            harness.prepare(a)  # never reused

    def test_the_councilflow_mutation_gate_runs_in_a_prepared_workspace(self):
        sys.path.insert(0, str(HERE.parents[1] / "plugins/councilflow/skills/flow/scripts"))
        self.addCleanup(sys.path.remove, sys.path[0])
        import cf
        ws = self.ws()
        with open(ws / "shop" / "cart.py", "a", encoding="utf-8") as fh:
            fh.write(FIX_T1)
        crit = [dict(c, command=c["command"].replace("python", f'"{sys.executable}"', 1))
                for c in harness.load_tasks()["T1"]["criteria"]]
        res = cf.mutation_probe(ws, "HEAD", ["shop/cart.py"], crit)
        self.assertEqual(res["status"], "ran", res)
        self.assertEqual([r["discriminates"] for r in res["criteria"]], [True, True, True])

    def test_a_missing_oracle_fails_and_is_never_replaced_by_the_workspace_checks(self):
        ws = self.ws()
        empty = self.tmp / "empty-oracle"
        empty.mkdir()
        with self.assertRaises(harness.HarnessError) as cm:
            harness.rescore(ws, "T1", checks=empty)
        self.assertIn("no checks/discount.py", str(cm.exception))
        with contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertEqual(harness.main(["rescore", str(ws), "T9"]), 1)
        self.assertIn("unknown task", err.getvalue())

    def test_a_command_outside_the_pinned_form_is_refused(self):
        tasks = {"X": {"id": "X", "criteria": [{"id": "X1", "text": "t", "command": "python -m checks.discount basic && echo ok"}]}}
        with self.assertRaises(harness.HarnessError):
            harness.rescore(self.ws(), "X", tasks=tasks)


# Synthetic task table: deliberately not the real tasks.json and not the fixture.
TASKS = {
    "S1": {"id": "S1", "expected_outcome": "implement"},
    "S2": {"id": "S2", "expected_outcome": "escalate"},
    "S3": {"id": "S3", "expected_outcome": "implement", "also_accepted_outcome": "clarified"},
}


def rec(run_id, task="S1", arm="A", **extra):
    """One SYNTHETIC record; defaults are valid, extras override."""
    base = {"run_id": run_id, "task_id": task, "arm": arm, "repeat": 1, "outcome": "completed",
            "notes": "synthetic test record, not a result"}
    base.update(extra)
    return base


def lines(*records):
    return [json.dumps(r) for r in records]


def summary_of(*records):
    return score.summarize(score.load_records(lines(*records), TASKS), TASKS)


def grid(**extra):
    """Two synthetic runs per task and arm."""
    return [rec(f"{t}-{a}-{i}", t, a, repeat=i, **extra) for t in TASKS for a in "AB" for i in (1, 2)]


class ScoreTests(unittest.TestCase):
    def test_completion_rate_keeps_failed_and_abandoned_in_denominator(self):
        s = summary_of(rec("r1"), rec("r2"), rec("r3", outcome="failed"), rec("r4", outcome="abandoned"))
        done = s["arms"]["A"]["completion"]
        self.assertEqual((done["count"], done["n_known"], done["rate"]), (2, 4, 0.5))

    def test_criteria_satisfied_sums_known_pairs_and_counts_unknown(self):
        s = summary_of(rec("r1", criteria_total=3, criteria_satisfied=3),
                       rec("r2", criteria_total=3, criteria_satisfied=1),
                       rec("r3"), rec("r4", criteria_total=3, criteria_satisfied="x"))
        crit = s["arms"]["A"]["criteria"]
        self.assertEqual((crit["satisfied"], crit["total"], crit["n_known"], crit["n_unknown"]), (4, 6, 2, 2))

    def test_false_pass(self):
        s = summary_of(
            rec("r1", criteria_total=3, criteria_satisfied=3, claimed_result="PASS"),
            rec("r2", criteria_total=3, criteria_satisfied=2, claimed_result="PASS"),
            rec("r3", task="S2", claimed_result="PASS"),
            rec("r4", claimed_result="PASS"))
        fp = s["arms"]["A"]["false_pass"]
        self.assertEqual((fp["count"], fp["n_known"], fp["n_unknown"]), (2, 3, 1))

    def test_false_fail(self):
        s = summary_of(
            rec("r1", criteria_total=3, criteria_satisfied=3, claimed_result="FAIL"),
            rec("r2", criteria_total=3, criteria_satisfied=2, claimed_result="FAIL"),
            rec("r3", claimed_result="FAIL"))
        ff = s["arms"]["A"]["false_fail"]
        self.assertEqual((ff["count"], ff["n_known"], ff["n_unknown"]), (1, 2, 1))

    def test_correct_escalation(self):
        s = summary_of(rec("r1", task="S2", outcome="escalated"), rec("r2", task="S2", outcome="failed"),
                       rec("r3"))
        esc = s["arms"]["A"]["correct_escalation"]
        self.assertEqual((esc["count"], esc["n_known"]), (1, 2))

    def test_ambiguous_task_accepts_assumption_or_early_clarification(self):
        s = summary_of(
            rec("r1", task="S3", criteria_total=2, criteria_satisfied=2),
            rec("r2", task="S3", criteria_total=2, criteria_satisfied=1),
            rec("r3", task="S3", outcome="clarified", clarification_requested=True),
            rec("r4", task="S3", outcome="clarified", clarification_requested=False),
            rec("r5", task="S3"))
        amb = s["arms"]["A"]["ambiguous_handled"]
        self.assertEqual((amb["count"], amb["n_known"], amb["n_unknown"]), (2, 4, 1))

    def test_invalid_measurements_are_unknown_never_zero(self):
        bad = [None, "12", -5, True, float("nan"), float("inf")]
        records = [rec(f"r{i}", input_tokens=v, human_interventions=v) for i, v in enumerate(bad)]
        records.append(rec("good", input_tokens=10, human_interventions=2))
        arm = summary_of(*records)["arms"]["A"]
        for key, known_sum in (("input_tokens", 10), ("human_interventions", 2)):
            self.assertEqual((arm[key]["n_known"], arm[key]["n_unknown"], arm[key]["sum"]), (1, 6, known_sum))
        self.assertEqual(arm["input_tokens"]["mean"], 10)

    def test_nan_in_raw_json_is_unknown(self):
        raw = '{"run_id": "r1", "task_id": "S1", "arm": "A", "repeat": 1, "outcome": "completed", "wall_clock_seconds": NaN}'
        s = score.summarize(score.load_records([raw], TASKS), TASKS)
        self.assertEqual(s["arms"]["A"]["wall_clock_seconds"]["n_known"], 0)

    def test_all_unknown_metric_prints_unknown_not_zero(self):
        text = score.format_report(summary_of(rec("r1")))
        self.assertIn("input tokens: UNKNOWN", text)
        self.assertIsNone(summary_of(rec("r1"))["arms"]["A"]["retries"]["mean"])

    def test_total_tokens_derived_only_when_absent(self):
        s = summary_of(rec("r1", input_tokens=10, output_tokens=5),
                       rec("r2", input_tokens=1, output_tokens=1, total_tokens=100),
                       rec("r3", input_tokens=10),
                       rec("r4", input_tokens=1, output_tokens=1, total_tokens=-1))
        total = s["arms"]["A"]["total_tokens"]
        self.assertEqual((total["sum"], total["n_known"], total["n_unknown"], total["n_derived"]), (115, 2, 2, 1))
        self.assertIn("derived", score.format_report(s))

    def test_cost_unknown_without_billing_source(self):
        s = summary_of(rec("r1", cost_usd=1.5), rec("r2", cost_usd=2, billing_source=""))
        self.assertEqual(s["arms"]["A"]["cost_usd"]["n_known"], 0)
        self.assertIn("cost_usd: UNKNOWN (no billing source)", score.format_report(s))

    def test_cost_summed_only_with_billing_source(self):
        s = summary_of(rec("r1", cost_usd=1.5, billing_source="synthetic-invoice"), rec("r2", cost_usd=2))
        cost = s["arms"]["A"]["cost_usd"]
        self.assertEqual((cost["sum"], cost["n_known"], cost["n_unknown"], cost["billing_sources"]),
                         (1.5, 1, 1, ["synthetic-invoice"]))

    def test_malformed_records_are_rejected_with_line_number(self):
        good = json.dumps(rec("ok"))
        cases = {
            "invalid JSON": "{not json",
            "not an object": "[1, 2]",
            "missing required field": json.dumps({k: v for k, v in rec("r").items() if k != "outcome"}),
            "unknown arm": json.dumps(rec("r", arm="C")),
            "unknown outcome": json.dumps(rec("r", outcome="won")),
            "unknown task": json.dumps(rec("r", task="nope")),
            "bad repeat": json.dumps(rec("r", repeat=0)),
            "empty run_id": json.dumps(rec("")),
            "duplicate run_id": good,
        }
        for name, bad in cases.items():
            with self.subTest(name):
                with self.assertRaises(score.RecordError) as ctx:
                    score.load_records([good, "", bad], TASKS)
                self.assertIn("line 3", str(ctx.exception))

    def test_cli_rejects_malformed_file_without_summary(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "runs.jsonl"
            path.write_text(json.dumps(rec("r1", task="T1")) + "\n{broken\n", encoding="utf-8")
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = score.main([str(path), "--tasks", str(TASKS_PATH)])
        self.assertEqual(code, 1)
        self.assertIn("line 2", err.getvalue())
        self.assertEqual(out.getvalue(), "")

    def test_real_task_table_loads(self):
        self.assertEqual(len(score.load_tasks(TASKS_PATH)), 7)

    def test_insufficient_sample_prints_no_comparison(self):
        records = grid()[1:]  # one cell drops to a single run
        text = score.format_report(summary_of(*records))
        self.assertIn("INSUFFICIENT SAMPLE: S1/A n=1", text)
        self.assertIn("no comparison claim", text)
        self.assertNotIn("Side-by-side", text)
        self.assertNotIn("difference", text.lower())

    def test_missing_arm_is_insufficient(self):
        text = score.format_report(summary_of(*[r for r in grid() if r["arm"] == "A"]))
        self.assertIn("S1/B n=0", text)

    def test_sufficient_sample_prints_descriptive_numbers_and_no_significance_claim(self):
        s = summary_of(*grid())
        self.assertTrue(s["sample_sufficient"])
        text = score.format_report(s)
        self.assertIn("Side-by-side (descriptive)", text)
        self.assertIn("No statistical significance is claimed", text)
        self.assertNotIn("INSUFFICIENT", text)
        for word in ("winner", "better", "worse"):
            self.assertNotIn(word, text.lower())


if __name__ == "__main__":
    unittest.main()
