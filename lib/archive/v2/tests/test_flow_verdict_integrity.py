"""CouncilFlow 2.x verdict-integrity tests: dispatch history, the FAIL lock, verdict invariants, evidence basis, changed files.

Everything runs in temp run directories and drives the cf.py CLI through `run`; the real working tree is never used.
The class names are the `-k` keys (DispatchHistoryTests, ShoppingTests, VerdictMatrixTests, BasisTests), so no method name
may contain those capitalised words.
"""
import collections
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import unittest
from unittest import mock

from test_flow_integrity import Flow, CRITERIA, PY, cf, host_model, jdump, run, sha

ROOT = Path(__file__).resolve().parents[1]
TEMPLATES = ROOT / "plugins/councilflow/skills/flow/templates"
AGENTS = ROOT / "plugins/councilflow/agents"
PY = f'"{sys.executable}"'
ADD = {"id": "AC1", "text": "add returns the sum", "command": f"{PY} -c \"import calc, sys; sys.exit(0 if calc.add(2, 2) == 4 else 1)\""}


class VerdictCase(Flow):
    def loads(self, name):
        return json.loads((self.dir / name).read_text(encoding="utf-8"))

    def dispatch_again(self):
        code, out, err = run("dispatch", self.dir)
        self.assertEqual(code, 0, err)
        return json.loads(out)

    def last_event(self):
        return [json.loads(x) for x in self.log.read_text(encoding="utf-8").splitlines()][-1]

    def rejected(self, kind):
        return sorted((self.dir / "rejected").glob(f"{kind}-a1-*.json"))

    def invalid_fail(self, nonce):
        """A verdict that claims FAIL but is rejected (a FAIL needs corrections)."""
        self.verdict_file(1, "FAIL", nonce=nonce, corrections=[])
        act = self.next()
        self.assertEqual(act["action"], "fix_invalid")
        self.assertIn("FAIL requires corrections", " ".join(act["errors"]))

    def blocked(self):
        """The run cannot reach `end verified`: not done, `end` refuses with exit 2, no verified end event."""
        self.assertNotEqual(self.next()["action"], "done")
        self.assertEqual(self.end_verified()[0], 2)
        self.assertNotIn('"outcome": "verified"', self.log.read_text(encoding="utf-8"))

    def complete_second_attempt(self, criteria=CRITERIA):
        """After `retry`: the stage 3 steps for attempt 2, a nonce-bound PASS, then the dispatch nonce used."""
        self.assertEqual(self.s3("resolve", self.dir, "--role", "worker")[0], 0)  # the bundle comes before the Worker
        self.report(2)
        self.assertEqual(run("check", self.dir)[0], 0)
        self.mutate()
        self.assertEqual(run("model-evidence", self.dir, "--role", "worker", "--attempt", 2, "--effective", "unverified")[0], 0)
        self.assertEqual(self.s3("resolve", self.dir, "--role", "verifier")[0], 0)
        self.assertEqual(host_model(self.dir, "verifier", 2)[0], 0)
        code, out, err = run("dispatch", self.dir)
        self.assertEqual(code, 0, err)
        self.verdict_file(2, "PASS", nonce=json.loads(out)["nonce"], criteria=criteria)


