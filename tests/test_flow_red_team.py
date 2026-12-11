"""Red-team probes from the three-reviewer pass (docs/reviews, councilflow-plan/probes/red_team_probes.py), flipped.

Each probe drives a real run through cf.py and tries to make `end verified` succeed for work that is wrong, missing
or never checked. The original probes asserted that the bypass worked; here every test asserts the safe outcome.
A test marked @unittest.expectedFailure documents a bypass that is still open: the task that closes it removes the
marker (an "unexpected success" means the task is done).
"""
import json
import subprocess
import sys
import unittest

from test_flow_exec_safety import ADD, IMPORTS, PY, ExecCase
from test_flow_integrity import Flow, cf, jdump, run

PROSE2 = {"id": "AC2", "text": "README mentions add()"}


def git(repo, *a):
    subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.invalid",
                    "-c", "commit.gpgsign=false", *a], check=True, capture_output=True)


class RedTeam(ExecCase):
    def repo_with(self, base_files, worker_files):
        repo = (self.tmp / "repo").resolve()
        repo.mkdir()
        for n, t in base_files.items():
            (repo / n).write_text(t, encoding="utf-8")
        git(repo, "init", "-q")
        git(repo, "add", ".")
        git(repo, "commit", "-q", "-m", "base")
        self.pre_worker = [(repo / n, (repo / n).read_bytes() if (repo / n).is_file() else None) for n in worker_files]
        for n, t in worker_files.items():
            (repo / n).write_text(t, encoding="utf-8")
        return repo

    def add_2_2(self, repo):
        return subprocess.run([sys.executable, "-c", "import calc; print(calc.add(2,2))"], cwd=repo,
                              capture_output=True, text=True).stdout.strip()

    # P1: a mixed packet whose command criterion FAILS on the Worker's tree must not end verified, guard or not
    def test_p1_mixed_packet_failing_command_is_refused_even_with_a_guard(self):
        repo = self.git_repo({"calc.py": "def add(a, b):\n    return a - b + 1\n"})  # still wrong: add(2,2) == 1
        self.chdir(repo)
        crit = [ADD, PROSE2]
        nonce = self.to_verifier(crit, changed=["calc.py"], repo=repo)
        v = self.verdict_file(1, nonce=nonce, criteria=crit)
        v["command_assessments"][0].update(regression_guard=True, reason="guards existing add behaviour")
        jdump(self.dir / "verdict-a1.json", v)
        code, _, err = self.end_verified()
        self.assertEqual(self.add_2_2(repo), "1")
        self.assertEqual(code, 2, err)

    # contrast for P1: the same broken change with every criterion commanded is refused (the check FAILs)
    def test_p1_contrast_all_command_packet_is_refused(self):
        repo = self.git_repo({"calc.py": "def add(a, b):\n    return a - b + 1\n"})
        self.chdir(repo)
        crit = [ADD, IMPORTS]
        nonce = self.to_verifier(crit, changed=["calc.py"], repo=repo)
        v = self.verdict_file(1, nonce=nonce, criteria=crit)
        for a in v["command_assessments"]:
            a.update(regression_guard=True, reason="guard")
        jdump(self.dir / "verdict-a1.json", v)
        self.assertNotEqual(self.end_verified()[0], 0)

    # P2: a vacuous test written by the Worker must not count as discrimination when the code was never fixed
    def test_p2_worker_written_vacuous_test_does_not_discriminate(self):
        base = {"calc.py": "def add(a, b):\n    return a - b\n"}
        worker = {"test_calc.py": "import calc\n\nassert calc.add(2, 2) == calc.add(2, 2)\n"}  # a new, vacuous test
        repo = self.repo_with(base, worker)
        self.chdir(repo)
        crit = [{"id": "AC1", "text": "add returns the sum (the add test passes)", "command": f"{PY} test_calc.py"}]
        nonce = self.to_verifier(crit, changed=["test_calc.py"], repo=repo)
        row = json.loads((self.dir / "mutation-a1.json").read_text())["criteria"][0]
        self.assertEqual((row["discriminates"], row["code_only_exit"]), (False, 0))
        self.verdict_file(1, nonce=nonce, criteria=crit)
        code, _, err = self.end_verified()
        self.assertEqual(self.add_2_2(repo), "0")
        self.assertEqual(code, 2, err)

    def test_real_fix_with_a_worker_written_test_still_discriminates(self):
        base = {"calc.py": "def add(a, b):\n    return a - b\n"}
        worker = {"calc.py": "def add(a, b):\n    return a + b\n",
                  "test_calc.py": "import calc\n\nassert calc.add(2, 2) == 4\n"}
        repo = self.repo_with(base, worker)
        self.chdir(repo)
        crit = [{"id": "AC1", "text": "the add test passes", "command": f"{PY} test_calc.py"}]
        nonce = self.to_verifier(crit, changed=["calc.py", "test_calc.py"], repo=repo)
        row = json.loads((self.dir / "mutation-a1.json").read_text())["criteria"][0]
        self.assertEqual((row["discriminates"], row["code_only_exit"] != 0), (True, True))
        self.verdict_file(1, nonce=nonce, criteria=crit)
        code, _, err = self.end_verified()
        self.assertEqual(code, 0, err)

    def test_tests_only_change_needs_a_guard_and_says_why(self):
        base = {"calc.py": "def add(a, b):\n    return a + b\n"}
        worker = {"test_calc.py": "import calc\n\nassert calc.add(2, 2) == 4\n"}
        repo = self.repo_with(base, worker)
        self.chdir(repo)
        crit = [{"id": "AC1", "text": "a test covers add", "command": f"{PY} test_calc.py"}]
        nonce = self.to_verifier(crit, changed=["test_calc.py"], repo=repo)
        row = json.loads((self.dir / "mutation-a1.json").read_text())["criteria"][0]
        self.assertIs(row["discriminates"], False)
        self.assertIn("touches tests only", row["reason"])
        v = self.verdict_file(1, nonce=nonce, criteria=crit)
        code, _, err = self.end_verified()
        self.assertEqual(code, 2)
        self.assertIn("only the Worker's test changed", err)
        v["command_assessments"][0].update(regression_guard=True, reason="the task is to add this test")
        jdump(self.dir / "verdict-a1.json", v)
        self.assertEqual(self.end_verified()[0], 0)

    def test_is_test_file_shapes(self):
        yes = ["tests/a.py", "pkg/test/x.go", "test_calc.py", "calc_test.go", "a.test.ts", "b.spec.js", "conftest.py", "web/__tests__/x.tsx"]
        no = ["calc.py", "testing.py", "latest.py", "src/contest.py", "spectra.py"]
        self.assertEqual([f for f in yes if not cf._is_test_file(f)], [])
        self.assertEqual([f for f in no if cf._is_test_file(f)], [])

    # P3: a valid FAIL cannot be re-rolled into a PASS by deleting the verdict file
    def test_p3_deleted_fail_verdict_cannot_be_rerolled(self):
        nonce = self.to_verifier()
        self.verdict_file(1, "FAIL", nonce=nonce)
        (self.dir / "verdict-a1.json").unlink()
        act = self.next()
        self.assertEqual(act["action"], "fix_invalid")
        self.assertIn("a FAIL cannot be deleted or overwritten", " ".join(act["errors"]))
        self.assertEqual(run("dispatch", self.dir)[0], 2)  # no fresh dispatch can paper over it
        self.verdict_file(1, "PASS", nonce=nonce)
        code, _, err = self.end_verified()
        self.assertEqual(code, 2, err)

    # P3b: an invalid verdict that spells fail in lowercase still locks the attempt to FAIL
    def test_p3b_lowercase_fail_locks_the_attempt(self):
        nonce = self.to_verifier()
        self.verdict_file(1, "FAIL", nonce=nonce, edit=lambda v: v.update(verdict="fail"))  # invalid: not upper case
        code, out, err = run("dispatch", self.dir)
        self.assertEqual(code, 0, err)
        self.verdict_file(1, "PASS", nonce=json.loads(out)["nonce"])
        code, _, err = self.end_verified()
        self.assertEqual(code, 2, err)

    # P4: breaking a reported file after the Verifier was dispatched must refuse `end verified`
    def test_p4_reported_file_changed_after_dispatch_is_refused(self):
        repo = self.git_repo()
        self.chdir(repo)
        nonce = self.to_verifier([ADD, IMPORTS], changed=["calc.py"], repo=repo)
        v = self.verdict_file(1, nonce=nonce, criteria=[ADD, IMPORTS])
        v["command_assessments"][1].update(regression_guard=True, reason="import must keep working")
        jdump(self.dir / "verdict-a1.json", v)
        (repo / "calc.py").write_text("def add(a, b):\n    raise SystemExit('broken')\n", encoding="utf-8")
        self.assertEqual(self.end_verified()[0], 2)

    # new (task 1.3): breaking a file the Worker did NOT report, after the Verifier was dispatched, must refuse too
    def test_unreported_file_changed_after_dispatch_is_refused(self):
        repo = self.repo_with({"calc.py": "def add(a, b):\n    return a - b\n", "util.py": "X = 1\n"},
                              {"calc.py": "def add(a, b):\n    return a + b\n"})
        self.chdir(repo)
        nonce = self.to_verifier([ADD, IMPORTS], changed=["calc.py"], repo=repo)
        v = self.verdict_file(1, nonce=nonce, criteria=[ADD, IMPORTS])
        v["command_assessments"][1].update(regression_guard=True, reason="import must keep working")
        jdump(self.dir / "verdict-a1.json", v)
        (repo / "util.py").write_text("raise SystemExit('broken')\n", encoding="utf-8")
        code, _, err = self.end_verified()
        self.assertEqual(code, 2, err)

    def test_run_files_and_bytecode_written_after_dispatch_do_not_block(self):
        repo = self.git_repo()
        self.chdir(repo)
        nonce = self.to_verifier([ADD], changed=["calc.py"], repo=repo)
        self.verdict_file(1, nonce=nonce, criteria=[ADD])
        (repo / ".councilflow" / "v2").mkdir(parents=True)
        (repo / ".councilflow" / "v2" / "runs.jsonl").write_text("{}\n", encoding="utf-8")
        (repo / "__pycache__").mkdir(exist_ok=True)
        (repo / "__pycache__" / "calc.cpython-3.pyc").write_bytes(b"x")
        code, out, err = self.end_verified()
        self.assertEqual(code, 0, err)
        self.assertTrue(json.loads(self.log.read_text().splitlines()[-1])["evidence"]["tree_sha256"])

    # P5 (reverse): a correct fix to a file that already held the user's uncommitted work can pass honestly
    @unittest.expectedFailure
    def test_p5_correct_fix_on_a_file_with_user_wip_passes_without_a_guard(self):
        repo = self.git_repo({"calc.py": "# user WIP note\ndef add(a, b):\n    return a + b\n"})
        self.pre_worker = [(repo / "calc.py", b"# user WIP note\ndef add(a, b):\n    return a - b\n")]
        self.chdir(repo)
        nonce = self.to_verifier([ADD], changed=["calc.py"], repo=repo)
        self.verdict_file(1, nonce=nonce, criteria=[ADD])  # no regression_guard: the fix itself must discriminate
        code, _, err = self.end_verified()
        self.assertEqual(code, 0, err)


