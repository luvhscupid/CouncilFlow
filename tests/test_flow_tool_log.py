"""CouncilFlow tool-use log: the hook records tool names for flow roles, and only a logged call makes an MCP row observed."""
import json
import os
import shutil
import subprocess
import sys
import unittest

import test_flow_capability_evidence as te
from test_flow_integrity import ROOT, jdump

HOOKS = ROOT / "plugins/councilflow/hooks"
HEADROOM = "mcp__headroom__headroom_retrieve"


class ToolLogTests(te.EvCase):
    def setUp(self):
        super().setUp()
        self.to_verifier()
        # the hook finds runs under <project>/.councilflow/v2/<task>; mirror the fixture run there
        self.project = self.tmp / "project"
        run_dir = self.project / ".councilflow/v2" / self.dir.name
        shutil.copytree(self.dir, run_dir)
        self.dir = run_dir
        self.runs = run_dir.parent / "runs.jsonl"
        # resolve checks that the runs log pinned these criteria at start
        pin = json.loads((self.dir / "baseline.json").read_text(encoding="utf-8"))["criteria_sha256"]
        self.event("start", criteria_sha256=pin)
        for role in ("planner", "worker"):  # real infrastructure ids, which the fixture registry does not use
            b = self.read(role)
            b["infrastructure"] = [{"id": i, "name": i, "kind": "infrastructure", "mandatory": True, "resolved": True}
                                   for i in ("headroom", "codebase-memory")]
            jdump(self.bundle(role), b)

    def bundle(self, role):
        return self.dir / ("bundle-planner.json" if role == "planner" else f"bundle-{role}-a1.json")

    def read(self, role):
        return json.loads(self.bundle(role).read_text(encoding="utf-8"))

    def event(self, name, task=None, **extra):
        with open(self.runs, "a", encoding="utf-8") as f:
            f.write(json.dumps({"task_id": task or self.dir.name, "event": name, **extra}) + "\n")

    def agent(self, role):
        return "councilflow:" + self.read(role)["agent"]

    def hook(self, tool, agent, event="PostToolUse", stdin=None):
        data = stdin if stdin is not None else json.dumps({
            "hook_event_name": event, "tool_name": tool, "agent_type": agent, "session_id": "s1", "cwd": str(self.project),
            "tool_input": {"secret": "hunter2hunter2"}, "tool_response": "hunter2hunter2"})
        env = {k: v for k, v in os.environ.items() if k != "CLAUDE_PROJECT_DIR"}
        p = subprocess.run([sys.executable, "-I", str(HOOKS / "toollog.py")], input=data, capture_output=True, text=True,
                           env=env, timeout=30)
        self.assertEqual((p.returncode, p.stdout), (0, ""), p.stderr)

    def entries(self):
        f = self.dir / "tool-log.jsonl"
        return [json.loads(x) for x in f.read_text(encoding="utf-8").splitlines()] if f.exists() else []

    def state(self, role, cid, *extra):
        return self.row(self.rep(*extra), role, cid)["observed"]["state"]

    def test_only_logged_successful_calls_of_that_role_are_observed(self):
        self.assertEqual(self.state("worker", "headroom"), "unknown")  # no log at all
        self.hook(HEADROOM, self.agent("worker"))
        self.hook("mcp__plugin_codebase-memory_codebase-memory-mcp__search_graph", self.agent("worker"), "PostToolUseFailure")
        self.assertEqual(self.state("worker", "headroom"), "observed")
        self.assertEqual(self.state("worker", "codebase-memory"), "unknown")  # failed call
        self.assertEqual(self.state("planner", "headroom"), "unknown")  # another role's call
        self.assertEqual([sorted(e) for e in self.entries()], [["agent", "ok", "session", "tool", "ts"]] * 2)
        self.assertNotIn("hunter2", (self.dir / "tool-log.jsonl").read_text(encoding="utf-8"))

    def test_calls_outside_the_attempt_window_do_not_count(self):
        agent, start = self.agent("worker"), self.read("worker")["ts"]

        def line(ts):
            return json.dumps({"ts": ts, "agent": agent, "tool": HEADROOM, "ok": True}) + "\n"

        (self.dir / "tool-log.jsonl").write_text("not json\n[1]\n" + "[" * 100000 + "\n" + line(start - 1), encoding="utf-8")
        self.assertEqual(self.state("worker", "headroom"), "unknown")
        for name in ("packet", "bundle-worker"):
            data = json.loads((self.dir / f"{name}-a1.json").read_text(encoding="utf-8"))
            jdump(self.dir / f"{name}-a2.json", {**data, "attempt": 2, **({"ts": start + 50, "first_ts": start + 5} if name == "bundle-worker" else {})})
        with open(self.dir / "tool-log.jsonl", "a", encoding="utf-8") as f:
            f.write(line(start + 6))
        self.assertEqual(self.state("worker", "headroom", "--attempt", 1), "unknown")
        self.assertEqual(self.state("worker", "headroom", "--attempt", 2), "observed")

    def test_a_gap_in_later_bundles_and_a_re_resolve_do_not_widen_the_window(self):
        start = self.read("worker")["ts"]
        data = self.read("worker")
        jdump(self.dir / "bundle-worker-a3.json", {**data, "attempt": 3, "ts": start + 5, "first_ts": start + 5})
        (self.dir / "tool-log.jsonl").write_text(
            json.dumps({"ts": start + 6, "agent": self.agent("worker"), "tool": HEADROOM, "ok": True}) + "\n", encoding="utf-8")
        self.assertEqual(self.state("worker", "headroom", "--attempt", 1), "unknown")  # no a2 bundle: a3 still ends a1
        jdump(self.dir / "bundle-worker-a3.json", {**data, "attempt": 3, "ts": None, "first_ts": None})
        self.assertEqual(self.state("worker", "headroom", "--attempt", 1), "unknown")

    def test_resolving_again_keeps_the_first_resolve_time(self):
        out = self.dir / "bundle-worker-a1.json"
        jdump(out, {**self.read("worker"), "first_ts": 1.5})
        self.assertEqual(self.s3("resolve", self.dir, "--role", "worker")[0], 0)
        self.assertEqual(self.read("worker")["first_ts"], 1.5)
        self.assertGreater(self.read("worker")["ts"], 1.5)

    def test_nothing_is_logged_outside_a_flow_role_or_an_open_run(self):
        for agent in (None, "general-purpose", "councilflow:council-worker"):
            self.hook("Bash", agent)
        self.hook("Bash", "x", stdin="garbage")
        self.event("end")
        self.hook("Bash", self.agent("worker"))
        self.event("start", "../..")
        self.hook("Bash", self.agent("worker"))
        self.assertEqual(self.entries(), [])
        self.assertFalse((self.project / "tool-log.jsonl").exists())

    def test_a_session_whose_project_dir_is_above_the_repo_still_logs(self):
        # Claude Code opened on a parent folder (a monorepo): CLAUDE_PROJECT_DIR is above the run's repository
        data = json.dumps({"hook_event_name": "PostToolUse", "tool_name": "Bash", "agent_type": self.agent("worker"),
                           "session_id": "s1", "cwd": str(self.project)})
        env = {**{k: v for k, v in os.environ.items() if k != "CLAUDE_PROJECT_DIR"}, "CLAUDE_PROJECT_DIR": str(self.tmp)}
        p = subprocess.run([sys.executable, "-I", str(HOOKS / "toollog.py")], input=data, capture_output=True, text=True,
                           env=env, timeout=30)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual([e["tool"] for e in self.entries()], ["Bash"])

    def test_the_plugin_registers_the_hook(self):
        hooks = json.loads((HOOKS / "hooks.json").read_text(encoding="utf-8"))["hooks"]
        self.assertEqual(sorted(hooks), ["PostToolUse", "PostToolUseFailure"])
        for entries in hooks.values():
            self.assertIn("${CLAUDE_PLUGIN_ROOT}/hooks/toollog.py", entries[0]["hooks"][0]["command"])


if __name__ == "__main__":
    unittest.main()