class DispatchHistoryTests(VerdictCase):
    def test_second_dispatch_keeps_the_superseded_record(self):
        first = self.to_verifier()
        second = self.dispatch_again()["nonce"]
        self.assertNotEqual(first, second)
        old = self.rejected("dispatch")
        self.assertEqual(len(old), 1)
        self.assertEqual(json.loads(old[0].read_text(encoding="utf-8"))["nonce"], first)
        self.assertEqual(self.loads("dispatch-a1.json")["nonce"], second)

    def test_verdict_echoing_a_superseded_nonce_is_rejected(self):
        first = self.to_verifier()
        self.dispatch_again()
        self.verdict_file(1, nonce=first)
        act = self.next()
        self.assertEqual(act["action"], "fix_invalid")
        self.assertIn("echoes a superseded dispatch", " ".join(act["errors"]))
        self.assertIn("verdict nonce does not match", " ".join(act["errors"]))
        self.assertEqual(self.end_verified()[0], 2)

    def test_three_dispatches_are_counted_in_the_end_output_and_the_log(self):
        self.to_verifier()
        self.dispatch_again()
        final = self.dispatch_again()["nonce"]
        self.assertEqual(len(self.rejected("dispatch")), 2)
        self.verdict_file(1, nonce=final)
        code, out, err = self.end_verified()
        self.assertEqual(code, 0, err)
        printed = json.loads(out)
        self.assertEqual((printed["verifier_dispatches"], printed["rejected_verdicts"]), (3, []))
        ev = self.last_event()["evidence"]
        self.assertEqual((ev["verifier_dispatches"], ev["rejected_verdicts"]), (3, []))
        self.assertEqual(ev["dispatch_sha256"], sha(self.dir / "dispatch-a1.json"))

    def test_rejected_verdicts_report_what_each_one_claimed(self):
        self.to_verifier()
        self.verdict_file(1, "PASS", nonce="0" * 32)  # claims PASS, wrong nonce
        self.assertEqual(self.next()["action"], "fix_invalid")
        self.dispatch_again()
        (self.dir / "verdict-a1.json").write_text("{not json", encoding="utf-8")  # claims nothing
        self.assertEqual(self.next()["action"], "fix_invalid")
        final = self.dispatch_again()["nonce"]
        self.verdict_file(1, nonce=final)
        code, out, err = self.end_verified()
        self.assertEqual(code, 0, err)
        rows = json.loads(out)["rejected_verdicts"]
        self.assertTrue(all(r["file"].startswith("verdict-a1-") for r in rows))
        self.assertEqual(collections.Counter(str(r["verdict"]) for r in rows), {"PASS": 1, "None": 1})
        self.assertEqual(self.last_event()["evidence"]["rejected_verdicts"], rows)
        self.assertEqual(json.loads(out)["verifier_dispatches"], 3)

    def test_rapid_dispatches_never_collide_on_a_rejected_name(self):
        self.to_verifier()
        with mock.patch.object(cf.time, "time", return_value=1_800_000_000.0):  # a frozen clock forces name collisions
            for _ in range(5):
                self.dispatch_again()
        names = [f.name for f in self.rejected("dispatch")]
        self.assertEqual(len(names), 5)
        self.assertEqual(len(set(names)), 5)

    def test_legacy_run_without_history_or_lock_still_completes(self):
        nonce = self.to_verifier()
        self.assertNotIn("locked_outcome", self.loads("dispatch-a1.json"))
        self.assertFalse((self.dir / "rejected").exists())
        self.verdict_file(1, nonce=nonce)
        code, out, err = self.end_verified()
        self.assertEqual(code, 0, err)
        ev = self.last_event()["evidence"]
        self.assertEqual((ev["verifier_dispatches"], ev["rejected_verdicts"]), (1, []))


