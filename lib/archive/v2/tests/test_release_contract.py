"""RELEASE.md opens with one authoritative 2.x release contract that matches the plugin manifest and the LICENSE file."""
import copy
import json
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
SPDX = {"MIT License": "MIT"}
SECTION_NEEDS = ("/councilflow:flow", "dist/councilflow-claude-plugin.zip", "tools/build_claude_plugin.py")


def sections(release_text: str) -> list[tuple[str, str]]:
    """(heading, body) for every `## ` section of RELEASE.md, in file order."""
    parts = re.split(r"^## (.*)$", release_text, flags=re.M)
    return list(zip(parts[1::2], parts[2::2]))


def contract_errors(manifest: dict, license_text: str, release_text: str) -> list[str]:
    secs = sections(release_text)
    if not secs or "release contract" not in secs[0][0].lower():
        return ["RELEASE.md must open (first `## ` heading) with the release-contract section"]
    body = secs[0][1]
    errors = [f"the release contract does not mention {s}" for s in SECTION_NEEDS if s not in body]
    for key in ("name", "version"):
        if f"`{manifest.get(key)}`" not in body:
            errors.append(f"the release contract does not state the manifest {key} `{manifest.get(key)}`")
    spdx = SPDX.get(license_text.strip().splitlines()[0].strip()) if license_text.strip() else None
    if spdx is None:
        errors.append("LICENSE is not a recognised license text")
    elif manifest.get("license") != spdx:
        errors.append(f"plugin.json license {manifest.get('license')!r} does not match the LICENSE file ({spdx})")
    if f"`{manifest.get('license')}`" not in body:
        errors.append(f"the release contract does not state the manifest license `{manifest.get('license')}`")
    return errors


def load_real(cls):
    read = lambda p: (ROOT / p).read_text(encoding="utf-8")
    cls.manifest = json.loads(read("plugins/councilflow/.claude-plugin/plugin.json"))
    cls.license, cls.release = read("LICENSE"), read("RELEASE.md")


class ReleaseContractFilesTests(unittest.TestCase):
    setUpClass = classmethod(load_real)

    def test_the_real_files_agree(self):
        self.assertEqual(contract_errors(self.manifest, self.license, self.release), [])

    def test_the_manifest_license_is_mit(self):
        self.assertEqual(self.manifest["license"], "MIT")

    def test_the_section_after_the_contract_points_to_the_v1_archive(self):
        heading, body = sections(self.release)[1]
        self.assertIn("Archived v1", heading)
        self.assertIn("v1-final", body)


class ReleaseContractMutationTests(unittest.TestCase):
    """Each mismatch must be caught, so the real-files test above cannot pass vacuously."""

    setUpClass = classmethod(load_real)

    def errors(self, manifest=None, license_text=None, release=None):
        return contract_errors(manifest or self.manifest, self.license if license_text is None else license_text,
                               self.release if release is None else release)

    def test_a_changed_version_fails(self):
        m = copy.deepcopy(self.manifest)
        m["version"] = "9.9.9"
        self.assertIn("version `9.9.9`", " ".join(self.errors(m)))

    def test_a_license_that_differs_from_the_license_file_fails(self):
        m = copy.deepcopy(self.manifest)
        m["license"] = "UNLICENSED"
        self.assertIn("does not match the LICENSE file", " ".join(self.errors(m)))

    def test_a_changed_name_fails(self):
        m = copy.deepcopy(self.manifest)
        m["name"] = "other"
        self.assertIn("name `other`", " ".join(self.errors(m)))

    def test_a_missing_current_line_command_fails(self):
        (head, body), rest = sections(self.release)[0], sections(self.release)[1:]
        release = "".join(f"## {h}{b}" for h, b in [(head, body.replace("/councilflow:flow", "/councilflow:run")), *rest])
        self.assertIn("/councilflow:flow", " ".join(self.errors(release=release)))

    def test_the_old_v1_section_first_fails(self):
        first, *rest = sections(self.release)
        swapped = "".join(f"## {h}{b}" for h, b in [*rest[:1], first, *rest[1:]])
        self.assertIn("must open", " ".join(self.errors(release=swapped)))

    def test_an_unrecognised_license_file_fails(self):
        self.assertIn("not a recognised license", " ".join(self.errors(license_text="Some other terms")))


