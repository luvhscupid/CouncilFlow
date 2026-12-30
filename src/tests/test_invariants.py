"""05-spec §4 invariants 1-6, 10, 11, 11b, 11c, 12, 13, plus red-team cases."""
import json
import unittest

from helpers import CRITERIA, FIXED, IMPORTS, WRONG, RepoCase


class PinAndVerdictTests(RepoCase):
    def test_1_edited_criteria_refused(self):
        self.start()
        self.refused("packet", self.d, "--from", self.jfile("p.json", self.packet_obj(criteria_sha256="0" * 64)),
                     contains="does not match the pinned criteria")

    def test_2_stale_nonce_refused_and_kept_in_rejected(self):
        self.start()
        self.to_dispatch()
        code, out = self.save_verdict(self.verdict_obj(nonce="not-the-nonce"))
        self.assertEqual(code, 1)
        self.assertIn("nonce", out["error"])
        self.assertEqual(len(list((self.d / "rejected").glob("VERDICT-1-*.json"))), 1)
        self.assertEqual(self.run_json()["state"], "VERIFYING")

    def test_2_edit_after_dispatch_refused(self):
        self.start()
        self.to_dispatch()
        self.write("calc.py", FIXED + "# late edit\n")
        code, out = self.save_verdict(self.verdict_obj())
        self.assertEqual(code, 1)
        self.assertIn("changed since the Verifier was dispatched", out["error"])

    def test_3_reroll_pass_after_fail_refused(self):
        self.start()
        self.to_dispatch(code=WRONG)
        self.assertEqual(self.save_verdict(self.verdict_obj(outcome="FAIL"))[0], 0)
        code, out = self.save_verdict(self.verdict_obj(), "again.json")
        self.assertEqual(code, 1)
        self.assertEqual(self.run_json()["state"], "FAILED")
        self.refused("end", self.d, "--outcome", "verified", contains="verified needs a PASS")

    def test_pass_against_failing_check_refused(self):
        self.start()
        self.to_dispatch(code=WRONG)
        code, out = self.save_verdict(self.verdict_obj())
        self.assertEqual(code, 1)
        self.assertIn("failing command checks: AC1", out["error"])

    def test_meaningfulness_missing_duplicate_invented(self):
        self.start()
        self.to_dispatch()
        v = self.verdict_obj()
        cases = {
            "missing": dict(v, command_meaningfulness=v["command_meaningfulness"][:1]),
            "duplicate": dict(v, command_meaningfulness=v["command_meaningfulness"] + v["command_meaningfulness"][:1]),
            "invented": dict(v, command_meaningfulness=v["command_meaningfulness"] + [dict(v["command_meaningfulness"][0], id="AC9")]),
            "unclear-without-probe": dict(v, command_meaningfulness=[dict(v["command_meaningfulness"][0], would_fail_without_change="unclear"),
                                                                     v["command_meaningfulness"][1]]),
            "dangling-ref": dict(v, command_meaningfulness=[dict(v["command_meaningfulness"][0], evidence_refs=["check-a7.json#AC1"]),
                                                            v["command_meaningfulness"][1]]),
            "no-refs": dict(v, command_meaningfulness=[dict(v["command_meaningfulness"][0], evidence_refs=[]),
                                                       v["command_meaningfulness"][1]]),
        }
        for name, bad in cases.items():
            with self.subTest(name):
                self.assertEqual(self.save_verdict(bad, f"{name}.json")[0], 1)
        self.assertEqual(self.save_verdict(v)[0], 0)  # the honest verdict still goes through

    def test_a_pass_on_a_command_judged_meaningless_is_refused_and_counts_as_a_fail(self):
        for name, judged in (("meaningless", {"meaningful": False}), ("would-not-fail", {"would_fail_without_change": "no"})):
            with self.subTest(name):
                self.start()
                self.to_dispatch()
                v = self.verdict_obj()
                v["command_meaningfulness"][0].update(judged)
                self.assertEqual(self.save_verdict(v, f"{name}.json")[0], 1)
                self.assertEqual(self.run_json()["state"], "FAILED")
                self.assertEqual(self.save_verdict(self.verdict_obj())[0], 1)  # no second Verifier can overrule it
                self.ok("end", self.d, "--outcome", "abandoned", "--reset")

    def test_verdict_must_judge_every_criterion(self):
        self.start()
        self.to_dispatch()
        v = self.verdict_obj()
        v["criteria"] = v["criteria"][:1]
        self.assertEqual(self.save_verdict(v)[0], 1)

    def test_report_with_verdict_fields_refused(self):
        self.start()
        self.packet()
        r = self.report_obj(outcome="PASS")
        self.refused("save-json", self.d, "--kind", "report", "--from", self.jfile("r.json", r),
                     contains="must not carry verdict fields")


