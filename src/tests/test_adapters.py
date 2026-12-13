"""M2: Claude Code adapter against a fake home (never the real ~/.claude), the cf shim, host.json, stdin input."""
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest import mock

from helpers import RepoCase

import councilflow
from councilflow.adapters import ADAPTERS


class ClaudeCodeAdapterTests(RepoCase):
    def setUp(self):
        super().setUp()
        self.home = self.tmp / "home"
        self.cc = ADAPTERS["claude-code"]()

    def test_user_install_writes_lead_skill_role_agents_and_shim(self):
        out = self.ok("adapter", "install", "--host", "claude-code", "--target", self.home, "--model", "worker=haiku")
        self.assertEqual(len(out["installed"]), 7)
        worker = (self.home / ".claude/agents/cf-worker.md").read_text(encoding="utf-8")
        self.assertIn("model: haiku", worker)
        self.assertIn("  - cf-criteria-discipline", worker)
        self.assertIn("Contract (appended by CouncilFlow", worker)
        self.assertIn("model: opus", (self.home / ".claude/agents/cf-verifier.md").read_text(encoding="utf-8"))
        lead = (self.home / ".claude/skills/councilflow/SKILL.md").read_text(encoding="utf-8")
        self.assertIn((self.home / ".councilflow/cmd/cf").as_posix(), lead)
        self.assertIn("`cf-worker`", lead)
        self.assertTrue((self.home / ".claude/skills/cf-criteria-discipline/SKILL.md").is_file())
        # CI machines have no `claude`; every other doctor finding must be absent
        self.assertEqual([f for f in self.cc.doctor(self.home) if "not found on PATH" not in f], [])

    def test_plugin_layout_is_namespaced(self):
        plug = self.tmp / "plug"
        self.cc.install(plug, "plugin")
        self.assertEqual(json.loads((plug / ".claude-plugin/plugin.json").read_text(encoding="utf-8"))["name"], "councilflow")
        self.assertIn("  - councilflow:cf-criteria-discipline", (plug / "agents/cf-worker.md").read_text(encoding="utf-8"))
        self.assertIn("`councilflow:cf-verifier`", (plug / "skills/councilflow/SKILL.md").read_text(encoding="utf-8"))

    def test_uninstall_removes_only_unmodified_files_it_wrote(self):
        self.cc.install(self.home)
        own = self.home / ".claude/agents/mine.md"
        own.write_text("user's own agent", encoding="utf-8")
        edited = self.home / ".claude/agents/cf-planner.md"
        edited.write_text("edited by the user", encoding="utf-8")
        self.assertIn(f"modified since install: {edited}", self.cc.doctor(self.home))
        out = self.cc.uninstall(self.home)
        self.assertEqual(out["kept_modified"], [str(edited)])
        self.assertFalse((self.home / ".claude/agents/cf-worker.md").exists())
        self.assertTrue(own.exists() and edited.exists())

    def test_shim_runs_cf(self):
        self.cc.install(self.home)
        cmd = self.home / ".councilflow/cmd"
        argv = ["cmd", "/c", str(cmd / "cf.cmd"), "--version"] if os.name == "nt" else ["sh", str(cmd / "cf"), "--version"]
        r = subprocess.run(argv, capture_output=True, text=True, env={k: v for k, v in os.environ.items() if k != "PYTHONPATH"})
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.strip(), councilflow.__version__)

    def test_start_records_host_capabilities_from_the_shim(self):
        with mock.patch.dict(os.environ, {"CF_HOST": "claude-code"}):
            self.start()
        host = json.loads((self.d / "cf/HOST.json").read_text(encoding="utf-8"))
        self.assertEqual(host["host"], "claude-code")
        self.assertTrue(host["capabilities"]["skill_preload"])
        self.start()  # bare cf: no host claimed
        self.assertEqual(json.loads((self.d / "cf/HOST.json").read_text(encoding="utf-8"))["host"], "none")

    def test_role_json_on_stdin(self):
        self.start()
        self.packet()
        body = json.dumps(self.report_obj()).encode()
        with mock.patch.object(sys, "stdin", io.TextIOWrapper(io.BytesIO(body))):
            self.ok("save-json", self.d, "--kind", "report", "--from", "-")
        self.assertEqual(self.run_json()["state"], "CHECK")


if __name__ == "__main__":
    unittest.main()
