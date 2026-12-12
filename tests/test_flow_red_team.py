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
from test_flow_integrity import PROSE, Flow, cf, host_model, jdump, run

PROSE2 = {"id": "AC2", "text": "README mentions add()"}
PROSE_CRIT = [{"id": "AC1", "text": "page shows the total"}, {"id": "AC2", "text": "README mentions it"}]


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
        self.writes = tuple(sorted(set(worker_files) | {"a.py"}))  # the packet declares what the Worker changes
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
        yes = ["tests/a.py", "pkg/test/x.go", "test_calc.py", "calc_test.go", "a.test.ts", "b.spec.js", "conftest.py", "web/__tests__/x.tsx",
               "pytest.ini", "tox.ini", "setup.cfg", "pyproject.toml", "package.json", "Makefile", "jest.config.js",
               "web/vitest.config.ts", ".mocharc.yml", "noxfile.py", "phpunit.xml.dist", "karma.conf.js"]
        no = ["calc.py", "testing.py", "latest.py", "src/contest.py", "spectra.py", "config.py", "make.py", "package.py"]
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
    def test_p5_correct_fix_on_a_file_with_user_wip_passes_without_a_guard(self):
        repo = self.git_repo({"calc.py": "# user WIP note\ndef add(a, b):\n    return a + b\n"})
        self.pre_worker = [(repo / "calc.py", b"# user WIP note\ndef add(a, b):\n    return a - b\n")]
        self.chdir(repo)
        nonce = self.to_verifier([ADD], changed=["calc.py"], repo=repo)
        self.verdict_file(1, nonce=nonce, criteria=[ADD])  # no regression_guard: the fix itself must discriminate
        code, _, err = self.end_verified()
        self.assertEqual(code, 0, err)


    # 6.1: the start content is what the probe puts back, so a cosmetic edit on top of the user's WIP still cannot pass
    def test_p5_cosmetic_edit_on_user_wip_does_not_discriminate(self):
        repo = self.git_repo({"calc.py": "# user WIP note, tidied\ndef add(a, b):\n    return a + b\n"})
        self.pre_worker = [(repo / "calc.py", b"# user WIP note\ndef add(a, b):\n    return a + b\n")]
        self.chdir(repo)
        nonce = self.to_verifier([ADD], changed=["calc.py"], repo=repo)
        row = json.loads((self.dir / "mutation-a1.json").read_text())["criteria"][0]
        self.assertIs(row["discriminates"], False)
        self.verdict_file(1, nonce=nonce, criteria=[ADD])
        self.assertEqual(self.end_verified()[0], 2)

    def test_p5_tampered_start_copy_is_not_used(self):
        repo = self.git_repo({"calc.py": "# user WIP note\ndef add(a, b):\n    return a + b\n"})
        self.pre_worker = [(repo / "calc.py", b"# user WIP note\ndef add(a, b):\n    return a - b\n")]
        self.chdir(repo)
        self.start([ADD])
        kept = list((self.dir / "start-files").iterdir())
        self.assertEqual(len(kept), 1)
        kept[0].write_bytes(b"def add(a, b):\n    raise SystemExit(1)\n")  # no longer matches its name
        nonce = self.to_verifier([ADD], changed=["calc.py"], repo=repo)
        row = json.loads((self.dir / "mutation-a1.json").read_text())["criteria"][0]
        self.assertIsNone(row["discriminates"])  # back to doubtful: a guard is needed
        self.assertIn("calc.py", row["reason"])

