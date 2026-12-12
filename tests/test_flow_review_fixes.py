"""Regressions from the 2026-12-11 self review: retry reverts, bad log lines, post-verdict edits, ignored run files."""
import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from test_flow_exec_safety import ExecCase, PY
from test_flow_integrity import cf, jdump, run

FIXED = "def add(a, b):\n    return a + b\n"


class MutationAcrossAttempts(ExecCase):
    def test_files_of_earlier_attempts_are_reverted_too(self):
        repo = self.git_repo({"calc.py": FIXED, "extra.py": "X = 1\n"})
        crit = [{"id": "AC1", "command": f'{PY} -c "import calc; assert calc.add(2, 2) == 4"'}]
        res = cf.mutation_probe(repo, "HEAD", ["extra.py"], crit)
        self.assertFalse(res["criteria"][0]["discriminates"])  # only the retry's own file reverted
        res = cf.mutation_probe(repo, "HEAD", ["extra.py"], crit, earlier=["calc.py", "gone.py"])
        self.assertEqual(res["status"], "ran")  # an earlier file that no longer qualifies is skipped
        self.assertTrue(res["criteria"][0]["discriminates"])
        self.assertEqual(sorted(res["reverted"]), ["calc.py", "extra.py"])


class SourceBinding(ExecCase):
    def test_edit_after_the_verdict_blocks_end_verified(self):
        repo = self.git_repo()
        self.chdir(repo)
        nonce = self.to_verifier(changed=["calc.py"], repo=repo)
        v = self.verdict_file(1, nonce=nonce)
        for a in v["command_assessments"]:
            a.update(regression_guard=True, reason="fixture command")
        jdump(self.dir / "verdict-a1.json", v)
        (repo / "calc.py").write_text("def add(a, b):\n    return 0\n", encoding="utf-8")
        code, _, err = self.end_verified()
        self.assertEqual(code, 2)
        self.assertIn("source files changed after the Verifier was dispatched: calc.py", err)
        (repo / "calc.py").write_text(FIXED, encoding="utf-8")
        code, _, err = self.end_verified()
        self.assertEqual(code, 0, err)


class RunLog(ExecCase):
    def test_bad_lines_are_skipped_and_do_not_swallow_the_next_event(self):
        log = self.tmp / "log" / "runs.jsonl"
        log.parent.mkdir()
        log.write_text('[1]\n{"task_id": "a", "ev', encoding="utf-8")
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            self.assertTrue(cf._append_event(log, {"task_id": "t", "event": "start"}))
            self.assertEqual([e["task_id"] for e in cf._events(log)], ["t"])
        self.assertIn("skipped bad line", err.getvalue())

    def test_start_ignores_run_files_only_under_councilflow(self):
        repo = self.git_repo()
        self.chdir(repo)
        crit = self.tmp / "c.json"
        jdump(crit, [{"id": "AC1", "text": "x"}])
        for runs in (".councilflow/v2/runs.jsonl", "plain/runs.jsonl"):
            code, _, errs = run("start", "t", "--runs", runs, "--criteria", crit)
            self.assertEqual(code, 0, errs)
        self.assertFalse((repo / "plain/.gitignore").exists())
        status = subprocess.run(["git", "status", "--porcelain", "-uall"], capture_output=True, text=True).stdout
        self.assertNotIn(".councilflow", status)



class LeadHeadroomGate(ExecCase):
    def test_worker_is_blocked_until_the_leads_compress_call_is_logged(self):
        d = self.tmp / "run"
        d.mkdir()
        tool = "mcp__headroom__headroom_compress"
        self.assertFalse(cf._lead_called(d, tool))
        log = d / "tool-log.jsonl"
        log.write_text(json.dumps({"agent": "councilflow:flow-worker", "tool": tool, "ok": True}) + "\n"
                       + json.dumps({"agent": "lead", "tool": tool, "ok": False}) + "\n", encoding="utf-8")
        self.assertFalse(cf._lead_called(d, tool))
        with log.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps({"agent": "lead", "tool": tool, "ok": True}) + "\n")
        self.assertTrue(cf._lead_called(d, tool))
        self.assertEqual(cf.cfcaps.by_id(cf.cfcaps.load_registry(), "headroom")["lead_call"], tool)

    def test_resolve_names_the_missing_call(self):
        crit = [{"id": "AC1", "text": "x", "command": "python -c pass"}]
        reg = self.reg
        data = json.loads(Path(reg).read_text(encoding="utf-8"))
        data["capabilities"][0]["lead_call"] = "mcp__headroom__headroom_compress"
        jdump(reg, data)
        self.start(crit)
        self.assertEqual(run("classify", self.dir, "--files", "a.py")[0], 0)
        self.assertEqual(self.adhd_facts(known_root_cause=True)[0], 0)
        self.assertEqual(self.s3("preflight", self.dir)[0], 0)
        self.assertEqual(self.packet(crit, "skipped")[0], 0)
        rec = cf.resolve_run(self.dir, "worker", reg, self.tmp, self.tmp / "agents")
        self.assertTrue(any("has not run" in why for why in rec["blocked_by"]), rec["blocked_by"])
        (self.dir / "tool-log.jsonl").write_text(json.dumps({"agent": "lead", "tool": "mcp__headroom__headroom_compress", "ok": True}) + "\n",
                                                 encoding="utf-8")
        rec = cf.resolve_run(self.dir, "worker", reg, self.tmp, self.tmp / "agents")
        self.assertEqual(rec["blocked_by"], [])


class LeadHookRecord(unittest.TestCase):
    def test_hook_records_only_the_compress_call_of_the_main_session(self):
        hook = Path(__file__).resolve().parents[1] / "plugins/councilflow/hooks/toollog.py"
        with tempfile.TemporaryDirectory() as tmp:
            run_dir = Path(tmp) / ".councilflow/v2/t"
            run_dir.mkdir(parents=True)
            (run_dir / "baseline.json").write_text("{}", encoding="utf-8")
            (run_dir.parent / "runs.jsonl").write_text('{"task_id": "t", "event": "start"}\n', encoding="utf-8")
            for agent, tool in ((None, "Read"), (None, "mcp__headroom__headroom_compress"),
                                (None, "mcp__headroom__headroom_compress"), ("lead", "mcp__headroom__headroom_compress")):
                event = {"tool_name": tool, "cwd": tmp, "hook_event_name": "PostToolUse", "agent_type": agent}
                if agent is None:
                    del event["agent_type"]
                subprocess.run([sys.executable, "-I", str(hook)], check=True, text=True, env={"SystemRoot": os.environ.get("SystemRoot", "")},
                               input=json.dumps(event))
            rows = [json.loads(x) for x in (run_dir / "tool-log.jsonl").read_text(encoding="utf-8").splitlines()]
        self.assertEqual([(r["agent"], r["tool"], r["ok"]) for r in rows], [("lead", "mcp__headroom__headroom_compress", True)] * 2)  # not the subagent named "lead"

if __name__ == "__main__":
    unittest.main()
