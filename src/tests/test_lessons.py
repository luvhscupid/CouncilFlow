"""Four lesson fixes: re-check from VERIFYING voids the dispatch; template and Codex text rules."""
from __future__ import annotations

from pathlib import Path
import tempfile
import unittest

from helpers import SRC, RepoCase, FIXED

from councilflow.adapters.claude_code import ClaudeCode
from councilflow.adapters.codex import Codex

T = SRC / "councilflow" / "templates"


def text(name: str) -> str:
    return (T / name).read_text(encoding="utf-8")


class RedispatchTests(RepoCase):
    def verifying(self):
        self.start()
        self.to_dispatch()
        self.assertEqual(self.run_json()["state"], "VERIFYING")

    def test_check_voids_dispatch_and_new_nonce(self):
        self.verifying()
        first = self.nonce(1)
        self.assertEqual(self.ok("check", self.d)["state"], "DISPATCH_VERIFIER")
        self.assertEqual(self.run_json()["attempt"], 1)
        self.assertEqual(len(list((self.d / "rejected").glob("DISPATCH-1-voided-*.json"))), 1)
        self.ok("dispatch", self.d)
        self.assertNotEqual(self.nonce(1), first)
        code, out = self.save_verdict(self.verdict_obj(nonce=first))
        self.assertEqual(code, 1, out)
        code, out = self.save_verdict(self.verdict_obj(), "v2.json")
        self.assertEqual(code, 0, out)

    def test_stray_file_is_reported_by_check(self):
        self.verifying()
        self.write("stray.txt", "x\n")
        out = self.ok("check", self.d)
        self.assertTrue(out["scope_problems"], out)
        self.assertEqual(out["state"], "DISPATCH_VERIFIER")

    def test_check_refused_elsewhere(self):
        self.start()
        self.refused("check", self.d)
        self.verified_run_again()

    def verified_run_again(self):
        self.packet()
        self.write("calc.py", FIXED)
        self.report()
        self.ok("check", self.d)
        self.ok("dispatch", self.d)
        self.assertEqual(self.save_verdict(self.verdict_obj())[0], 0)
        self.assertEqual(self.run_json()["state"], "PASSED")
        self.refused("check", self.d)

    def test_verify_clean_after_recheck(self):
        self.verifying()
        self.ok("check", self.d)
        self.ok("preflight", self.d)


class TextTests(unittest.TestCase):
    def test_slice_rule(self):
        for f in ("planner.md", "lead.SKILL.md"):
            s = text(f)
            self.assertIn("spans several slices", s)
            self.assertIn("integration slice", s)

    def test_verifier_write_scope(self):
        s = text("verifier.md")
        for want in ("outbox file only", "outside the repository", "the only file you may write"):
            self.assertIn(want, s)

    def test_codex_lead_text(self):
        with tempfile.TemporaryDirectory() as t:
            files, _ = Codex().files(Path(t), "user", {}, SRC.parent)
            cc, _ = ClaudeCode().files(Path(t), "user", {}, SRC.parent)
        lead = "\n".join(v for k, v in files.items() if k.parent.name == "councilflow")
        self.assertIn("outbox", lead)
        self.assertNotIn("--from -", lead)
        self.assertIn("save-json <run> --kind plan --from -",
                      "\n".join(v for k, v in cc.items() if k.parent.name == "councilflow"))


if __name__ == "__main__":
    unittest.main()