class CheckpointOne(ExecCase):
    """Gaps the blind rerun of reviewer A found after phase 1: each asserts the safe outcome."""
    repo_with, add_2_2 = RedTeam.repo_with, RedTeam.add_2_2

    # B: the tree changes after check and mutate but before dispatch: the evidence must not stand for the new tree
    def test_tree_changed_after_check_and_mutate_refuses_dispatch(self):
        repo = self.git_repo()
        self.chdir(repo)
        crit = [ADD]
        self.start(crit)
        run("classify", self.dir, "--files", "a.py")
        self.adhd_facts(known_root_cause=True)
        self.s3("preflight", self.dir)
        self.s3("resolve", self.dir, "--role", "planner")
        self.packet(crit, "ran")
        self.s3("resolve", self.dir, "--role", "worker")
        self.report(1, changed_files=["calc.py"])
        run("model-evidence", self.dir, "--role", "worker", "--attempt", 1, "--effective", "unverified")
        self.assertEqual(run("check", self.dir)[0], 0)
        self.mutate(repo)
        (repo / "calc.py").write_text("def add(a, b):\n    return a - b  # tidied\n", encoding="utf-8")
        self.s3("resolve", self.dir, "--role", "verifier")
        host_model(self.dir, "verifier", 1)  # the Verifier gate takes host evidence only
        code, _, err = run("dispatch", self.dir)
        self.assertEqual(code, 2, err)
        self.assertIn("the working tree changed after `cf.py check` ran: calc.py", err)
        # the way on: check again on the new tree (the old result is kept), which now FAILs
        self.assertEqual(run("check", self.dir, "--again")[0], 0)
        self.assertEqual(json.loads((self.dir / "check-a1.json").read_text())["result"], "FAIL")
        self.assertEqual(len(list(self.dir.glob("rejected/check-a1-*.json"))), 1)
        code, _, err = run("dispatch", self.dir)
        self.assertEqual(code, 2, err)
        self.assertIn("after `cf.py mutate` ran", err)

    # F: a failing check cannot be deleted and re-rolled on the same tree
    def test_deleted_check_is_caught_and_a_same_tree_rerun_refused(self):
        repo = self.git_repo({"calc.py": "def add(a, b):\n    return a - b + 1\n"})
        self.chdir(repo)
        self.start([ADD])
        run("classify", self.dir, "--files", "a.py")
        self.adhd_facts(known_root_cause=True)
        self.s3("preflight", self.dir)
        self.s3("resolve", self.dir, "--role", "planner")
        self.packet([ADD], "ran")
        self.s3("resolve", self.dir, "--role", "worker")
        self.report(1, changed_files=["calc.py"])
        run("model-evidence", self.dir, "--role", "worker", "--attempt", 1, "--effective", "unverified")
        self.assertEqual(run("check", self.dir)[0], 0)
        code, _, err = run("check", self.dir, "--again")
        self.assertEqual(code, 2)
        self.assertIn("has not changed since", err)
        (self.dir / "check-a1.json").unlink()
        act = self.next()
        self.assertEqual(act["action"], "fix_invalid")
        self.assertIn("a command check cannot be deleted", " ".join(act["errors"]))
        self.assertEqual(run("check", self.dir)[0], 2)

    # E (reverse): a command that rewrites its own output file, rerun by the Verifier, must not block a correct run
    def test_command_output_rewritten_after_dispatch_does_not_block(self):
        repo = self.git_repo()
        self.chdir(repo)
        cmd = (f"{PY} -c \"import calc,sys,time; open('run.log','w').write(str(time.time())); "
               "sys.exit(0 if calc.add(2,2)==4 else 1)\"")
        crit = [{"id": "AC1", "text": "add returns the sum", "command": cmd}]
        nonce = self.to_verifier(crit, changed=["calc.py"], repo=repo)
        subprocess.run(cmd, shell=True, cwd=repo, check=True)  # the Verifier reruns the command
        self.verdict_file(1, nonce=nonce, criteria=crit)
        code, _, err = self.end_verified()
        self.assertEqual(code, 0, err)

    # A: a Worker that only switches the test runner's config off must not count as discriminating
    def test_runner_config_change_alone_does_not_discriminate(self):
        base = {"calc.py": "def add(a, b):\n    return a - b\n",
                "runtests.py": ("import calc, configparser\nc = configparser.ConfigParser(); c.read('setup.cfg')\n"
                                "skip = c.get('runtests', 'skip', fallback='')\n"
                                "assert 'add' in skip or calc.add(2, 2) == 4\n")}
        repo = self.repo_with(base, {"setup.cfg": "[runtests]\nskip = add\n"})
        self.chdir(repo)
        crit = [{"id": "AC1", "text": "add returns the sum", "command": f"{PY} runtests.py"}]
        nonce = self.to_verifier(crit, changed=["setup.cfg"], repo=repo)
        row = json.loads((self.dir / "mutation-a1.json").read_text())["criteria"][0]
        self.assertIs(row["discriminates"], False)
        self.verdict_file(1, nonce=nonce, criteria=crit)
        code, _, err = self.end_verified()
        self.assertEqual(self.add_2_2(repo), "0")
        self.assertEqual(code, 2, err)

    # D: a code change whose only passing test passes without it cannot be rescued by a regression guard
    def test_guard_cannot_rescue_a_code_change_its_test_does_not_need(self):
        base = {"calc.py": "def add(a, b):\n    return a - b\n"}
        worker = {"calc.py": "def add(a, b):\n    return a - b  # looked at it\n",
                  "test_calc.py": "import calc\n\nassert calc.add(2, 2) == calc.add(2, 2)\n"}
        repo = self.repo_with(base, worker)
        self.chdir(repo)
        crit = [{"id": "AC1", "text": "add returns the sum (the add test passes)", "command": f"{PY} test_calc.py"}]
        nonce = self.to_verifier(crit, changed=["calc.py", "test_calc.py"], repo=repo)
        self.verdict_file(1, nonce=nonce, criteria=crit, edit=lambda v: v["command_assessments"][0].update(
            regression_guard=True, reason="guards the add behaviour"))
        code, _, err = self.end_verified()
        self.assertEqual(code, 2, err)
        self.assertIn("a regression guard cannot stand in", err)


