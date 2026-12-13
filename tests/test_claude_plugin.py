"""Offline structure/contract tests for the Claude Code plugin package.

These are static checks; they do not prove native Claude Code subagent execution.
"""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "plugins/councilflow"


def load(name, relative):
    spec = importlib.util.spec_from_file_location(name, ROOT / relative)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


builder = load("cc_builder", "tools/build_claude_plugin.py")


def frontmatter(path):
    text = path.read_text(encoding="utf-8")
    match = re.match(r"---\n(.*?)\n---\n", text, re.S)
    assert match, path
    return dict(line.split(": ", 1) for line in match.group(1).splitlines()), text


def py(cwd, *args):
    return subprocess.run([sys.executable, "-I", *map(str, args)], cwd=cwd, capture_output=True,
                          timeout=60, env={**os.environ, "PYTHONPATH": ""})


class ManifestTests(unittest.TestCase):
    def test_manifest(self):
        manifest = json.loads((PLUGIN / ".claude-plugin/plugin.json").read_text())
        self.assertEqual(manifest["name"], "councilflow")
        self.assertRegex(manifest["version"], r"^\d+\.\d+\.\d+$")
        self.assertEqual([p.name for p in (PLUGIN / ".claude-plugin").iterdir()], ["plugin.json"])
        self.assertTrue((PLUGIN / "agents").is_dir() and (PLUGIN / "skills").is_dir())

    def test_skill_invocation_format(self):
        meta, text = frontmatter(PLUGIN / "skills/flow/SKILL.md")
        self.assertEqual(meta["name"], "flow")  # namespaced as /councilflow:flow
        self.assertIn("/councilflow:flow", text)
        self.assertIn("$ARGUMENTS", text)
        self.assertEqual(meta["disable-model-invocation"], "true")
        self.assertIn("${CLAUDE_SKILL_DIR}", text)
        self.assertEqual(sorted(p.name for p in (PLUGIN / "skills").iterdir()), ["brief", "flow"])

    def test_no_hardcoded_paths_or_global_config(self):
        for path in PLUGIN.rglob("*"):
            if path.is_file() and path.suffix in {".md", ".json", ".yaml", ".py"}:
                text = path.read_text(encoding="utf-8")
                self.assertNotIn("E:\\Saint", text, path)
                self.assertNotIn("E:/Saint", text, path)
        for name in ("settings.json", ".mcp.json"):
            self.assertFalse((PLUGIN / name).exists(), name)
        hooks = sorted(p.name for p in (PLUGIN / "hooks").iterdir() if p.name != "__pycache__")
        self.assertEqual(hooks, ["hooks.json", "toollog.py"])  # tool-name log only (2.x); no other hook ships


class AgentTests(unittest.TestCase):
    def test_only_flow_agents_ship(self):  # their tool boundaries are covered by test_flow_v2 and doctor
        agents = sorted((PLUGIN / "agents").glob("*.md"))
        self.assertFalse(list((PLUGIN / "agents").glob("council-*.md")))
        self.assertTrue(all(p.stem.startswith("flow-") for p in agents if p.name != "README.md"), agents)


class RuntimeTests(unittest.TestCase):
    def test_relocated_plugin_is_self_contained(self):
        with tempfile.TemporaryDirectory() as tmp:
            installed = Path(tmp) / "cache/councilflow"
            shutil.copytree(PLUGIN, installed)
            repo = Path(tmp) / "other-repo"
            repo.mkdir()
            cf = installed / "skills/flow/scripts/cf.py"
            for args in (("doctor", "--static"), ("route", "small bug fix")):
                out = py(repo, cf, *args)
                self.assertEqual(out.returncode, 0, out.stderr.decode(errors="replace"))
            self.assertFalse((installed / "skills/run").exists())

    def test_reviewer_deterministic_comparison(self):
        """Exit code + CRLF->LF stdout SHA-256 semantics the Reviewer applies."""
        def digest(data):
            return hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest()
        cmd = [sys.executable, "-c", "import sys; sys.stdout.buffer.write(b'ok\\r\\n')"]
        first, second = subprocess.run(cmd, capture_output=True), subprocess.run(cmd, capture_output=True)
        self.assertEqual((first.returncode, digest(first.stdout)), (second.returncode, digest(second.stdout)))
        other = subprocess.run([sys.executable, "-c", "print('different')"], capture_output=True)
        self.assertNotEqual(digest(first.stdout), digest(other.stdout))
        self.assertEqual(digest(b"ok\r\n"), digest(b"ok\n"))