class ShoppingTests(VerdictCase):
    def locked_dispatch(self):
        nonce = self.to_verifier()
        self.invalid_fail(nonce)
        out = self.dispatch_again()
        self.assertEqual(out["locked_outcome"], "FAIL")
        return out["nonce"]

    def test_invalid_fail_locks_the_reissued_dispatch(self):
        first = self.to_verifier()
        self.assertNotIn("locked_outcome", self.loads("dispatch-a1.json"))
        self.invalid_fail(first)
        out = self.dispatch_again()
        self.assertNotEqual(out["nonce"], first)
        self.assertEqual(self.loads("dispatch-a1.json")["locked_outcome"], "FAIL")
        self.assertEqual(self.next()["action"], "dispatch_verifier")
        self.assertEqual(len(self.rejected("verdict")), 1)

    def test_pass_answering_a_locked_dispatch_is_rejected_and_the_lock_carries_over(self):
        nonce = self.locked_dispatch()
        self.verdict_file(1, "PASS", nonce=nonce)
        act = self.next()
        self.assertEqual(act["action"], "fix_invalid")
        self.assertIn("locked to FAIL", " ".join(act["errors"]))
        self.assertEqual(self.end_verified()[0], 2)
        self.assertNotIn('"outcome": "verified"', self.log.read_text(encoding="utf-8"))
        again = self.dispatch_again()
        self.assertEqual(again["locked_outcome"], "FAIL")
        self.assertEqual(self.loads("dispatch-a1.json")["locked_outcome"], "FAIL")
        self.verdict_file(1, "PASS", nonce=again["nonce"])  # still rejected after another dispatch
        act = self.next()  # the third invalid verdict for this attempt: no more Verifier dispatches, the owner decides
        self.assertEqual(act["action"], "ask_owner")
        self.assertIn("locked to FAIL", " ".join(act["errors"]))
        self.assertEqual(self.end_verified()[0], 2)

    def test_valid_fail_answering_a_locked_dispatch_retries_with_the_pinned_criteria(self):
        nonce = self.locked_dispatch()
        self.verdict_file(1, "FAIL", nonce=nonce)
        self.assertEqual(self.next()["action"], "retry")
        code, _, err = run("retry", self.dir / "packet-a1.json", self.dir / "verdict-a1.json")
        self.assertEqual(code, 0, err)
        base = self.loads("baseline.json")["criteria"]
        self.assertEqual(self.loads("packet-a2.json")["criteria"], self.loads("packet-a1.json")["criteria"])
        self.assertEqual(self.loads("packet-a2.json")["criteria"], base)
        self.complete_second_attempt()
        code, out, err = self.end_verified()
        self.assertEqual(code, 0, err)
        self.assertEqual(self.last_event()["evidence"]["attempt"], 2)
        self.assertEqual(json.loads(out)["verifier_dispatches"], 1)  # the lock belongs to attempt 1

    def test_invalid_pass_is_reissued_without_a_lock(self):
        self.to_verifier()
        self.verdict_file(1, "PASS", nonce="0" * 32)
        self.assertEqual(self.next()["action"], "fix_invalid")
        out = self.dispatch_again()
        self.assertNotIn("locked_outcome", out)
        self.assertNotIn("locked_outcome", self.loads("dispatch-a1.json"))
        self.verdict_file(1, "PASS", nonce=out["nonce"])
        self.assertEqual(self.next()["action"], "done")
        self.assertEqual(self.end_verified()[0], 0)

    def test_verdict_without_a_value_or_unparseable_gives_no_lock(self):
        self.to_verifier()
        data = self.verdict_file(1, "PASS", nonce="0" * 32)
        del data["verdict"]
        jdump(self.dir / "verdict-a1.json", data)
        self.assertEqual(self.next()["action"], "fix_invalid")
        self.assertNotIn("locked_outcome", self.dispatch_again())
        (self.dir / "verdict-a1.json").write_text("{broken", encoding="utf-8")
        self.assertEqual(self.next()["action"], "fix_invalid")
        out = self.dispatch_again()
        self.assertNotIn("locked_outcome", out)
        self.verdict_file(1, "PASS", nonce=out["nonce"])
        self.assertEqual(self.end_verified()[0], 0)

    def test_removing_the_field_from_the_dispatch_file_does_not_unlock(self):
        nonce = self.locked_dispatch()
        rec = self.loads("dispatch-a1.json")
        del rec["locked_outcome"]
        jdump(self.dir / "dispatch-a1.json", rec)
        self.verdict_file(1, "PASS", nonce=nonce)
        act = self.next()
        self.assertEqual(act["action"], "fix_invalid")
        self.assertIn("locked to FAIL", " ".join(act["errors"]))
        self.assertEqual(self.end_verified()[0], 2)
        self.assertEqual(self.dispatch_again()["locked_outcome"], "FAIL")  # rebuilt from rejected/

    def test_valid_fail_can_never_be_redispatched(self):
        nonce = self.to_verifier()
        self.verdict_file(1, "FAIL", nonce=nonce)
        self.assertEqual(self.next()["action"], "retry")
        code, _, err = run("dispatch", self.dir)
        self.assertEqual(code, 2)
        self.assertIn("next action is retry", err)
        self.assertFalse((self.dir / "rejected").exists())

    def test_a_locked_outcome_other_than_fail_is_malformed(self):
        for value in ("PASS", "pass", "fail", None, True, ""):
            with self.subTest(value=value):
                nonce = self.to_verifier() if not (self.dir / "dispatch-a1.json").exists() else self.loads("dispatch-a1.json")["nonce"]
                rec = self.loads("dispatch-a1.json")
                rec["locked_outcome"] = value
                jdump(self.dir / "dispatch-a1.json", rec)
                self.verdict_file(1, "PASS", nonce=nonce)
                act = self.next()
                self.assertEqual(act["action"], "fix_invalid")
                self.assertIn("dispatch record is malformed", " ".join(act["errors"]))
                self.assertEqual(self.end_verified()[0], 2)