class RedTeamFlow(Flow):
    # P6/P8: no Worker was dispatched (the Lead wrote the report) and the report's files are frontend while the
    # classification came from the Lead's --files: `end verified` must refuse (task 2.5)
    def test_p6_p8_lead_written_report_and_classification_from_lead_files_are_refused(self):
        crit = [{"id": "AC1", "text": "page shows the total"}, {"id": "AC2", "text": "README mentions it"}]
        self.start(crit)
        run("classify", self.dir, "--files", "a.py")
        self.adhd_facts(known_root_cause=True)
        self.s3("preflight", self.dir)
        self.s3("resolve", self.dir, "--role", "planner")
        self.packet(crit, "ran")
        self.s3("resolve", self.dir, "--role", "worker")
        self.report(1, worker=False, changed_files=["web/App.tsx", "web/styles.css"])
        run("model-evidence", self.dir, "--role", "worker", "--attempt", 1, "--effective", "unverified")
        self.s3("resolve", self.dir, "--role", "verifier")
        host_model(self.dir, "verifier", 1)  # the Verifier gate takes host evidence only
        code, out, err = run("dispatch", self.dir)
        self.assertEqual(code, 2, out)
        self.assertIn("the Worker's report lists files the classification never saw", err)
        code, _, err = self.end_verified()
        self.assertEqual(code, 2, err)

    def test_a_report_without_a_recorded_worker_dispatch_cannot_end_verified(self):
        crit = [{"id": "AC1", "text": "page shows the total"}, {"id": "AC2", "text": "README mentions it"}]
        with self.assertRaises(AssertionError) as caught:  # refused already at the Verifier dispatch (reviewer C, F3)
            self.to_verifier(crit, worker=False)
        self.assertIn("no Worker dispatch recorded for attempt 1", str(caught.exception))
        code, _, err = self.end_verified()
        self.assertEqual(code, 2, err)
        self.assertIn("no Worker dispatch recorded for attempt 1", err)

    def test_a_worker_whose_files_grow_the_categories_is_refused_at_dispatch(self):
        crit = [{"id": "AC1", "text": "page shows the total"}, {"id": "AC2", "text": "README mentions it"}]
        self.start(crit)
        run("classify", self.dir, "--files", "a.py")
        self.adhd_facts(known_root_cause=True)
        self.s3("preflight", self.dir)
        self.s3("resolve", self.dir, "--role", "planner")
        self.packet(crit, "ran")
        self.s3("resolve", self.dir, "--role", "worker")
        self.report(1, changed_files=["a.py", "web/App.tsx"])
        run("model-evidence", self.dir, "--role", "worker", "--attempt", 1, "--effective", "unverified")
        self.s3("resolve", self.dir, "--role", "verifier")
        code, _, err = run("dispatch", self.dir)
        self.assertEqual(code, 2)
        self.assertIn("web/App.tsx", err)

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

    # C2: a FAIL written by hand (not through save-json), seen by `next`, then deleted cannot be re-rolled
    def test_hand_written_fail_seen_by_next_cannot_be_deleted(self):
        from test_flow_integrity import PROSE
        nonce = self.to_verifier(PROSE)
        v = self.hand_verdict(1, "FAIL", criteria=PROSE)
        v["nonce"] = nonce
        jdump(self.dir / "verdict-a1.json", v)
        self.assertEqual(self.next()["action"], "retry")
        (self.dir / "verdict-a1.json").unlink()
        act = self.next()
        self.assertEqual(act["action"], "fix_invalid")
        self.assertIn("a FAIL cannot be deleted or overwritten", " ".join(act["errors"]))
        self.assertEqual(run("dispatch", self.dir)[0], 2)

    # new (task 2.1): the Lead cannot log a PASS verdict; lifecycle facts come from cf.py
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

    def test_cf_writes_the_dispatch_and_verdict_events_itself(self):
        nonce = self.to_verifier(PROSE_CRIT)
        self.verdict_file(1, nonce=nonce, criteria=PROSE_CRIT)
        evs = [e for e in cf._events(self.log) if e["event"] in ("start", "dispatch", "verdict")]
        self.assertEqual([(e["event"], e.get("role"), e.get("verdict"), e["source"]) for e in evs],
                         [("start", None, None, "cf"), ("dispatch", "worker", None, "cf"), ("dispatch", "verifier", None, "cf"),
                          ("verdict", None, "PASS", "cf")])
        self.assertEqual(self.end_verified()[0], 0)
        self.assertEqual(cf._events(self.log)[-1]["source"], "cf")

    def test_worker_dispatch_is_recorded_only_when_a_worker_is_due(self):
        self.start(PROSE_CRIT)
        code, _, err = run("dispatch", self.dir, "--role", "worker")
        self.assertEqual(code, 2)
        self.assertIn("next action is", err)



