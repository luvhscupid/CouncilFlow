"""CF31-005: a verdict must judge every criterion exactly once (review path, and a guard on the run path)."""
import json
from pathlib import Path

from helpers import CRITERIA, FIXED, RepoCase
from test_spec import spec_md


class VerdictExactlyOnceTests(RepoCase):
    def review(self):
        src = self.tmp / "spec-in.md"
        src.write_text(spec_md(), encoding="utf-8")
        self.ok("think", "save", "--from", str(src), "--to", "docs/specs/fix.md", "--kind", "spec")
        self.write("calc.py", FIXED)
        out = self.ok("review", "start", "docs/specs/fix.md")
        nonce = json.loads((Path(out["review"]) / "REVIEW.json").read_text(encoding="utf-8"))["nonce"]
        return out["review"], nonce

    def verdict(self, nonce, ids):
        return {"schema": "cf3-verdict-1", "attempt": 1, "nonce": nonce, "outcome": "PASS",
                "criteria": [{"id": i, "result": "pass", "basis": "ran it"} for i in ids],
                "command_meaningfulness": [{"id": c["id"], "meaningful": True, "would_fail_without_change": "unclear",
                                            "basis": "existing code", "evidence_refs": ["calc.py"]} for c in CRITERIA],
                "issues": [], "findings": []}

    def rejected(self, ids):
        rev, nonce = self.review()
        self.refused("review", "verdict", rev, "--from", self.jfile("v.json", self.verdict(nonce, ids)), contains="exactly once")

    def test_review_rejects_duplicate_id(self):
        self.rejected(["AC1", "AC1", "AC2"])

    def test_review_rejects_missing_id(self):
        self.rejected(["AC1"])

    def test_review_rejects_extra_id(self):
        self.rejected(["AC1", "AC2", "AC3"])

    def test_review_rejects_empty_criteria_list(self):
        self.rejected([])

    def test_review_rejects_duplicate_plus_missing(self):
        self.rejected(["AC1", "AC1"])

    def test_review_rejects_malformed_entry(self):
        rev, nonce = self.review()
        v = self.verdict(nonce, ["AC1", "AC2"])
        del v["criteria"][0]["basis"]
        code, out = self.cf("review", "verdict", rev, "--from", self.jfile("v.json", v))
        self.assertEqual(code, 1, out)

    def test_review_accepts_one_to_one(self):
        rev, nonce = self.review()
        res = self.ok("review", "verdict", rev, "--from", self.jfile("v.json", self.verdict(nonce, ["AC2", "AC1"])))
        self.assertEqual(res["outcome"], "reviewed")

    def test_run_verdict_rejects_duplicate_id(self):
        # guard: the run-mode gate (gates.py) already judges each id exactly once
        self.start()
        self.to_dispatch()
        v = self.verdict_obj()
        v["criteria"] = [v["criteria"][0], dict(v["criteria"][0]), v["criteria"][1]]
        code, out = self.save_verdict(v)
        self.assertEqual(code, 1, out)
        self.assertIn("exactly once", out["error"])
