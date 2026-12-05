"""CouncilFlow 2.x: a Verifier bundle's verdict-field requirement (rendered_evidence) is a recoverable fix_invalid error,
and a resolved skill missing from the agent preload manifest is reported as configured but not preloaded.
"""
import json
import unittest

import test_flow_capabilities as tc
from test_flow_integrity import cf, jdump, run

EVIDENCE = ["opened /, saw the heading, console clean"]


class BundleRequirementTests(tc.CapCase):
    def setUp(self):
        super().setUp()
        self.reg_edit(lambda r: r["capabilities"].append({
            "id": "m-browser", "name": "m-browser", "type": "methodology", "kind": "requirement", "mandatory": True,
            "status": "resolved", "roles": ["verifier"], "categories": ["backend"], "requirement": "rendered_evidence",
            "limitations": "test", "observation": "unknown: test fixture", "application": "unknown: test fixture"}))

    def verdict_path(self):
        return str(self.dir / "verdict-a1.json")

    def rejected(self, kind):
        return sorted((self.dir / "rejected").glob(f"{kind}-a1-*.json"))

    def redispatch(self):
        code, out, err = run("dispatch", self.dir)
        self.assertEqual(code, 0, err)
        return json.loads(out)

    def test_missing_rendered_evidence_is_fix_invalid_on_the_verdict(self):
        self.verdict_file(1, nonce=self.to_verifier())
        act = self.next()
        self.assertEqual((act["action"], act["file"]), ("fix_invalid", self.verdict_path()))
        self.assertIn("rendered_evidence", " ".join(act["errors"]))

    def test_an_empty_list_is_treated_as_missing(self):
        self.verdict_file(1, nonce=self.to_verifier(), rendered_evidence=[])
        act = self.next()
        self.assertEqual((act["action"], act["file"]), ("fix_invalid", self.verdict_path()))
        self.assertIn("rendered_evidence", " ".join(act["errors"]))

    def test_redispatch_sets_the_verdict_aside_and_a_corrected_pass_completes(self):
        old = self.to_verifier()
        self.verdict_file(1, nonce=old)
        new = self.redispatch()
        self.assertNotEqual(new["nonce"], old)
        self.assertNotIn("locked_outcome", new)
        self.assertEqual((len(self.rejected("verdict")), len(self.rejected("dispatch"))), (1, 1))
        self.assertFalse((self.dir / "verdict-a1.json").exists())
        self.verdict_file(1, nonce=new["nonce"], rendered_evidence=EVIDENCE)
        self.assertEqual(self.next(), {"action": "done", "attempt": 1})
        self.assertEqual(self.end_verified()[0], 0)

    def test_a_rejected_fail_locks_the_dispatch_and_a_rerolled_pass_is_refused(self):
        self.verdict_file(1, v="FAIL", nonce=self.to_verifier())
        self.assertEqual(self.next()["action"], "fix_invalid")
        new = self.redispatch()
        self.assertEqual(new["locked_outcome"], "FAIL")
        self.verdict_file(1, nonce=new["nonce"], rendered_evidence=EVIDENCE)
        act = self.next()
        self.assertEqual(act["action"], "fix_invalid")
        self.assertIn("locked to FAIL", " ".join(act["errors"]))
        # a valid FAIL is still accepted under the lock
        self.verdict_file(1, v="FAIL", nonce=new["nonce"], rendered_evidence=EVIDENCE)
        self.assertEqual(self.next()["action"], "retry")

    def test_end_verified_still_refuses_and_stage3_names_the_field(self):
        self.verdict_file(1, nonce=self.to_verifier())
        code, _, err = self.end_verified()
        self.assertEqual(code, 2)
        self.assertIn("rendered_evidence", err)
        errs = cf.stage3_errors(self.dir, 1, json.loads((self.dir / "packet-a1.json").read_text(encoding="utf-8")),
                                {"verdict": "PASS"}, self.reg)
        self.assertIn("the frontend Verifier bundle requires rendered_evidence in the verdict", errs)

    def test_a_run_without_a_usable_requirements_list_is_unaffected(self):
        self.verdict_file(1, nonce=self.to_verifier())
        bundle = self.dir / "bundle-verifier-a1.json"
        data = json.loads(bundle.read_text(encoding="utf-8"))
        self.assertEqual(data["requirements"], ["rendered_evidence"])
        for broken in (lambda: bundle.unlink(), lambda: bundle.write_text("{not json", encoding="utf-8"),
                       lambda: jdump(bundle, {k: v for k, v in data.items() if k != "requirements"}),
                       lambda: jdump(bundle, {**data, "requirements": []}), lambda: jdump(bundle, {**data, "requirements": None})):
            broken()
            self.assertEqual(self.next(), {"action": "done", "attempt": 1})


class BundleRequirementDefaultTests(tc.CapCase):
    def test_a_bundle_with_no_requirements_keeps_the_old_behaviour(self):
        self.verdict_file(1, nonce=self.to_verifier())
        self.assertEqual(self.next(), {"action": "done", "attempt": 1})
        self.assertEqual(self.end_verified()[0], 0)


class BundleRequirementPreloadTests(tc.CapCase):
    def test_a_skill_missing_from_the_preload_manifest_is_configured_but_not_preloaded(self):
        self.ready()
        self.packet_only()
        (self.tmp / "agents" / "flow-worker.md").write_text("---\nname: flow-worker\ntools: Read\n---\nbody\n", encoding="utf-8")
        self.assertEqual(self.s3("resolve", self.dir, "--role", "worker")[0], 2)
        code, out, err = run("capability-report", self.dir)
        self.assertEqual(code, 0, err)
        row = next(r for r in json.loads(out)["roles"]["worker"]["rows"] if r["capability"] == "m-base")
        self.assertEqual((row["configured"], row["preloaded"]), (True, False))


if __name__ == "__main__":
    unittest.main()