class CompletionTests(RepoCase):
    def test_4_completion_without_verdict_refused(self):
        self.start()
        self.to_dispatch()
        self.refused("end", self.d, "--outcome", "verified", contains="verified needs a PASS")

    def test_4_out_of_scope_write_blocks_verified(self):
        self.start()
        self.packet()
        self.write("calc.py", FIXED)
        self.write("extra.py", "x = 1\n")  # not in writes
        self.report()
        out = self.ok("check", self.d)
        self.assertIn("changed outside the declared writes: extra.py", " ".join(out["scope_problems"]))
        self.ok("dispatch", self.d)
        self.assertEqual(self.save_verdict(self.verdict_obj())[0], 0)
        self.refused("end", self.d, "--outcome", "verified", contains="extra.py")

    def test_5_attempt_limit(self):
        self.start(CRITERIA, "--max-attempts", "1")
        self.to_dispatch(code=WRONG)
        self.save_verdict(self.verdict_obj(outcome="FAIL"))
        self.refused("retry", self.d, contains="attempt limit 1 reached")
        self.assertIn("escalated", self.ok("next", self.d)["next_action"])
        self.ok("end", self.d, "--outcome", "escalated")
        self.assertEqual(self.run_json()["status"], "ESCALATED")
        self.refused("retry", self.d, contains="ESCALATED")


class StartSnapshotTests(RepoCase):
    def test_6_owner_work_not_attributed_but_worker_edit_to_dirty_file_is(self):
        self.write("notes.txt", "owner untracked\n")
        self.write("staged.py", "s = 1\n")
        self.git("add", "staged.py")
        self.write("dirty.py", "d = 1\n")
        self.git("add", "dirty.py")
        self.git("commit", "-q", "-m", "dirty")
        self.write("dirty.py", "d = 2  # owner edit\n")
        self.start()
        self.packet()
        self.write("calc.py", FIXED)
        self.report()
        out = self.ok("check", self.d)
        self.assertEqual(out["scope_problems"], [])  # untracked, staged and modified owner files are not the Worker's
        self.ok("dispatch", self.d)
        self.save_verdict(self.verdict_obj())
        self.ok("end", self.d, "--outcome", "verified")

    def test_6_worker_edit_to_already_dirty_file_detected(self):
        self.write("notes.txt", "owner\n")
        self.start()
        self.packet()
        self.write("calc.py", FIXED)
        self.write("notes.txt", "owner + worker\n")
        self.report()
        self.assertIn("notes.txt", " ".join(self.ok("check", self.d)["scope_problems"]))


