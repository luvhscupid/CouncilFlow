"""Phase 3 of the three-reviewer pass: CouncilFlow installs and checks honestly on a machine that is not the owner's.

3.1 the registry is policy only and a machine's skill pins live in <Claude config dir>/councilflow/capabilities.lock.json.
3.4 doctor runs the same capability and preflight checks a run would, so a clean HOME is not reported healthy.
3.5 a compatible (newer) package version passes, a `pip install --user` copy is found under `python -I`, and Headroom is
    judged by its MCP connection, not by pip metadata.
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
        lock = json.loads((self.home / "councilflow" / "capabilities.lock.json").read_text(encoding="utf-8"))
        # the pin ignores line endings only (cfcaps.skill_sha): a CRLF checkout of the same skill is not drift
        self.assertEqual(lock["skills"]["adhd"]["sha256"], hashlib.sha256(skill.read_bytes().replace(b"\r\n", b"\n")).hexdigest())
        _, rows = self.states("--registry", reg)
        self.assertEqual(rows["adhd"]["state"], "resolved")
        skill.write_text(skill.read_text(encoding="utf-8") + "edited\n", encoding="utf-8")
        _, rows = self.states("--registry", reg)
        self.assertEqual(rows["adhd"]["state"], "drifted")  # the lock still catches a change after pinning

    def test_one_pin_holds_for_every_repository_on_the_machine(self):
        self.user_skill("adhd")
        self.cf("capabilities", "--pin")
        other = self.tmp / "other-repo"
        other.mkdir()
        code, out, _ = self.cf("capabilities", cwd=other)
        rows = {r["id"]: r for r in json.loads(out)["capabilities"]}
        self.assertEqual(rows["adhd"]["state"], "resolved")
        self.assertFalse((self.repo / ".councilflow").exists(), "pinning wrote into the repository")

    def test_infrastructure_is_reported_as_registered_not_as_resolved(self):
        _, rows = self.states()
        self.assertEqual(rows["headroom"]["state"], "registered")
        self.assertIn("doctor", rows["headroom"]["note"])



class HonestDoctor(InstallCase):
    def test_a_clean_home_fails_doctor_with_the_missing_skills_named(self):
        code, out, err = self.cf("doctor")
        self.assertNotEqual(code, 0, out)
        rows = {r["check"]: r for r in json.loads(out)}
        skills = rows["mandatory capabilities resolve on this machine (cf.py capabilities)"]
        self.assertFalse(skills["ok"])
        self.assertIn("react: missing", skills["detail"])
        self.assertIn("ponytail-ultra: missing (source: https://", skills["detail"])  # where to get it
        self.assertTrue(any(c.startswith("preflight probe: ") for c in rows), sorted(rows))

    def test_doctor_and_capabilities_agree(self):
        cap_code, _, _ = self.cf("capabilities")
        rows = {r["check"]: r for r in json.loads(self.cf("doctor")[1])}
        self.assertEqual(rows["mandatory capabilities resolve on this machine (cf.py capabilities)"]["ok"], cap_code == 0)

    def test_static_doctor_checks_only_the_plugin_files(self):
        code, out, err = self.cf("doctor", "--static")
        self.assertEqual(code, 0, out)
        self.assertFalse(any("capabilities resolve" in r["check"] for r in json.loads(out)))



PROBE = """import json, sys
sys.path.insert(0, sys.argv[1])
import cfcaps
print(json.dumps(cfcaps.probe({"kind": "python_package", "name": "package", "package": sys.argv[2], "version": sys.argv[3]}, {})))
"""


class EasierInstallChecks(InstallCase):
    def probe_isolated(self, package, version, userbase=None):
        """Run one python_package probe the way SKILL.md runs cf.py: `python -I`."""
        env = dict(os.environ, PYTHONUSERBASE=str(userbase or self.tmp / "nobase"))
        p = subprocess.run([sys.executable, "-I", "-c", PROBE, str(Path(CF_PATH).parent), package, version],
                           env=env, capture_output=True, text=True, timeout=60)
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout)

    def user_install(self, name, version):
        import site
        rel = Path(site.getusersitepackages()).relative_to(site.getuserbase())
        dist = self.tmp / "userbase" / rel / f"{name.replace('-', '_')}-{version}.dist-info"
        dist.mkdir(parents=True)
        (dist / "METADATA").write_text(f"Metadata-Version: 2.1\nName: {name}\nVersion: {version}\n", encoding="utf-8")
        return self.tmp / "userbase"

    def test_a_newer_compatible_version_passes(self):
        row = self.probe_isolated("cf-fake-pkg", "1.2.0", self.user_install("cf-fake-pkg", "1.4.1"))
        self.assertTrue(row["ok"], row)
        self.assertFalse(self.probe_isolated("cf-fake-pkg", "1.5", self.tmp / "userbase")["ok"])  # older is still refused

    def test_a_user_site_install_is_found_under_python_isolated(self):
        row = self.probe_isolated("cf-fake-pkg", "1.4.1", self.user_install("cf-fake-pkg", "1.4.1"))
        self.assertTrue(row["ok"], row)

    def test_headroom_is_judged_by_its_mcp_connection(self):
        reg = json.loads(REGISTRY.read_text(encoding="utf-8"))
        probes = next(c for c in reg["capabilities"] if c["id"] == "headroom")["probes"]
        self.assertTrue(any(p["kind"] == "mcp_server" and p.get("required", True) for p in probes))
        self.assertEqual([p["name"] for p in probes if p["kind"] == "python_package" and p.get("required", True)], [])


if __name__ == "__main__":
    unittest.main()


class AllowRuleDoc(unittest.TestCase):
    """Plan 6.3 (reviewer C, F6): an allow rule for cf.py is documented with the unsandboxed-command warning."""

    def test_support_page_documents_the_allow_rule_and_its_risk(self):
        text = (Path(__file__).resolve().parents[1] / "docs/technical/support.md").read_text(encoding="utf-8")
        self.assertIn('"allow": ["Bash(python -I ', text)
        self.assertIn("scripts/cf.py:*)", text)
        self.assertIn("criterion commands run without a prompt", text)


class CommandLine(unittest.TestCase):
    """Plan 7.3: cf.py parses its commands with argparse subcommands; a mistake is refused in cf.py's JSON error format."""

    def cf(self, *args):
        r = subprocess.run([sys.executable, "-I", CF_PATH, *map(str, args)], capture_output=True, text=True)
        return r.returncode, r.stdout, r.stderr

    def test_an_option_a_command_does_not_take_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, _, err = self.cf("next", tmp, "--bogus")
        self.assertEqual(code, 2)
        self.assertIn("unrecognized arguments: --bogus", json.loads(err)["errors"][0])

    def test_a_missing_required_option_and_an_unknown_command_are_json_errors(self):
        code, _, err = self.cf("start", "T1", "--criteria", "c.json")
        self.assertEqual(code, 2)
        self.assertIn("--runs", json.loads(err)["errors"][0])
        code, _, err = self.cf("frobnicate")
        self.assertEqual(code, 2)
        self.assertIn("invalid choice", json.loads(err)["errors"][0])

    def test_an_abbreviated_option_is_not_guessed(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, _, err = self.cf("mutate", tmp, "--ba", "HEAD")
        self.assertEqual(code, 2)
        self.assertIn("--ba", json.loads(err)["errors"][0])