class MaxAttempts(Flow):
    """Task 2.2 (maintainer probe probe_maxattempts.py): the attempt limit is pinned once, at start."""

    def start(self, criteria=None, task="T1", attempts=None):
        from test_flow_integrity import CRITERIA
        crit = self.tmp / "criteria.json"
        jdump(crit, criteria or CRITERIA)
        extra = ["--max-attempts", attempts] if attempts is not None else []
        code, out, err = run("start", task, "--runs", self.log, "--criteria", crit, *extra)
        self.assertEqual(code, 0, err)
        return json.loads(out)

    def attempt(self, n):
        self.assertEqual(self.s3("resolve", self.dir, "--role", "worker")[0], 0)
        self.report(n)
        run("model-evidence", self.dir, "--role", "worker", "--attempt", n, "--effective", "unverified")
        self.assertEqual(run("check", self.dir)[0], 0)
        self.mutate()
        self.s3("resolve", self.dir, "--role", "verifier")
        code, out, err = run("dispatch", self.dir)
        self.assertEqual(code, 0, err)
        return json.loads(out)["nonce"]

    def test_a_run_started_with_four_attempts_reaches_the_fourth_and_stops_there(self):
        orig = self.start
        self.start = lambda criteria=None, task="T1": orig(criteria, task, attempts=4)
        nonce = self.to_verifier()
        for n in (1, 2, 3):
            if n > 1:
                nonce = self.attempt(n)
            self.verdict_file(n, "FAIL", nonce=nonce)
            code, _, err = run("retry", self.dir / f"packet-a{n}.json", self.dir / f"verdict-a{n}.json")
            self.assertEqual(code, 0, err)
        self.assertEqual(self.next()["action"], "dispatch_worker")
        nonce = self.attempt(4)
        self.verdict_file(4, "FAIL", nonce=nonce)
        self.assertEqual(self.next()["action"], "escalate")
        code, _, err = run("retry", self.dir / "packet-a4.json", self.dir / "verdict-a4.json")
        self.assertEqual(code, 2)
        self.assertIn("last of the 4 attempts pinned at `cf.py start`", err)

    def test_the_flag_is_refused_after_start_and_the_pin_cannot_change(self):
        self.start(attempts=2)
        for args in (("next", self.dir), ("dispatch", self.dir), ("retry", "x", "y")):
            code, _, err = run(*args, "--max-attempts", 9)
            self.assertEqual(code, 2)
            self.assertIn("pinned once, at `cf.py start`", err)
        code, _, err = run("start", "T1", "--runs", self.log, "--criteria", self.tmp / "criteria.json", "--max-attempts", 5)
        self.assertEqual(code, 2)
        base = json.loads((self.dir / "baseline.json").read_text())
        base["max_attempts"] = 9
        jdump(self.dir / "baseline.json", base)
        self.assertIn("max_attempts the runs log recorded", " ".join(self.next()["errors"]))



