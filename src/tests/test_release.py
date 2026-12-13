"""M5 release: reproducible zip, boundary check, and fresh install from the zip -> trivial verified run via the shim."""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import zipfile

from helpers import RepoCase

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import build_release  # noqa: E402


class Release(RepoCase):
    def test_reproducible_and_bounded(self):
        a, b = build_release.build(self.tmp / "a"), build_release.build(self.tmp / "b")
        self.assertEqual(a["sha256"], b["sha256"])
        names = zipfile.ZipFile(a["archive"]).namelist()
        self.assertTrue(all(n.startswith(f"councilflow-{build_release.version()}/") for n in names))
        self.assertFalse([n for n in names if "/tests/" in n or n.endswith(".pyc")])
        self.assertEqual(build_release.boundary_problems({"x.md": b"see E:\\\\Saint\\\\CouncilFlow-Workspace\\\\o"}),
                         ["x.md"])

    def test_fresh_install_from_zip_then_verified_run(self):
        out = build_release.build(self.tmp / "dist")
        with zipfile.ZipFile(out["archive"]) as z:
            z.extractall(self.tmp / "unpacked")
        pkg = next((self.tmp / "unpacked").iterdir())
        r = subprocess.run([sys.executable, str(pkg / "install.py"), "--non-interactive", "--yes",
                            "--host", "claude-code", "--work", "backend"], cwd=self.repo, capture_output=True,
                           text=True, env=dict(os.environ, CF_HOME=str(self.home)))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        shim = self.home / ".councilflow/cmd" / ("cf.cmd" if os.name == "nt" else "cf")
        self.assertIn(str(pkg.resolve().as_posix() if os.name != "nt" else pkg.resolve()), shim.read_text())
        self.shim = [str(shim)] if os.name == "nt" else ["sh", str(shim)]
        self.verified_run()
        self.ok("end", self.d, "--outcome", "verified")
        self.assertEqual(self.run_json()["status"], "VERIFIED")

    def cf(self, *args):
        if not hasattr(self, "shim"):
            return super().cf(*args)
        r = subprocess.run(self.shim + [str(a) for a in args], cwd=self.repo, capture_output=True, text=True)
        return r.returncode, json.loads(r.stdout or "{}")
