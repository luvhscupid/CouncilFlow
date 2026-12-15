"""Regressions for four routes to a false VERIFIED or an unchecked dispatch (3.1 review, 2026-12-15)."""
from __future__ import annotations

import os
import unittest

from helpers import FIXED
from test_skills import SkillCase as _Base, profile

from councilflow.state import file_sha


class SkillCase(_Base):
    def to_dispatch_with(self, report_kw=None, writes=("calc.py",)):
        self.packet(writes=writes)
        self.write("calc.py", FIXED)
        self.ok("save-json", self.d, "--kind", "report", "--from",
                self.jfile("r.json", self.report_obj(changed=writes, **(report_kw or {}))))
        self.ok("check", self.d)
        self.ok("dispatch", self.d)


class VerifierSkillGateTests(SkillCase):
    def setUp(self):
        super().setUp()
        self.user_skill("browser-check", sidecar={"evidence_keys": ["screenshot_path"], "roles": ["verifier"]})
        self.global_profile(profile(verifier={"skills": [{"id": "browser-check", "required": True}]}))

    def test_required_verifier_skill_must_be_acknowledged(self):
        self.start()
        self.to_dispatch_with()
        self.assertEqual(self.save_verdict(self.verdict_obj(evidence={"screenshot_path": "calc.py"}))[0], 0)
        self.refused("end", self.d, "--outcome", "verified", contains="browser-check")

    def test_required_verifier_skill_evidence_key_gates(self):
        self.start()
        self.to_dispatch_with()
        v = self.verdict_obj(skill_assessments=[{"id": "browser-check", "followed": "yes", "basis": "b",
                                                 "evidence_refs": ["calc.py"]}])
        self.assertEqual(self.save_verdict(v)[0], 0)
        self.refused("end", self.d, "--outcome", "verified", contains="screenshot_path")

    def test_acknowledged_verifier_skill_with_evidence_verifies(self):
        self.start()
        self.to_dispatch_with()
        v = self.verdict_obj(evidence={"screenshot_path": "calc.py"},
                             skill_assessments=[{"id": "browser-check", "followed": "yes", "basis": "b",
                                                 "evidence_refs": ["calc.py"]}])
        self.assertEqual(self.save_verdict(v)[0], 0)
        self.ok("end", self.d, "--outcome", "verified")


class EvidenceIsAFileTests(SkillCase):
    def test_directory_is_not_evidence(self):
        self.user_skill("tdd", sidecar={"evidence_keys": ["red_test_path"]})
        self.global_profile(profile(worker={"skills": [{"id": "tdd", "required": True}]}))
        self.start()
        (self.repo / "evdir").mkdir()
        self.to_dispatch_with(report_kw={"skills_read": ["tdd"], "evidence": {"red_test_path": "evdir"}})
        self.assertEqual(self.save_verdict(self.verdict_obj())[0], 0)
        self.refused("end", self.d, "--outcome", "verified", contains="red_test_path")


class SymlinkIntegrityTests(SkillCase):
    def test_retargeted_symlink_changes_hash(self):
        (self.repo / "a.txt").write_text("a", encoding="utf-8")
        (self.repo / "b.txt").write_text("b", encoding="utf-8")
        link = self.repo / "link"
        try:
            os.symlink("a.txt", link)
        except (OSError, NotImplementedError):
            self.skipTest("symlinks unavailable")
        before = file_sha(link)
        self.assertIsNotNone(before)
        link.unlink()
        os.symlink("b.txt", link)
        self.assertNotEqual(before, file_sha(link))


class ConditionalMcpPreflightTests(SkillCase):
    def test_fired_skill_missing_mcp_pauses_packet(self):
        self.user_skill("frontend-design", sidecar={"requires": {"cli": [], "mcp": ["no-such-mcp-server"]}})
        self.global_profile(profile(worker={"conditional": [
            {"when_category": "frontend", "skills": [{"id": "frontend-design", "required": True}]}]}))
        self.start()
        code, out = self.cf("packet", self.d, "--from", self.jfile("p.json", self.packet_obj(writes=("web/App.tsx",))))
        self.assertEqual(code, 3, out)
        self.assertEqual(out["required_missing"][0]["item"], "no-such-mcp-server")
        self.assertFalse((self.d / "lead/PACKET-1.json").exists())


if __name__ == "__main__":
    unittest.main()