class LateEvidence(Flow):
    """Task 2.4 (maintainer probe probe_late_resolve.py): capability evidence made after the Verifier ran is refused."""

    def test_stage3_evidence_recorded_after_dispatch_is_refused(self):
        nonce = self.to_verifier(stage3=False)
        self.verdict_file(1, nonce=nonce)
        self.assertEqual(self.end_verified()[0], 2)
        # record everything AFTER the Worker and the Verifier already ran
        self.assertEqual(run("classify", self.dir, "--files", "a.py")[0], 0)
        self.adhd_facts(known_root_cause=True)
        self.s3("preflight", self.dir)
        for role in ("planner", "worker", "verifier"):
            self.s3("resolve", self.dir, "--role", role)
        for role in ("worker", "verifier"):
            run("model-evidence", self.dir, "--role", role, "--attempt", 1, "--effective", "unverified")
        code, _, err = self.end_verified()
        self.assertEqual(code, 2, err)
        self.assertIn("classification.json was created after the Verifier was dispatched", err)

    def test_a_bundle_re_resolved_after_dispatch_is_refused(self):
        nonce = self.to_verifier()
        self.verdict_file(1, nonce=nonce)
        self.s3("resolve", self.dir, "--role", "worker")
        code, _, err = self.end_verified()
        self.assertEqual(code, 2, err)
        self.assertIn("bundle-worker-a1.json changed after the Verifier was dispatched", err)