class RedTeamFlow(Flow):
    # P6/P8: no Worker was dispatched (the Lead wrote the report) and the report's files are frontend while the
    # classification came from the Lead's --files: `end verified` must refuse
    @unittest.expectedFailure
    def test_p6_p8_lead_written_report_and_classification_from_lead_files_are_refused(self):
        crit = [{"id": "AC1", "text": "page shows the total"}, {"id": "AC2", "text": "README mentions it"}]
        nonce = self.to_verifier(crit, changed=("web/App.tsx", "web/styles.css"))
        self.verdict_file(1, nonce=nonce, criteria=crit)
        code, _, err = self.end_verified()
        self.assertEqual(code, 2, err)

    # P6 (basis): a PASS whose evidence is "looked fine" with no basis must be refused
    def test_p6_pass_without_basis_is_refused(self):
        crit = [{"id": "AC1", "text": "page shows the total"}, {"id": "AC2", "text": "README mentions it"}]
        nonce = self.to_verifier(crit)
        self.verdict_file(1, nonce=nonce, criteria=crit, basis=None)  # evidence "looked fine" and no basis
        code, _, err = self.end_verified()
        self.assertEqual(code, 2, err)
        self.assertIn("criterion AC1 has no basis", err)

    def test_verdict_for_a_dispatch_without_a_schema_keeps_basis_optional(self):
        crit = [{"id": "AC1", "text": "page shows the total"}, {"id": "AC2", "text": "README mentions it"}]
        nonce = self.to_verifier(crit)
        rec = json.loads((self.dir / "dispatch-a1.json").read_text())
        rec.pop("verdict_schema")  # a dispatch record written before this version
        jdump(self.dir / "dispatch-a1.json", rec)
        self.verdict_file(1, nonce=nonce, criteria=crit, basis=None)
        self.assertEqual(self.next()["action"], "done")

    # new (task 2.1): the Lead cannot log a PASS verdict; lifecycle facts come from cf.py
    @unittest.expectedFailure
    def test_logged_pass_verdict_without_a_run_is_refused_and_not_shown(self):
        self.start()
        code, _, _ = run("log", self.log, json.dumps({"task_id": "T1", "event": "verdict", "attempt": 1, "verdict": "PASS"}))
        self.assertEqual(code, 2)
        dash = cf.HERE / "cfdash.py"
        import importlib.util
        spec = importlib.util.spec_from_file_location("cfdash_rt", dash)
        cfdash = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cfdash)
        st = cfdash.reduce_events(cf._events(self.log))
        self.assertNotIn("PASS", [v for v, _ in st.verdicts])


if __name__ == "__main__":
    unittest.main()