class PackageTests(unittest.TestCase):
    # CI runs this check in its own release-archive job (plan 7.2), so a source edit without a rebuilt ZIP shows there
    # and does not crowd out real failures in the test job, which sets CF_SKIP_ZIP_CHECK=1. Locally it runs by default.
    @unittest.skipIf(os.environ.get("CF_SKIP_ZIP_CHECK") == "1", "the release-archive CI job runs this check")
    def test_committed_release_artifacts_match_isolated_rebuilds(self):
        """Fail when either committed ZIP or sidecar is stale versus current sources."""
        with tempfile.TemporaryDirectory() as tmp:
            snapshot = Path(tmp) / "source"
            shutil.copytree(ROOT, snapshot, ignore=shutil.ignore_patterns(
                ".git", "dist", "__pycache__", ".pytest_cache", "*.pyc", "*.pyo"))

            claude_archive = snapshot / "dist/councilflow-claude-plugin.zip"
            claude_run = subprocess.run(
                [sys.executable, "tools/build_claude_plugin.py", "build", "--output", str(claude_archive)],
                cwd=snapshot, capture_output=True, timeout=60)
            self.assertEqual(claude_run.returncode, 0, claude_run.stderr.decode(errors="replace"))
            committed_claude = ROOT / "dist/councilflow-claude-plugin.zip"
            # Diagnose source/entry drift separately from ZIP byte-level drift.
            with zipfile.ZipFile(claude_archive) as rebuilt_zip, zipfile.ZipFile(committed_claude) as committed_zip:
                self.assertEqual(rebuilt_zip.namelist(), committed_zip.namelist(),
                                 "Claude release ZIP entry ordering/inventory differs")
                for entry_name in rebuilt_zip.namelist():
                    self.assertEqual(rebuilt_zip.read(entry_name), committed_zip.read(entry_name),
                                     f"Claude ZIP source-byte mismatch: {entry_name}")
            if sys.platform != "win32":
                # shortcut: compressed bytes depend on the zlib build, so only the release platform (Windows) compares them; drop when D12 moves the zip to a Release asset (M5)
                return
            self.assertEqual(claude_archive.read_bytes(), committed_claude.read_bytes(),
                             "Claude ZIP compressed bytes or metadata differ despite identical entries")
            self.assertEqual(claude_archive.with_name(claude_archive.name + ".sha256").read_bytes(),
                             committed_claude.with_name(committed_claude.name + ".sha256").read_bytes(),
                             "stale committed release sidecar: dist/councilflow-claude-plugin.zip.sha256")

    def test_package_deterministic_and_portable(self):
        tracked_archive = ROOT / "dist/councilflow-claude-plugin.zip"
        tracked_sidecar = ROOT / "dist/councilflow-claude-plugin.zip.sha256"
        before = (tracked_archive.read_bytes(), tracked_sidecar.read_bytes())
        with tempfile.TemporaryDirectory() as tmp:
            archive = Path(tmp) / "councilflow-claude-plugin.zip"
            first, second = builder.build(archive), builder.build(archive)
            self.assertEqual(first, second)
            self.assertEqual(first["archive"], archive.as_posix())
            self.assertEqual(first["sha256"], hashlib.sha256(archive.read_bytes()).hexdigest())
            self.assertEqual((tracked_archive.read_bytes(), tracked_sidecar.read_bytes()), before)
            with zipfile.ZipFile(archive) as z:
                names = z.namelist()
                self.assertEqual(names, sorted(names, key=lambda name: tuple(name.split("/"))),
                                 "ZIP entries must use portable case-sensitive component ordering")
                for required in (".claude-plugin/plugin.json", "skills/flow/SKILL.md", "skills/flow/scripts/cf.py",
                                 "skills/flow/capabilities.json", "skills/flow/routes.json"):
                    self.assertIn(required, names)
                self.assertFalse([n for n in names if n.startswith(("skills/run/", "agents/council-"))])
                self.assertTrue(any(n.startswith("agents/flow-") for n in names))
                for n in names:
                    self.assertFalse(n.startswith("/") or ".." in n.split("/") or "\\" in n or ":" in n, n)
                    self.assertNotIn("__pycache__", n)
                    self.assertFalse(n.endswith(".pyc"))
            sidecar = archive.with_name(archive.name + ".sha256").read_text()
            self.assertEqual(sidecar.split()[0], hashlib.sha256(archive.read_bytes()).hexdigest())
            self.assertEqual(sidecar.split()[1], archive.name)


if __name__ == "__main__":
    unittest.main()


class ModuleLayoutTests(unittest.TestCase):
    """Plan 7.3: cf.py is split into layered modules. A module imports, at module level, only cf modules below it, so
    the layers stay a stack; a call upward is a function-local import."""

    ORDER = ["cfmutation", "cfcaps", "cfcore", "cfexec", "cfevidence", "cfgates", "cflessons"]  # lowest first; cf.py (the command line) sits on top of all of them

    def module_imports(self, name):
        import ast
        tree = ast.parse((PLUGIN / "skills/flow/scripts" / f"{name}.py").read_text(encoding="utf-8"))
        out = set()
        for node in tree.body:  # module level only
            if isinstance(node, ast.Import):
                out |= {a.name for a in node.names}
            elif isinstance(node, ast.ImportFrom) and node.module:
                out.add(node.module)
        return {m for m in out if m.startswith("cf")}

    def test_each_module_imports_only_lower_layers(self):
        for i, name in enumerate(self.ORDER):
            with self.subTest(module=name):
                self.assertLessEqual(self.module_imports(name), set(self.ORDER[:i]))

    def test_cf_imports_every_layer(self):
        self.assertLessEqual(set(self.ORDER) - {"cfmutation"}, self.module_imports("cf"))