class VerdictMatrixTests(VerdictCase):
    def test_wrong_nonce(self):
        self.to_verifier()
        self.verdict_file(1, nonce="0" * 32)
        self.blocked()

    def test_superseded_nonce(self):
        old = self.to_verifier()
        self.dispatch_again()
        self.verdict_file(1, nonce=old)
        self.blocked()

    def test_verdict_for_another_attempt(self):
        nonce = self.to_verifier()
        self.verdict_file(1, nonce=nonce, attempt=2)
        self.blocked()

    def test_criteria_hash_changed_after_start(self):
        nonce = self.to_verifier()
        self.verdict_file(1, nonce=nonce)
        self.assertEqual(self.next(), {"action": "done", "attempt": 1})
        base = self.loads("baseline.json")
        base["criteria"][0]["text"] = "weakened afterwards"
        jdump(self.dir / "baseline.json", base)
        self.assertEqual(self.next()["action"], "fix_invalid")
        self.blocked()
        other = [dict(CRITERIA[0], text="a different criterion"), CRITERIA[1]]
        self.assertNotEqual(self.start(other)[0], 0)  # a second start with other criteria is refused

    def test_criterion_result_without_evidence(self):
        nonce = self.to_verifier()
        data = self.verdict_file(1, nonce=nonce)
        data["criteria"][0]["evidence"] = "  "
        jdump(self.dir / "verdict-a1.json", data)
        self.blocked()
        self.assertIn("has no evidence", " ".join(self.next()["errors"]))

    def test_malformed_verdict_value(self):
        nonce = self.to_verifier()
        self.verdict_file(1, "MAYBE", nonce=nonce)
        self.blocked()

    def test_missing_verdict(self):
        self.to_verifier()
        self.assertEqual(self.next()["action"], "dispatch_verifier")
        self.blocked()

    def test_pass_against_a_failing_command_check(self):
        bad = [{"id": "AC1", "text": "t", "command": PY + " -c \"import sys; sys.exit(3)\""}]
        nonce = self.to_verifier(criteria=bad)
        self.verdict_file(1, "PASS", nonce=nonce, criteria=bad)
        self.blocked()
        self.assertIn("cannot stand against a failing command check", " ".join(self.next()["errors"]))

    def test_worker_report_carrying_a_verdict(self):
        self.packet()
        self.report(1, verdict="PASS")
        act = self.next()
        self.assertEqual(act["action"], "fix_invalid")
        self.assertIn("self-evaluate", " ".join(act["errors"]))
        self.blocked()

    def test_duplicate_submission_cannot_overwrite_a_saved_verdict(self):
        nonce = self.to_verifier()
        self.verdict_file(1, nonce=nonce)
        before = (self.dir / "verdict-a1.json").read_bytes()
        src = self.tmp / "second-answer.txt"
        src.write_text(json.dumps({"verdict": "FAIL", "nonce": nonce}), encoding="utf-8")
        code, _, err = run("save-json", src, self.dir / "verdict-a1.json")
        self.assertEqual(code, 2)
        self.assertIn("exists", err)
        self.assertEqual((self.dir / "verdict-a1.json").read_bytes(), before)

    def test_genuine_fail_then_retry_completes_on_attempt_two_with_the_same_criteria(self):
        nonce = self.to_verifier()
        self.verdict_file(1, "FAIL", nonce=nonce)
        self.assertEqual(self.next()["action"], "retry")
        self.assertEqual(self.end_verified()[0], 2)
        self.assertEqual(run("retry", self.dir / "packet-a1.json", self.dir / "verdict-a1.json")[0], 0)
        self.assertEqual(self.loads("packet-a2.json")["criteria"], self.loads("packet-a1.json")["criteria"])
        self.complete_second_attempt()
        code, _, err = self.end_verified()
        self.assertEqual(code, 0, err)
        ev = self.last_event()
        self.assertEqual((ev["outcome"], ev["evidence"]["attempt"]), ("verified", 2))
        self.assertEqual(ev["evidence"]["criteria_sha256"], self.loads("baseline.json")["criteria_sha256"])