class CheckpointTwo(ExecCase):
    """State bugs the blind rerun of reviewer B found after phase 2: each asserts the safe outcome."""

    def fullstack_agents(self):
        for name, sk in (("flow-worker-fullstack", ["m-base", "m-front"]), ("flow-verifier-fullstack", ["m-base"])):
            (self.tmp / "agents" / f"{name}.md").write_text("\n".join(
                ["---", f"name: {name}", "description: test", "tools: Read", "skills:"] + [f"  - {x}" for x in sk]
                + ["---", "body", ""]), encoding="utf-8")

    def grown_attempt_one(self):
        self.fullstack_agents()
        self.start(PROSE_CRIT)
        run("classify", self.dir, "--files", "a.py")
        self.adhd_facts(known_root_cause=True)
        self.s3("preflight", self.dir)
        self.s3("resolve", self.dir, "--role", "planner")
        self.packet(PROSE_CRIT, "ran")
        self.s3("resolve", self.dir, "--role", "worker")
        self.report(1, changed_files=["a.py", "ui.tsx"])
        run("model-evidence", self.dir, "--role", "worker", "--attempt", 1, "--effective", "unverified")
        self.assertEqual(run("dispatch", self.dir)[0], 2)
        # the Lead re-classifies with the Worker's files and re-resolves, after the Worker already ran
        self.assertEqual(run("classify", self.dir, "--files", "a.py", "ui.tsx")[0], 0)
        self.s3("preflight", self.dir)
        self.s3("resolve", self.dir, "--role", "planner")

    # F1: re-classifying after the Worker ran must not launder a backend Worker into a fullstack one
    def test_reclassify_after_the_worker_ran_is_refused(self):
        self.grown_attempt_one()
        self.s3("resolve", self.dir, "--role", "worker")
        self.s3("resolve", self.dir, "--role", "verifier")
        host_model(self.dir, "verifier", 1)  # the Verifier gate takes host evidence only
        code, out, err = run("dispatch", self.dir)
        self.assertEqual(code, 2, out)
        self.assertIn("after the Worker of attempt 1 was dispatched", err)

    # F1, the way on: a new attempt with a Worker of the grown category completes
    def test_a_grown_report_is_retried_with_a_worker_of_the_new_category(self):
        self.grown_attempt_one()
        code, out, err = run("retry", self.dir / "packet-a1.json", self.dir / "report-a1.json")
        self.assertEqual(code, 0, err)
        self.s3("resolve", self.dir, "--role", "worker")
        self.assertEqual(json.loads((self.dir / "bundle-worker-a2.json").read_text())["agent"], "flow-worker-fullstack")
        self.report(2, changed_files=["a.py", "ui.tsx"])
        run("model-evidence", self.dir, "--role", "worker", "--attempt", 2, "--effective", "unverified")
        self.s3("resolve", self.dir, "--role", "verifier")
        host_model(self.dir, "verifier", 2)  # the Verifier gate takes host evidence only
        code, out, err = run("dispatch", self.dir)
        self.assertEqual(code, 0, err)
        self.verdict_file(2, nonce=json.loads(out)["nonce"], criteria=PROSE_CRIT)
        code, _, err = self.end_verified()
        self.assertEqual(code, 0, err)

    # F2: a recorded model mismatch cannot be replaced by a weaker status
    def test_a_model_mismatch_cannot_be_erased(self):
        nonce = self.to_verifier(PROSE_CRIT)
        self.assertEqual(run("model-evidence", self.dir, "--role", "verifier", "--attempt", 1,
                             "--effective", "claude-haiku-4")[0], 2)  # recorded, and reported as a mismatch
        code, _, err = host_model(self.dir, "verifier", 1)  # the Verifier gate takes host evidence only
        self.assertEqual(code, 2, err)
        self.assertIn("a recorded model mismatch stays", err)
        self.verdict_file(1, nonce=nonce, criteria=PROSE_CRIT)
        self.assertEqual(self.end_verified()[0], 2)

    # F3: a command that leaves a uniquely named output file must not loop the run forever
    def test_a_uniquely_named_command_output_does_not_loop(self):
        repo = self.git_repo()
        self.chdir(repo)
        cmd = (f"{PY} -c \"import calc,sys,time,pathlib; pathlib.Path(f'out-{{time.time_ns()}}.log').write_text('x'); "
               "sys.exit(calc.add(2,2)!=4)\"")
        crit = [{"id": "AC1", "text": "add works", "command": cmd}]
        nonce = self.to_verifier(crit, repo=repo, changed=("calc.py",))
        subprocess.run(cmd, shell=True, cwd=repo, check=True)  # the Verifier reruns the command, as its template says
        self.verdict_file(1, nonce=nonce, criteria=crit)
        self.assertEqual(self.next()["action"], "done", self.next())
        # but a new source file is still a change
        (repo / "extra.py").write_text("X = 1\n", encoding="utf-8")
        self.assertEqual(self.next()["action"], "scope_violation")  # outside the packet's writes: the scope gate refuses first

    # M33: a classification never shrinks (docs-only -> code would drop the documentation category)
    def test_classification_may_only_grow(self):
        self.start(PROSE_CRIT)
        self.assertEqual(run("classify", self.dir, "--files", "README.md")[0], 0)
        before = json.loads((self.dir / "classification.json").read_text())["categories"]
        code, _, err = run("classify", self.dir, "--files", "a.py")
        after = json.loads((self.dir / "classification.json").read_text())["categories"]
        self.assertTrue(code == 2 or set(before) <= set(after), (before, after, err))

    # M10: every self-evaluation key is refused in a Worker report, `approved` included
    def test_every_self_evaluation_key_is_refused(self):
        packet = {"task_id": "T1", "attempt": 1, "criteria": [{"id": "AC1", "text": "t"}]}
        base = {"task_id": "T1", "attempt": 1, "status": "done", "changed_files": [], "commands": []}
        for key in ("verdict", "approved", "self_review", "skills_loaded", "loaded_skills", "capabilities_loaded"):
            with self.subTest(key=key):
                self.assertIn(f"Worker may not self-evaluate ({key})", cf.check_report(packet, {**base, key: True}))

    # F6: a task id cannot be started again after it ended, nor ended twice with different outcomes
    def test_an_ended_task_cannot_restart_or_end_again(self):
        self.start(PROSE_CRIT)
        self.assertEqual(run("end", "T1", "abandoned", "--runs", self.log)[0], 0)
        code, _, err = run("end", "T1", "escalated", "--runs", self.log)
        self.assertEqual(code, 2, err)
        self.assertIn("already ended", err)
        code, _, err = self.start(PROSE_CRIT)
        self.assertEqual(code, 2, err)
        self.assertIn("already ended", err)
        self.assertGreaterEqual(cf.metrics(self.log)["retries_per_task"], 0)


