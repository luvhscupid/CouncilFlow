"""CF31-001: /cf:read (cf review) detects criterion commands that change the repository, attributes them to the
criterion, blocks a PASS verdict and never reverts anything."""
import json
import os
import time
from pathlib import Path

from helpers import PY, FIXED, RepoCase
from test_spec import spec_md


def py(code: str) -> str:
    return PY + ' -c "' + code + '"'


def crit(cid: str, code: str, **kw) -> dict:
    return {"id": cid, "text": f"{cid} runs", "command": py(code), **kw}


class ReviewMutationTests(RepoCase):
    def review(self, criteria, writes=("calc.py",)):
        # not `think save`: it would run the mutating commands once before the review
        self.write("docs/specs/fix.md", spec_md(criteria=criteria, writes=writes))
        out = self.ok("review", "start", "docs/specs/fix.md")
        disp = json.loads((Path(out["review"]) / "REVIEW.json").read_text(encoding="utf-8"))
        return out, disp

    def verdict(self, disp, outcome="PASS"):
        res = "pass" if outcome == "PASS" else "fail"
        return {"schema": "cf3-verdict-1", "attempt": 1, "nonce": disp["nonce"], "outcome": outcome,
                "criteria": [{"id": c["id"], "result": res, "basis": "ran it"} for c in disp["criteria"]],
                "command_meaningfulness": [{"id": c["id"], "meaningful": True, "would_fail_without_change": "unclear",
                                            "basis": "existing code", "evidence_refs": ["calc.py"]} for c in disp["criteria"]],
                "issues": [], "findings": []}

    def blocked(self, criteria, offender="AC1", **kw):
        out, disp = self.review(criteria, **kw)
        self.assertEqual(out["mutated"], [offender])
        self.assertEqual([m["id"] for m in disp["mutations"]], [offender])
        self.assertIn("nothing was reverted", out["next_action"])
        self.refused("review", "verdict", out["review"], "--from", self.jfile("v.json", self.verdict(disp)),
                     contains="changed the repository")
        return out, disp

    def accepted_fail(self, out, disp):
        res = self.ok("review", "verdict", out["review"], "--from", self.jfile("f.json", self.verdict(disp, "FAIL")))
        self.assertEqual(res["verdict"], "FAIL")

    def test_criterion_editing_declared_write_blocks_pass(self):
        out, disp = self.blocked([crit("AC1", "open('calc.py','w').write('x = 1\\n')")])
        self.assertEqual(disp["mutations"][0]["paths"], ["calc.py"])
        self.accepted_fail(out, disp)

    def test_criterion_editing_undeclared_tracked_file_blocks_pass(self):
        self.write("other.py", "a = 1\n")
        self.git("add", "other.py")
        self.git("commit", "-q", "-m", "other")
        _, disp = self.blocked([crit("AC1", "open('other.py','w').write('a = 2\\n')")])
        self.assertEqual(disp["mutations"][0]["paths"], ["other.py"])

    def test_criterion_staging_a_file_blocks_pass(self):
        self.write("calc.py", FIXED)  # the Owner's own uncommitted edit
        _, disp = self.blocked([{"id": "AC1", "text": "stages", "command": "git add calc.py"}])
        self.assertTrue(disp["mutations"][0]["index_head"])

    def test_criterion_creating_untracked_file_blocks_pass(self):
        _, disp = self.blocked([crit("AC1", "open('new.txt','w').write('x')")])
        self.assertEqual(disp["mutations"][0]["paths"], ["new.txt"])

    def test_criterion_deleting_tracked_file_blocks_pass(self):
        _, disp = self.blocked([crit("AC1", "import os; os.remove('calc.py')")])
        self.assertEqual(disp["mutations"][0]["paths"], ["calc.py"])

    def test_criterion_retargeting_symlink_blocks_pass(self):
        try:
            os.symlink("a.txt", self.repo / "link")
        except (OSError, NotImplementedError):
            self.skipTest("symlinks unavailable")
        _, disp = self.blocked([crit("AC1", "import os; os.remove('link'); os.symlink('b.txt','link')")])
        self.assertEqual(disp["mutations"][0]["paths"], ["link"])

    def test_mutation_is_attributed_to_the_offending_criterion(self):
        out, disp = self.blocked([crit("AC1", "pass"), crit("AC2", "open('two.txt','w').write('x')"), crit("AC3", "pass")],
                                 offender="AC2")
        self.assertEqual(disp["mutations"][0]["paths"], ["two.txt"])

    def test_user_changes_before_review_are_not_a_mutation(self):
        self.write("calc.py", FIXED)
        self.write("scratch.txt", "mine\n")
        out, disp = self.review([crit("AC1", "import calc")])
        self.assertEqual((out["mutated"], disp["mutations"]), ([], []))

    def test_failing_and_timed_out_commands_keep_their_semantics(self):
        t0 = time.monotonic()
        out, disp = self.review([crit("AC1", "import sys; sys.exit(3)"), crit("AC2", "import time; time.sleep(30)", timeout=1)])
        self.assertLess(time.monotonic() - t0, 25)
        self.assertEqual(out["failed"], ["AC1", "AC2"])
        by = {r["id"]: r for r in disp["results"]}
        self.assertEqual(by["AC1"]["exit_code"], 3)
        self.assertTrue(by["AC2"]["timed_out"])
        self.assertEqual(out["mutated"], [])

    def test_clean_review_still_passes(self):
        self.write("calc.py", FIXED)
        out, disp = self.review([crit("AC1", "import calc")])
        self.assertEqual(out["mutated"], [])
        res = self.ok("review", "verdict", out["review"], "--from", self.jfile("v.json", self.verdict(disp)))
        self.assertEqual((res["outcome"], res["verdict"]), ("reviewed", "PASS"))

    def test_nothing_is_reverted(self):
        self.blocked([crit("AC1", "open('calc.py','w').write('x = 1\\n')")])
        self.assertEqual((self.repo / "calc.py").read_text(encoding="utf-8").strip(), "x = 1")

    def test_symlink_to_outside_is_not_followed(self):
        outside = self.tmp / "outside.txt"
        outside.write_text("before", encoding="utf-8")
        try:
            os.symlink(outside, self.repo / "ext")
        except (OSError, NotImplementedError):
            self.skipTest("symlinks unavailable")
        out, disp = self.review([crit("AC1", "open('ext','w').write('after')")])
        self.assertEqual((outside.read_text(encoding="utf-8"), out["mutated"]), ("after", []))
