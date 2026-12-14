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
        self.assertEqual(len(out["installed"]), 10)
        think = (self.home / ".claude/skills/cf-think/SKILL.md").read_text(encoding="utf-8")
        self.assertIn("name: cf-think\n", think)
        self.assertIn((self.home / ".councilflow/cmd/cf").as_posix(), think)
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
        self.assertEqual(json.loads((plug / ".claude-plugin/plugin.json").read_text(encoding="utf-8"))["name"], "cf")
        self.assertIn("  - cf:cf-criteria-discipline", (plug / "agents/cf-worker.md").read_text(encoding="utf-8"))
        self.assertIn("`cf:cf-verifier`", (plug / "skills/councilflow/SKILL.md").read_text(encoding="utf-8"))
        for mode in ("think", "exec", "read"):  # /cf:think, /cf:exec, /cf:read
            text = (plug / f"skills/{mode}/SKILL.md").read_text(encoding="utf-8")
            self.assertIn(f"name: {mode}\n", text)
            self.assertIn("`cf:cf-worker`", text)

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


class CodexAdapterTests(RepoCase):
    def setUp(self):
        super().setUp()
        self.home = self.tmp / "home"
        self.cx = ADAPTERS["codex"]()

    def test_user_install_writes_skill_toml_agents_and_own_shim(self):
        import tomllib
        out = self.ok("adapter", "install", "--host", "codex", "--target", self.home,
                      "--model", "worker=gpt-5-codex", "--model", "verifier=opus")
        self.assertEqual(len(out["installed"]), 7)
        worker = tomllib.loads((self.home / ".codex/agents/cf_worker.toml").read_text(encoding="utf-8"))
        self.assertEqual((worker["name"], worker["model"]), ("cf_worker", "gpt-5-codex"))
        self.assertIn("Contract (appended by CouncilFlow", worker["developer_instructions"])
        verifier = tomllib.loads((self.home / ".codex/agents/cf_verifier.toml").read_text(encoding="utf-8"))
        self.assertNotIn("model", verifier)  # a Claude alias never reaches Codex
        self.assertIn("read-only by contract", verifier["developer_instructions"])
        lead = (self.home / ".agents/skills/councilflow/SKILL.md").read_text(encoding="utf-8")
        self.assertTrue(lead.startswith("---\nname: councilflow\n"))
        self.assertIn((self.home / ".councilflow/cmd/codex/cf").as_posix(), lead)
        self.assertIn("`cf_verifier`", lead)
        self.assertEqual([f for f in self.cx.doctor(self.home) if "not found on PATH" not in f], [])

    def test_codex_and_claude_code_installs_coexist(self):
        ADAPTERS["claude-code"]().install(self.home)
        self.cx.install(self.home)
        self.assertIn("CF_HOST=claude-code", (self.home / ".councilflow/cmd/cf").read_text(encoding="utf-8"))
        self.assertIn("CF_HOST=codex", (self.home / ".councilflow/cmd/codex/cf").read_text(encoding="utf-8"))
        self.cx.uninstall(self.home)
        self.assertTrue((self.home / ".claude/agents/cf-worker.md").exists())
        self.assertFalse((self.home / ".codex/agents/cf_worker.toml").exists())