if __name__ == "__main__":
    unittest.main()


class TestLayoutTests(unittest.TestCase):
    """Plan 7.2 (reviewer B, F10): the plugin's test suite holds plugin tests only; experiment tests live beside their
    experiment, and CI runs them and the release-archive check as jobs of their own."""

    def test_no_plugin_test_loads_experiment_code(self):
        stray = [p.name for p in sorted((ROOT / "tests").glob("test_*.py"))
                 if p.name != Path(__file__).name and "experiments" in p.read_text(encoding="utf-8")]
        self.assertEqual(stray, [])

    def test_experiment_tests_sit_beside_the_experiment(self):
        here = ROOT / "experiments" / "multi-agent-evolution"
        for name in ("test_journal.py", "test_experience.py", "test_role_capabilities.py"):
            self.assertTrue((here / name).is_file(), name)

    def test_ci_runs_the_zip_check_and_the_experiment_tests_as_separate_jobs(self):
        wf = (ROOT / ".github" / "workflows" / "verify-portable-release.yml").read_text(encoding="utf-8")
        jobs = re.split(r"^  (?=[\w-]+:\n)", wf.split("\njobs:\n", 1)[1], flags=re.M)
        zip_jobs = [j for j in jobs if "build_claude_plugin.py" in j]
        self.assertEqual(len(zip_jobs), 1)
        self.assertNotIn("discover -s tests", zip_jobs[0])
        self.assertIn("test_committed_release_artifacts_match_isolated_rebuilds", zip_jobs[0])
        test_jobs = [j for j in jobs if "discover -s tests" in j]
        self.assertEqual(len(test_jobs), 1)
        self.assertIn("CF_SKIP_ZIP_CHECK: '1'", test_jobs[0])
        self.assertTrue(any("discover -s experiments/multi-agent-evolution" in j for j in jobs))


class OneVersionTests(unittest.TestCase):
    """Plan 7.4 (reviewer B, F9): plugin.json holds the only version string; cf.py, cfdash and the agent templates read it."""

    def manifest_version(self):
        return json.loads((ROOT / "plugins/councilflow/.claude-plugin/plugin.json").read_text(encoding="utf-8"))["version"]

    def test_cf_prints_the_manifest_version(self):
        import subprocess
        import sys
        out = subprocess.run([sys.executable, "-I", str(ROOT / "plugins/councilflow/skills/flow/scripts/cf.py"), "version"],
                             capture_output=True, text=True)
        self.assertEqual((out.returncode, out.stdout.strip()), (0, self.manifest_version()), out.stderr)

    def test_no_other_version_is_written_into_the_plugin(self):
        want, stray = self.manifest_version(), []
        for p in sorted((ROOT / "plugins/councilflow").rglob("*")):
            if not p.is_file() or p.suffix not in (".md", ".py", ".json") or p.name == "plugin.json" or "__pycache__" in p.parts:
                continue
            for m in re.finditer(r"(since )?CouncilFlow v?(\d+\.\d+(?:\.\d+)?)", p.read_text(encoding="utf-8")):
                if not m.group(1) and m.group(2) != want:
                    stray.append(f"{p.relative_to(ROOT)}: {m.group(0)}")
        self.assertEqual(stray, [])

    def test_generated_agents_and_the_dashboard_carry_the_manifest_version(self):
        want = self.manifest_version()
        for name in ("flow-worker.md", "flow-verifier.md", "flow-planner.md"):
            text = (ROOT / "plugins/councilflow/agents" / name).read_text(encoding="utf-8")
            self.assertIn(f"CouncilFlow {want} ", text, name)
        dash = (ROOT / "plugins/councilflow/skills/flow/scripts/cfdash.py").read_text(encoding="utf-8")
        self.assertNotRegex(dash, r'"\d+\.\d+ · read-only')
