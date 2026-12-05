"""RELEASE.md opens with one authoritative 2.x release contract that matches the plugin manifest and the LICENSE file."""
import copy
import json
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
SPDX = {"MIT License": "MIT"}
SECTION_NEEDS = ("/councilflow:flow", "dist/councilflow-claude-plugin.zip", "tools/build_claude_plugin.py",
                 "$council-flow", "dist/council-flow.zip")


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

    def test_the_old_v1_section_is_labelled_frozen_legacy(self):
        v1 = next(h for h, _ in sections(self.release) if "Codex-native release candidate" in h)
        self.assertIn("frozen legacy", v1)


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