class BasisTests(VerdictCase):
    PACKET = {"task_id": "T1", "attempt": 1, "criteria": [{"id": "AC1", "text": "t"}]}

    def verdict(self, result="pass", **basis):
        row = {"id": "AC1", "result": result, "evidence": "ran it", **basis}
        if result == "pass":
            return {"task_id": "T1", "attempt": 1, "verdict": "PASS", "criteria": [row]}
        return {"task_id": "T1", "attempt": 1, "verdict": "FAIL", "criteria": [row],
                "corrections": [{"criterion": "AC1", "fix": "x", "location": "a.py:1", "repro": "y"}]}

    def errors(self, result="pass", **basis):
        return cf.check_verdict(self.PACKET, self.verdict(result, **basis))[0]

    def test_no_basis_is_accepted(self):
        self.assertEqual(cf.check_verdict(self.PACKET, self.verdict()), ([], "done"))

    def test_observed_and_inference_support_a_pass(self):
        for b in ("observed", "inference"):
            with self.subTest(basis=b):
                self.assertEqual(self.errors(basis=b), [])

    def test_unknown_non_string_and_list_values_are_rejected(self):
        for b in ("guess", "", 1, None, ["observed"], {"observed": 1}):
            with self.subTest(basis=b):
                self.assertTrue(any("basis must be one of" in e for e in self.errors(basis=b)))

    def test_a_pass_cannot_rest_on_a_weak_basis(self):
        for b in ("missing", "contradictory", "unverified_claim"):
            with self.subTest(basis=b):
                self.assertTrue(any("a pass cannot rest on basis" in e for e in self.errors(basis=b)))

    def test_a_fail_or_unverified_may_carry_a_weak_basis(self):
        for b in ("missing", "contradictory", "unverified_claim"):
            for result in ("fail", "unverified"):
                with self.subTest(basis=b, result=result):
                    data = self.verdict("fail", basis=b)
                    data["criteria"][0]["result"] = result
                    self.assertEqual(cf.check_verdict(self.PACKET, data)[1], "retry")

    def test_cli_pass_on_a_contradictory_basis_never_completes(self):
        nonce = self.to_verifier()
        data = self.verdict_file(1, nonce=nonce)
        data["criteria"][0]["basis"] = "contradictory"
        jdump(self.dir / "verdict-a1.json", data)
        act = self.next()
        self.assertEqual(act["action"], "fix_invalid")
        self.assertIn("a pass cannot rest on basis contradictory", " ".join(act["errors"]))
        self.assertEqual(self.end_verified()[0], 2)
        data["criteria"][0]["basis"] = "observed"
        jdump(self.dir / "verdict-a1.json", data)
        self.assertEqual(self.next()["action"], "done")
        self.assertEqual(self.end_verified()[0], 0)

    def test_the_verifier_template_and_every_rendered_verifier_explain_basis(self):
        files = [TEMPLATES / "verifier.md", *sorted(AGENTS.glob("flow-verifier*.md"))]
        self.assertGreater(len(files), 1)
        for f in files:
            text = f.read_text(encoding="utf-8")
            for needle in ("basis", *cf.BASES, "own observation", "discriminates", "error"):
                with self.subTest(file=f.name, needle=needle):
                    self.assertIn(needle, text)

    def test_generated_agents_have_no_drift(self):
        self.assertEqual(run("gen-agents", "--check")[0], 0)


