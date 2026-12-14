"""Owner stack check (14 §5): hermetic. Doctor output, PATH and process launch are faked; nothing really relaunches."""
import json
import os
from pathlib import Path
import shutil
import tempfile
import types
import unittest
from unittest import mock

import helpers  # noqa: F401 (puts src on sys.path)
from councilflow import stack
from councilflow.state import Refused

ALL = {"require": list(stack.NAMES), "launcher": ""}
WRAPPED = {"ANTHROPIC_BASE_URL": "http://127.0.0.1:8787", "HEADROOM_KOMPRESS_BACKEND": "pytorch"}


def doctor(proxy="pass", kompress="pass"):
    out = json.dumps({"checks": [{"name": "proxy", "status": proxy, "summary": "p"},
                                 {"name": "kompress", "status": kompress, "summary": "ready (pytorch)"}]})
    return lambda *a, **k: types.SimpleNamespace(stdout=out, returncode=0)


class StackTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(tempfile.mkdtemp(prefix="cfstack-"))
        self.addCleanup(shutil.rmtree, self.home, ignore_errors=True)
        (self.home / ".claude").mkdir()
        (self.home / ".claude/settings.json").write_text(json.dumps({"enabledPlugins": {"ponytail@ponytail": True}}))
        (self.home / ".claude.json").write_text(json.dumps({"mcpServers": {"serena": {}}}))
        p = mock.patch.dict(os.environ, {"CF_HOME": str(self.home)})
        p.start()
        self.addCleanup(p.stop)
        w = mock.patch.object(stack.shutil, "which", return_value="x")
        w.start()
        self.addCleanup(w.stop)
        self.launcher = self.home / "cfstack.cmd"
        self.launcher.write_text("@echo off\n")

    def bad(self, results):
        return {r["item"]: r for r in results if not r["ok"]}

    def test_all_ready(self):
        self.assertEqual(self.bad(stack.check(ALL, None, WRAPPED, doctor())), {})

    def test_unwrapped_session_needs_relaunch(self):
        bad = self.bad(stack.check(ALL, None, {"HEADROOM_KOMPRESS_BACKEND": "pytorch"}, doctor()))
        self.assertEqual(list(bad), ["headroom"])
        self.assertEqual(bad["headroom"]["fix"], "relaunch")

    def test_proxy_down_and_kompress_backend(self):
        bad = self.bad(stack.check(ALL, None, {"ANTHROPIC_BASE_URL": "http://127.0.0.1:8787"}, doctor(proxy="fail")))
        self.assertEqual(bad["headroom"]["fix"], "relaunch")
        self.assertIn("not pytorch", bad["kompress"]["why"])

    def test_missing_serena_and_ponytail_are_offered_never_fixed(self):
        (self.home / ".claude.json").write_text("{}")
        (self.home / ".claude/settings.json").write_text(json.dumps({"enabledPlugins": {"ponytail@ponytail": False}}))
        bad = self.bad(stack.check(ALL, None, WRAPPED, doctor()))
        self.assertEqual({k: v["fix"] for k, v in bad.items()}, {"serena": "offer", "ponytail": "offer"})
        self.assertIn("claude mcp add", bad["serena"]["offer"])

    def test_fix_relaunches_once_then_loop_guard_stops(self):
        launched = []
        st = dict(ALL, launcher=str(self.launcher))
        env = {"HEADROOM_KOMPRESS_BACKEND": "pytorch"}
        with mock.patch.object(stack.os, "name", "nt"):
            out = stack.run_stack(self.home, {"stack": st}, True, env, doctor(), lambda *a, **k: launched.append((a, k)))
        self.assertEqual((out["_exit"], out.get("relaunched")), (3, True))
        self.assertEqual(launched[0][1]["env"]["CF_STACK_RELAUNCHED"], "1")
        self.assertIn("--continue", launched[0][0][0])
        out = stack.run_stack(self.home, {"stack": st}, True, dict(env, CF_STACK_RELAUNCHED="1"), doctor(),
                              lambda *a, **k: self.fail("relaunched twice"))
        self.assertEqual(out["_exit"], 2)
        self.assertIn("already relaunched", out["next_action"])

    def test_without_fix_or_stack(self):
        out = stack.run_stack(self.home, {"stack": ALL}, False, {}, doctor())
        self.assertIn("cf stack --fix", out["next_action"])
        self.assertIsNone(stack.run_stack(self.home, {}, False, {})["stack"])

    def test_validate(self):
        stack.validate(ALL, "p")
        with self.assertRaises(Refused):
            stack.validate({"require": ["nope"]}, "p")


if __name__ == "__main__":
    unittest.main()