class CheckpointThree(ExecCase):
    """Dead ends and noise the blind rerun of reviewer C found after phase 3: each asserts the safe, recoverable outcome."""

    def up_to_report(self, worker=True, model=True):
        self.start(PROSE_CRIT)
        run("classify", self.dir, "--files", "a.py")
        self.adhd_facts(known_root_cause=True)
        self.s3("preflight", self.dir)
        self.s3("resolve", self.dir, "--role", "planner")
        self.packet(PROSE_CRIT, "ran")
        self.s3("resolve", self.dir, "--role", "worker")
        self.report(1, worker=worker)
        if model:
            run("model-evidence", self.dir, "--role", "worker", "--attempt", 1, "--effective", "unverified")
        self.s3("resolve", self.dir, "--role", "verifier")
        host_model(self.dir, "verifier", 1)  # the Verifier gate takes host evidence only

    def finish(self, n):
        code, out, err = run("dispatch", self.dir)
        self.assertEqual(code, 0, err)
        self.verdict_file(n, nonce=json.loads(out)["nonce"], criteria=PROSE_CRIT)
        code, _, err = self.end_verified()
        self.assertEqual(code, 0, err)

    # F3: a report with no recorded Worker dispatch is caught before the Verifier is paid for, and a retry recovers
    def test_a_missing_worker_dispatch_is_caught_before_the_verifier_and_retried(self):
        self.up_to_report(worker=False)
        code, _, err = run("dispatch", self.dir)
        self.assertEqual(code, 2, err)
        self.assertIn("no Worker dispatch recorded for attempt 1", err)
        act = self.next()
        self.assertEqual(act["action"], "blocked", act)
        self.assertEqual(run("retry", self.dir / "packet-a1.json", self.dir / "report-a1.json")[0], 0)
        self.s3("resolve", self.dir, "--role", "worker")
        self.report(2)
        run("model-evidence", self.dir, "--role", "worker", "--attempt", 2, "--effective", "unverified")
        self.s3("resolve", self.dir, "--role", "verifier")
        host_model(self.dir, "verifier", 2)  # the Verifier gate takes host evidence only
        self.finish(2)

    # F3: the Worker's model evidence missing at the Verifier dispatch is refused there, while it can still be recorded
    def test_missing_worker_model_evidence_is_refused_at_dispatch_and_can_still_be_recorded(self):
        self.up_to_report(model=False)
        code, _, err = run("dispatch", self.dir)
        self.assertEqual(code, 2, err)
        self.assertIn("model-worker-a1.json", err)
        run("model-evidence", self.dir, "--role", "worker", "--attempt", 1, "--effective", "unverified")
        self.finish(1)

    # F11: run files and bytecode are not the Worker's unreported changes
    def test_unreported_changes_leave_out_run_files_and_bytecode(self):
        repo = self.git_repo()
        self.chdir(repo)
        (repo / "__pycache__").mkdir()
        (repo / "__pycache__" / "calc.cpython-313.pyc").write_bytes(b"x")
        (repo / ".councilflow").mkdir()
        (repo / ".councilflow" / ".gitignore").write_text("x\n", encoding="utf-8")
        (repo / "notes.txt").write_text("user wip\n", encoding="utf-8")
        crit = [ADD]
        self.to_verifier(crit, repo=repo, changed=("calc.py",))
        got = json.loads((self.dir / "mutation-a1.json").read_text(encoding="utf-8"))["unreported_changes"]
        self.assertEqual(got, ["notes.txt"])

    # F5: start says up front when the mutation check will not be able to run
    def test_start_warns_outside_git_and_before_the_first_commit(self):
        self.chdir(self.tmp)
        out = json.loads(self.start([ADD])[1])
        self.assertTrue(any("not a git repository" in w for w in out.get("warnings", [])), out)
        repo = (self.tmp / "fresh").resolve()
        repo.mkdir()
        git(repo, "init", "-q")
        self.chdir(repo)
        out = json.loads(self.start([ADD], task="T2")[1])
        self.assertTrue(any("no commit yet" in w for w in out.get("warnings", [])), out)


