"""Phase 3 of the three-reviewer pass: CouncilFlow installs and checks honestly on a machine that is not the owner's.

3.1 the registry is policy only and a machine's skill pins live in .councilflow/capabilities.lock.json.
3.4 doctor runs the same capability and preflight checks a run would, so a clean HOME is not reported healthy.
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from test_flow_integrity import CF_PATH

REGISTRY = Path(CF_PATH).resolve().parents[1] / "capabilities.json"


class InstallCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name).resolve()
        self.home = self.tmp / "home"  # a clean ~/.claude
        self.home.mkdir()
        self.repo = self.tmp / "repo"
        self.repo.mkdir()

    def cf(self, *args, cwd=None):
        env = {k: v for k, v in os.environ.items() if k != "CF_CAPABILITIES_LOCK"}
        env["CLAUDE_CONFIG_DIR"] = str(self.home)
        p = subprocess.run([sys.executable, CF_PATH, *map(str, args)], cwd=cwd or self.repo, env=env,
                           capture_output=True, text=True, timeout=120)
        return p.returncode, p.stdout, p.stderr

    def user_skill(self, name, body="local copy\n"):
        f = self.home / "skills" / name / "SKILL.md"
        f.parent.mkdir(parents=True)
        f.write_text(f"---\nname: {name}\ndescription: test\n---\n{body}", encoding="utf-8")
        return f

    def states(self, *extra):
        code, out, err = self.cf("capabilities", *extra)
        return code, {r["id"]: r for r in json.loads(out)["capabilities"]}


class PolicyAndLock(InstallCase):
    def test_the_shipped_registry_holds_no_machine_pins(self):
        reg = json.loads(REGISTRY.read_text(encoding="utf-8"))
        self.assertEqual([c["id"] for c in reg["capabilities"] if "pinned_sha256" in c], [])

    def test_a_clean_home_shows_skills_missing_or_unpinned_never_drifted(self):
        self.user_skill("adhd")  # this machine has its own copy of one skill
        _, rows = self.states()
        self.assertEqual([i for i, r in rows.items() if r["state"] == "drifted"], [])
        self.assertEqual(rows["adhd"]["state"], "unpinned")
        self.assertIn("cf.py capabilities --pin", " ".join(rows["adhd"]["errors"]))
        self.assertEqual(rows["react"]["state"], "missing")

    def test_pin_writes_this_machines_lock_and_never_the_registry(self):
        reg = self.tmp / "capabilities.json"
        shutil.copyfile(REGISTRY, reg)
        before = reg.read_bytes()
        skill = self.user_skill("adhd")
        code, out, err = self.cf("capabilities", "--pin", "--registry", reg)
        self.assertEqual(reg.read_bytes(), before, "capabilities --pin rewrote the registry")
        lock = json.loads((self.repo / ".councilflow" / "capabilities.lock.json").read_text(encoding="utf-8"))
        self.assertEqual(lock["skills"]["adhd"]["sha256"], hashlib.sha256(skill.read_bytes()).hexdigest())
        _, rows = self.states("--registry", reg)
        self.assertEqual(rows["adhd"]["state"], "resolved")
        skill.write_text(skill.read_text(encoding="utf-8") + "edited\n", encoding="utf-8")
        _, rows = self.states("--registry", reg)
        self.assertEqual(rows["adhd"]["state"], "drifted")  # the lock still catches a change after pinning



class HonestDoctor(InstallCase):
    def test_a_clean_home_fails_doctor_with_the_missing_skills_named(self):
        code, out, err = self.cf("doctor")
        self.assertNotEqual(code, 0, out)
        rows = {r["check"]: r for r in json.loads(out)}
        skills = rows["mandatory capabilities resolve on this machine (cf.py capabilities)"]
        self.assertFalse(skills["ok"])
        self.assertIn("react: missing", skills["detail"])
        self.assertTrue(any(c.startswith("preflight probe: ") for c in rows), sorted(rows))

    def test_doctor_and_capabilities_agree(self):
        cap_code, _, _ = self.cf("capabilities")
        rows = {r["check"]: r for r in json.loads(self.cf("doctor")[1])}
        self.assertEqual(rows["mandatory capabilities resolve on this machine (cf.py capabilities)"]["ok"], cap_code == 0)

    def test_static_doctor_checks_only_the_plugin_files(self):
        code, out, err = self.cf("doctor", "--static")
        self.assertEqual(code, 0, out)
        self.assertFalse(any("capabilities resolve" in r["check"] for r in json.loads(out)))


if __name__ == "__main__":
    unittest.main()