class IndexHeadTests(RepoCase):
    def _to_pass(self):
        self.start()
        self.to_dispatch()
        self.assertEqual(self.save_verdict(self.verdict_obj())[0], 0)

    def test_11b_stage_only_change_is_index_changed(self):
        self._to_pass()
        self.git("add", "calc.py")  # no working-tree change, only the index
        self.refused("end", self.d, "--outcome", "verified", contains="index_changed")

    def test_11b_commit_is_head_moved(self):
        self._to_pass()
        self.git("commit", "-qam", "worker committed")
        self.refused("end", self.d, "--outcome", "verified", contains="head_moved")

    def test_11b_other_refs_and_ignored_edits_are_not_compared(self):
        self.write("node_modules/x.js", "a\n")
        self._to_pass()
        self.git("branch", "-f", "other", "HEAD")  # another ref moved: documented limit, not detected
        self.git("tag", "t1")
        self.write("node_modules/x.js", "b\n")  # edit inside an ignored path: not attributed
        self.ok("end", self.d, "--outcome", "verified")

    def test_11b_new_sensitive_ignored_file_detected(self):
        self.start()
        self.packet()
        self.write("calc.py", FIXED)
        self.write(".env.local", "TOKEN=x\n")
        self.report()
        self.assertIn(".env.local", " ".join(self.ok("check", self.d)["scope_problems"]))


class StateFileTests(RepoCase):
    def test_10_next_is_pointer_only_and_small(self):
        self.start()
        self.to_dispatch()
        out = self.ok("next", self.d)
        self.assertLessEqual(len(json.dumps(out, separators=(",", ":")).encode()), 1024)
        self.assertNotIn("return a + b", json.dumps(out))

    def test_11_checkpoint_capped_for_any_size(self):
        self.start([dict(IMPORTS, text="x" * 5000)])
        self.ok("start", "--task", "t" * 10000, "--criteria", self.jfile("c.json", CRITERIA))
        for cp in (self.repo / ".councilflow/lib/runs").glob("*/checkpoint.md"):
            self.assertLessEqual(len(cp.read_bytes()), 2048)

    def test_11c_hand_edited_run_json_detected(self):
        self.start()
        run = self.run_json()
        run["max_attempts"] = 9
        (self.d / "run.json").write_text(json.dumps(run), encoding="utf-8")
        code, out = self.cf("next", self.d)
        self.assertEqual(code, 1)
        self.assertTrue(out.get("tampered"))
        self.refused("packet", self.d, "--from", self.jfile("p.json", self.packet_obj()), contains="changed after")
        self.ok("end", self.d, "--outcome", "abandoned")  # the Owner can always abandon

    def test_11c_edited_artifact_and_checkpoint(self):
        self.start()
        self.packet()
        (self.d / "checkpoint.md").write_text("lies", encoding="utf-8")  # derived, never evidence
        self.ok("next", self.d)
        p = json.loads((self.d / "lead/PACKET-1.json").read_text(encoding="utf-8"))
        p["writes"].append("extra.py")
        (self.d / "lead/PACKET-1.json").write_text(json.dumps(p), encoding="utf-8")
        self.assertTrue(self.cf("next", self.d)[1].get("tampered"))

    def test_11c_removed_ledger_entry_detected(self):
        self.start()
        self.packet()
        lines = (self.d / "ledger.jsonl").read_bytes().splitlines(keepends=True)
        (self.d / "ledger.jsonl").write_bytes(b"".join(lines[:1] + lines[2:]))
        self.assertTrue(self.cf("next", self.d)[1].get("tampered"))

    def test_12_locked_run_names_holder(self):
        self.start()
        (self.d / ".lock").write_text('{"pid": 4242, "at": "earlier"}', encoding="utf-8")
        code, out = self.cf("packet", self.d, "--from", self.jfile("p.json", self.packet_obj()))
        self.assertEqual(code, 2)
        self.assertIn("4242", out["error"])

    def test_13_other_schema_major_refused_naming_both(self):
        self.start()
        out = self.refused("packet", self.d, "--from", self.jfile("p.json", self.packet_obj(schema="cf3-packet-2")))
        self.assertIn("version 2", out["error"])
        self.assertIn("cf3-packet-1", out["error"])

    def test_start_refuses_without_git(self):
        import shutil
        shutil.rmtree(self.repo / ".git", onerror=lambda f, p, e: (__import__("os").chmod(p, 0o700), f(p)))
        code, out = self.cf("start", "--task", "t", "--criteria", self.jfile("c.json", CRITERIA))
        self.assertEqual(code, 2)
        self.assertIn("not inside a git repository", out["error"])


if __name__ == "__main__":
    unittest.main()