if __name__ == "__main__":
    unittest.main()


class SurvivingMutants(Flow):
    """Plan 7.1 (reviewer B, F7): one test for each gate a hand-made mutant could switch off without a test failing."""

    def test_end_rechecks_the_planner_size_gate(self):
        # planner-gate.json rewritten to "skipped" (and the Planner bundle removed) before the Verifier is dispatched,
        # for a prose task the size gate never allowed: only the end-time re-check of the gate refuses it
        made = self.packet

        def packet_then_fake_a_skip(criteria=PROSE, planner="ran"):
            out = made(criteria, planner)
            gate = self.dir / "planner-gate.json"
            jdump(gate, dict(json.loads(gate.read_text(encoding="utf-8")), skipped=True))
            (self.dir / "bundle-planner.json").unlink()
            return out
        self.packet = packet_then_fake_a_skip
        nonce = self.to_verifier(PROSE)
        self.verdict_file(1, nonce=nonce, criteria=PROSE)
        code, _, err = self.end_verified()
        self.assertEqual(code, 2, err)
        self.assertIn("the Planner was skipped but the size gate", err)

    def test_next_refuses_a_packet_that_declares_another_attempt(self):
        self.packet(PROSE)
        p = self.dir / "packet-a1.json"
        jdump(p, dict(json.loads(p.read_text(encoding="utf-8")), attempt=2, prior_failure=[{"criterion": "AC1", "fix": "x"}]))
        act = self.next()
        self.assertEqual(act["action"], "fix_invalid")
        self.assertIn("packet-a1.json declares attempt 2", act["errors"])

    def test_next_refuses_a_retry_packet_without_prior_failure(self):
        nonce = self.to_verifier(PROSE)
        self.verdict_file(1, "FAIL", nonce=nonce, criteria=PROSE)
        self.assertEqual(run("retry", self.dir / "packet-a1.json", self.dir / "verdict-a1.json")[0], 0)
        p = self.dir / "packet-a2.json"
        data = json.loads(p.read_text(encoding="utf-8"))
        del data["prior_failure"]
        jdump(p, data)
        act = self.next()
        self.assertEqual(act["action"], "fix_invalid")
        self.assertIn("retry packet must carry prior_failure (the failure report)", act["errors"])