class ChangedFilesTests(Flow):
    def git_repo(self):
        if not shutil.which("git"):
            self.skipTest("git not installed")
        repo = (self.tmp / "repo").resolve()
        repo.mkdir()

        def git(*a):
            subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.invalid",
                            "-c", "commit.gpgsign=false", *a], check=True, capture_output=True)
        (repo / "calc.py").write_text("def add(a, b):\n    return a - b\n", encoding="utf-8")
        git("init", "-q")
        git("add", ".")
        git("commit", "-q", "-m", "base")
        self.pre_worker = [(repo / "calc.py", (repo / "calc.py").read_bytes())]
        self.writes = ("a.py", "calc.py")
        (repo / "calc.py").write_text("def add(a, b):\n    return a + b\n", encoding="utf-8")
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(repo)  # `check` runs the criterion commands from the invoking directory
        return repo

    def mutation_for(self, changed):
        repo = self.git_repo()
        self.to_verifier([ADD], changed=changed(repo), repo=repo)
        return json.loads((self.dir / "mutation-a1.json").read_text(encoding="utf-8"))

    def assert_ran_like_relative(self, m):
        self.assertEqual(m["status"], "ran", m["reason"])
        self.assertEqual(m["reverted"], ["calc.py"])
        self.assertEqual([(r["id"], r["discriminates"]) for r in m["criteria"]], [("AC1", True)])

    def refused(self, changed):
        """F2: the Worker template asks for repo-relative paths; anything else is fix_invalid at the report, so it can
        never turn the mutation check into a non-blocking `unavailable`."""
        repo = self.git_repo()
        self.assertEqual(self.packet([ADD])[0], 0)
        self.report(1, changed_files=changed(repo))
        act = self.next()
        self.assertEqual((act["action"], Path(act["file"]).name), ("fix_invalid", "report-a1.json"))
        self.assertTrue(any("relative to the repository root" in e for e in act["errors"]), act["errors"])

    def test_absolute_path_inside_the_repo_is_refused(self):
        self.refused(lambda repo: [str(repo / "calc.py")])

    def test_relative_path_still_works(self):
        self.assert_ran_like_relative(self.mutation_for(lambda repo: ["calc.py"]))

    def test_mixed_absolute_and_relative_entries_are_refused(self):
        self.refused(lambda repo: [str(repo / "calc.py"), "calc.py"])

    def test_absolute_backslash_form_is_refused(self):
        self.refused(lambda repo: [str(repo / "calc.py").replace("/", "\\")])

    def test_relative_backslash_form_is_read_as_slash(self):
        self.assert_ran_like_relative(self.mutation_for(lambda repo: [".\\calc.py"]))

    def test_absolute_path_outside_the_repo_is_refused_not_unavailable(self):
        other = self.tmp / "other.py"
        other.write_text("x = 1\n", encoding="utf-8")
        self.refused(lambda repo: [str(other)])

    def test_worker_template_asks_for_repo_relative_paths(self):
        text = (TEMPLATES / "worker.md").read_text(encoding="utf-8")
        self.assertIn("repo-relative", text)
        self.assertIn("never absolute", text)


if __name__ == "__main__":
    unittest.main()
