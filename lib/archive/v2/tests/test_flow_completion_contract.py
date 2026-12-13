"""Negative tests for completion conditions that docs/technical/trust-model.md cites and no other test covered.

Each test edits one run file through the same paths an accidental agent could (a wrong task or attempt, a
contradictory row, a copied run directory) and asserts the specific refusal. Set CF_UNDER_TEST (see
test_flow_integrity.py) to run them against a cf.py with the enforcing check removed.
"""
import json
import shutil
import unittest

from test_flow_integrity import Flow, CRITERIA, PROSE, cf, jdump, run

WRONG_BINDING = (("task_id", "OTHER"), ("attempt", 2))
MALFORMED = "dispatch record is malformed or belongs to another task/attempt"


class RunFileBindingTests(Flow):
    """check, mutation and dispatch files belong to one task and one attempt."""

    def load(self, name):
        return json.loads((self.dir / name).read_text(encoding="utf-8"))

    def through_check(self):
        self.packet()
        self.report(1)
        self.assertEqual(run("check", self.dir)[0], 0)

    def refused_for(self, name, *needles):
        act = self.next()
        self.assertEqual((act["action"], act["file"]), ("fix_invalid", str(self.dir / name)))
        for n in needles:
            self.assertIn(n, " ".join(act["errors"]))
        self.assertEqual(run("dispatch", self.dir)[0], 2)

    def test_a_check_result_for_another_task_or_attempt_is_refused(self):
        self.through_check()
        good = self.load("check-a1.json")
        for field, value in WRONG_BINDING:
            jdump(self.dir / "check-a1.json", {**good, field: value})
            self.refused_for("check-a1.json", "check result task_id/attempt must match the packet")

    def test_a_check_pass_that_contradicts_its_criterion_rows_is_refused(self):
        self.through_check()
        c = self.load("check-a1.json")
        self.assertEqual(c["result"], "PASS")
        c["criteria"][0].update(result="fail", exit=1)
        jdump(self.dir / "check-a1.json", c)
        self.refused_for("check-a1.json", "check result PASS contradicts its criterion rows")

    def test_a_mutation_result_for_another_task_or_attempt_is_refused(self):
        self.through_check()
        self.mutate()
        good = self.load("mutation-a1.json")
        for field, value in WRONG_BINDING:
            jdump(self.dir / "mutation-a1.json", {**good, field: value})
            self.refused_for("mutation-a1.json", "mutation result task_id/attempt must match the packet")

    def test_a_dispatch_record_for_another_task_attempt_or_role_is_refused(self):
        nonce = self.to_verifier()
        good = self.load("dispatch-a1.json")
        for field, value in (*WRONG_BINDING, ("role", "worker"), ("locked_outcome", "PASS")):
            jdump(self.dir / "dispatch-a1.json", {**good, field: value})
            self.verdict_file(1, nonce=nonce)
            code, _, err = self.end_verified()
            self.assertEqual(code, 2, field)
            self.assertIn(MALFORMED, err, field)
        jdump(self.dir / "dispatch-a1.json", good)
        self.assertEqual(self.end_verified()[0], 0)  # the same files complete once the record is intact

    def test_a_guard_without_a_reason_cannot_support_a_pass(self):
        nonce = self.to_verifier()  # the temp dir has no git, so a PASS must carry regression_guard with a reason
        v = self.verdict_file(1, nonce=nonce)
        self.assertTrue(all(a["regression_guard"] for a in v["command_assessments"]))
        for blank in ("", "   "):
            for a in v["command_assessments"]:
                a["reason"] = blank
            jdump(self.dir / "verdict-a1.json", v)
            code, _, err = self.end_verified()
            self.assertEqual(code, 2)
            self.assertIn("each command assessment needs id, meaningful (bool) and a reason", err)
        self.verdict_file(1, nonce=nonce)
        self.assertEqual(self.end_verified()[0], 0)


class CopiedAndSharedRunTests(Flow):
    """A run directory is bound to its task id, and a runs log shared by two tasks pins each one separately."""

    def test_a_finished_run_copied_to_another_task_directory_is_refused(self):
        nonce = self.to_verifier()
        self.verdict_file(1, nonce=nonce)
        shutil.copytree(self.dir, self.tmp / "T2")
        code, _, err = run("end", "T2", "verified", "--runs", self.log, "--registry", self.reg)
        self.assertEqual(code, 2)
        self.assertIn("belongs to task 'T1', not 'T2'", err)
        self.assertEqual(cf.next_action(self.tmp / "T2")["action"], "fix_invalid")
        self.assertNotIn('"task_id": "T2"', self.log.read_text(encoding="utf-8"))
        self.assertEqual(self.end_verified()[0], 0)  # the original is unaffected

    def test_two_tasks_in_one_runs_log_keep_separate_criteria_pins(self):
        self.assertEqual(self.start(CRITERIA, "T1")[0], 0)
        self.assertEqual(self.start(PROSE, "T2")[0], 0)
        t1, t2 = self.tmp / "T1", self.tmp / "T2"
        b = json.loads((t2 / "baseline.json").read_text(encoding="utf-8"))
        b["criteria"][0]["text"] = "weakened after start"
        b["criteria_sha256"] = cf.criteria_sha256(b["criteria"])  # a self-consistent edit: only the log's pin catches it
        jdump(t2 / "baseline.json", b)
        with self.assertRaisesRegex(ValueError, "runs log recorded at start"):
            cf.load_baseline(t2)
        self.assertEqual(cf.load_baseline(t1)["task_id"], "T1")


class StartAndEndDisclosureTests(Flow):
    """What `start` and `end verified` tell the Lead. These assert disclosure is present, not that it is read."""

    def test_start_prints_an_unsandboxed_execution_notice_and_every_pinned_command(self):
        code, out, err = self.start()
        self.assertEqual(code, 0, err)
        printed = json.loads(out)
        self.assertIn("unsandboxed", printed["notice"])
        self.assertEqual(printed["commands"], [{"id": c["id"], "command": c["command"]} for c in CRITERIA])

    def test_end_verified_reports_an_unavailable_mutation_check_and_the_capability_summary(self):
        nonce = self.to_verifier()
        self.verdict_file(1, nonce=nonce)
        code, out, err = self.end_verified()
        self.assertEqual(code, 0, err)
        printed = json.loads(out)
        self.assertEqual(printed["mutation"]["outcome"], "unavailable")  # the temp dir has no git
        self.assertEqual(printed["verifier_dispatches"], 1)
        self.assertIn("mandatory_satisfied", printed["capability_summary"])
        logged = json.loads(self.log.read_text(encoding="utf-8").splitlines()[-1])["evidence"]
        self.assertEqual(logged["mutation"], printed["mutation"])


if __name__ == "__main__":
    unittest.main()
