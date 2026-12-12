"""Step 5 of the Single-Lane Trust Upgrade (cause-aware retry, E-01..E-10) and the 2026-12-12 audit fixes.

IDs refer to reports/single-lane-trust-upgrade/bundle/docs/09-TEST-MATRIX.md.
"""
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import unittest

from test_flow_integrity import Flow, cf, host_model, jdump, run
from test_flow_single_lane import git, new_repo

ROOT = Path(__file__).resolve().parents[1]
ROUTES = ROOT / "plugins/councilflow/skills/flow/routes.json"


def jload(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


class RetryCauses(Flow):
    def blocked(self, n, kind=None, blocker="cannot continue"):
        self.report(n, status="blocked", blocker=blocker, changed_files=[], **({"blocker_kind": kind} if kind else {}))

    def retry(self, n, src="report", *opts):
        return run("retry", self.dir / f"packet-a{n}.json", self.dir / f"{src}-a{n}.json", *opts)

    def tier(self, n):
        w = jload(self.dir / f"packet-a{n}.json")["worker"]
        return w["model"], w["effort"]

    def fail_attempt(self, n, results=None):
        """Attempt n (n > 1) driven to a recorded FAIL; `results` overrides per-criterion results."""
        self.assertEqual(self.s3("resolve", self.dir, "--role", "worker")[0], 0)  # a recorded Worker of the right category
        self.report(n)
        run("model-evidence", self.dir, "--role", "worker", "--attempt", n, "--effective", "unverified")
        self.assertEqual(run("check", self.dir)[0], 0)
        self.mutate()
        self.s3("resolve", self.dir, "--role", "verifier")
        host_model(self.dir, "verifier", n)
        code, out, err = run("dispatch", self.dir)
        self.assertEqual(code, 0, err)
        def edit(v):  # set before saving: a saved verdict is in verdicts.jsonl and cannot be rewritten
            for c in v["criteria"]:
                c["result"] = (results or {}).get(c["id"], c["result"])
        self.verdict_file(n, "FAIL", nonce=json.loads(out)["nonce"], edit=edit)

    def test_e01_environment_does_not_consume_a_worker_attempt_and_is_capped(self):
        self.packet()
        for n in (1, 2):
            self.blocked(n, "environment", "pip index unreachable")
            code, _, err = self.retry(n, "report", "--note", "proxy fixed")
            self.assertEqual(code, 0, err)
            self.assertEqual(jload(self.dir / f"packet-a{n + 1}.json")["retry"]["cause"], "environment")
            self.assertEqual(cf.worker_attempts(self.dir, n + 1), 1)
        self.blocked(3, "environment")
        code, out, _ = self.retry(3, "report", "--note", "again")
        self.assertEqual((code, json.loads(out)["next"]), (2, "ask_owner"))  # cap: two environment retries
        self.assertFalse((self.dir / "packet-a4.json").exists())

    def test_environment_needs_a_repair_note(self):
        self.packet()
        self.blocked(1, "environment")
        code, _, err = self.retry(1, "report")
        self.assertEqual(code, 2)
        self.assertIn("--note", err)

    def test_e02_missing_context_is_supplied_at_the_same_tier(self):
        self.packet()
        self.blocked(1, "missing_context", "which config file?")
        self.assertIn("--context", self.retry(1, "report")[2])
        code, out, err = self.retry(1, "report", "--context", "config lives in settings.toml")
        self.assertEqual(code, 0, err)
        self.assertIn("settings.toml", jload(self.dir / "packet-a2.json")["context"])
        self.assertEqual((self.tier(2), cf.worker_attempts(self.dir, 2)), (self.tier(1), 1))

    def test_e03_bad_packet_is_replanned_at_the_same_tier(self):
        self.packet()
        self.blocked(1, "bad_packet", "instructions name a missing function")
        draft = dict(self.draft(), instructions=["edit the real function"], criteria=[{"id": "X", "text": "ignored"}])
        jdump(self.tmp / "replan.json", draft)
        code, out, err = self.retry(1, "report", "--replan", self.tmp / "replan.json")
        self.assertEqual(code, 0, err)
        p1, p2 = jload(self.dir / "packet-a1.json"), jload(self.dir / "packet-a2.json")
        self.assertEqual((p2["instructions"], p2["criteria"], self.tier(2)), (["edit the real function"], p1["criteria"], self.tier(1)))
        self.assertEqual(p2["retry"]["action"], "packet re-planned")

    def test_e04_invalid_verdicts_redispatch_the_verifier_then_stop(self):
        self.to_verifier()
        before = self.tier(1)
        for _ in range(cf.VERIFIER_REDISPATCHES):
            self.verdict_file(1, nonce="wrong")
            self.assertEqual(run("dispatch", self.dir)[0], 0)  # the invalid verdict is set aside, the Verifier re-sent
        self.verdict_file(1, nonce="wrong")
        self.assertEqual(self.next()["action"], "ask_owner")
        code, _, err = run("dispatch", self.dir)
        self.assertEqual(code, 2)
        self.assertIn("ask_owner", err)
        self.assertEqual(self.tier(1), before)

    def test_e05_same_criterion_failing_twice_raises_one_tier(self):
        nonce = self.to_verifier()
        self.verdict_file(1, "FAIL", nonce=nonce)
        code, out, err = self.retry(1, "verdict")
        self.assertEqual(code, 0, err)
        self.assertEqual(self.tier(2), self.tier(1))  # first failure: same tier
        self.fail_attempt(2)
        code, out, err = self.retry(2, "verdict")
        self.assertEqual(code, 0, err)
        self.assertEqual(self.tier(3), ("sonnet", "high"))
        self.assertIn("failed on two attempts in a row", jload(self.dir / "packet-a3.json")["retry"]["action"])

    def test_e06_previously_passing_criterion_that_breaks_raises_one_tier(self):
        nonce = self.to_verifier()
        self.verdict_file(1, "FAIL", nonce=nonce, edit=lambda v: v["criteria"][1].update(result="pass"))  # AC2 passed on attempt 1
        self.assertEqual(self.retry(1, "verdict")[0], 0)
        self.fail_attempt(2, {"AC1": "pass", "AC2": "fail"})
        self.assertEqual(cf.escalation_trigger(self.dir, 2, jload(self.dir / "verdict-a2.json")),
                         "previously passing criterion AC2 now fails")
        self.assertEqual(self.retry(2, "verdict")[0], 0)
        self.assertEqual(self.tier(3), ("sonnet", "high"))

    def test_regression_reported_by_the_verifier_raises_one_tier(self):
        self.assertEqual(cf.escalation_trigger(self.tmp, 1, {"criteria": [], "regressions": ["AC9 broke"]}),
                         "the Verifier reported a regression")

    def test_e07_unknown_or_wrong_criteria_stops_and_asks_the_owner(self):
        self.packet()
        self.blocked(1)  # no blocker_kind: the cause is unknown
        code, out, _ = self.retry(1, "report")
        self.assertEqual((code, json.loads(out)["next"], json.loads(out)["cause"]), (2, "ask_owner", "unknown"))
        code, out, _ = self.retry(1, "report", "--cause", "wrong_criteria")
        self.assertEqual((code, json.loads(out)["cause"]), (2, "wrong_criteria"))
        self.assertFalse((self.dir / "packet-a2.json").exists())

    def test_e08_worker_attempt_cap_is_three(self):
        nonce = self.to_verifier()
        self.verdict_file(1, "FAIL", nonce=nonce)
        self.assertEqual(self.retry(1, "verdict")[0], 0)
        self.fail_attempt(2)
        self.assertEqual(self.retry(2, "verdict")[0], 0)
        self.fail_attempt(3)
        self.assertEqual(self.next()["action"], "escalate")
        code, out, _ = self.retry(3, "verdict")
        self.assertEqual((code, json.loads(out)["next"]), (2, "escalate"))

    def test_e09_a_cause_label_cannot_lower_the_tier(self):
        self.packet()
        self.blocked(1, "implementation")  # a Worker cannot label its own block as implementation
        self.assertEqual(json.loads(self.retry(1, "report")[1])["cause"], "unknown")
        self.blocked(1, "environment")
        self.assertEqual(self.retry(1, "report", "--note", "fixed")[0], 0)
        p1, p2 = jload(self.dir / "packet-a1.json"), jload(self.dir / "packet-a2.json")
        p2["worker"].update(model="sonnet", effort="medium")
        p1["worker"].update(model="opus", effort="medium")
        self.assertIn("a retry never lowers the Worker tier", cf.check_packet(p2, original=p1))

    def test_e10_numbering_stays_contiguous_across_causes(self):
        self.packet()
        self.blocked(1, "environment")
        self.assertEqual(self.retry(1, "report", "--note", "fixed")[0], 0)
        self.blocked(2, "missing_context")
        self.assertEqual(self.retry(2, "report", "--context", "use v2 api")[0], 0)
        self.assertEqual(sorted(f.name for f in self.dir.glob("packet-a*.json")), ["packet-a1.json", "packet-a2.json", "packet-a3.json"])
        self.assertNotEqual(self.retry(1, "report", "--note", "x")[0], 0)  # never from an old packet, never a gap or overwrite
        self.assertEqual([jload(self.dir / f"packet-a{n}.json")["retry"]["cause"] for n in (2, 3)], ["environment", "missing_context"])


class OutOfScopeRetry(Flow):
    def test_owner_authorized_writes_add_recomputes_the_floor(self):
        repo = new_repo(self.tmp / "repo")
        os.chdir(repo)  # RunCase restores the cwd
        self.start()
        jdump(self.dir / "draft.json", dict(self.draft(), writes=["a.py"]))
        self.assertEqual(run("packet", self.dir / "draft.json", "--task-id", "T1", "--dir", self.dir)[0], 0)
        (repo / "a.py").write_text("A = 2\n", encoding="utf-8")
        (repo / "db_migration.py").write_text("M = 1\n", encoding="utf-8")
        self.report(1, changed_files=["a.py", "db_migration.py"])
        self.assertEqual(self.next()["action"], "scope_violation")
        p, r = self.dir / "packet-a1.json", self.dir / "report-a1.json"
        self.assertIn("--owner-authorized", run("retry", p, r, "--cause", "out_of_scope", "--writes-add", "db_migration.py")[2])
        code, out, err = run("retry", p, r, "--cause", "out_of_scope", "--writes-add", "db_migration.py", "--owner-authorized", "owner: ok in chat")
        self.assertEqual(code, 0, err)
        p2 = jload(self.dir / "packet-a2.json")
        self.assertEqual((p2["writes"], (p2["worker"]["model"], p2["worker"]["effort"])), (["a.py", "db_migration.py"], ("opus", "medium")))
        self.assertEqual(p2["retry"]["owner_authorization"], "owner: ok in chat")
        self.assertEqual(cf.worker_attempts(self.dir, 2), 2)  # the Worker ran: the attempt counts


class AuditFixes(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)

    def test_owner_rules_are_found_from_a_subfolder(self):  # audit 1
        repo = new_repo(self.tmp / "repo")
        (repo / ".councilflow").mkdir()
        jdump(repo / ".councilflow/risk.json", {"risk_rules": [{"route": "hard_reasoning", "paths": ["billing/*"]}]})
        (repo / "src").mkdir()
        self.assertEqual(cf.route("small bug fix", writes=["billing/x.py"], cwd=repo / "src")["floor_route"], "hard_reasoning")

    def test_new_sensitive_ignored_files_count_as_changes_caches_do_not(self):  # audit 3
        repo = new_repo(self.tmp / "repo")
        (repo / ".gitignore").write_text("*.log\n.env*\n__pycache__/\n", encoding="utf-8")
        git(repo, "commit", "-qam", "ignore")
        d = self.tmp / "run"
        d.mkdir()
        jdump(d / "start-snapshot.json", cf.start_snapshot(repo))
        (repo / ".env.local").write_text("TOKEN=placeholder\n", encoding="utf-8")
        (repo / "__pycache__").mkdir()
        (repo / "__pycache__" / "a.pyc").write_bytes(b"x")
        (repo / "run.log").write_text("x\n", encoding="utf-8")
        changed, why, root = cf.scope_changes(d, repo)
        self.assertEqual((changed, why), ([".env.local"], None))
        self.assertEqual(Path(root), repo.resolve())

    def test_a_packet_from_before_the_tag_table_keeps_its_floor(self):  # audit 6
        legacy = {"route": {"engine": "aurelio-labs/semantic-router", "route": "high_risk"}, "writes": ["a.py"], "criteria": []}
        self.assertEqual(cf.packet_floor(legacy, cwd=self.tmp)["worker_floor"], {"model": "opus", "effort": "medium"})

    def test_doctor_rejects_a_tier_route_cannot_rank(self):  # audit 7
        cfg = jload(ROUTES)
        cfg["routes"][0]["metadata"]["worker_model"] = "haiku"
        bad = self.tmp / "routes.json"
        jdump(bad, cfg)
        row = next(r for r in cf.doctor(config_path=bad) if r["check"] == "routes.json valid")
        self.assertFalse(row["ok"])
        self.assertIn("haiku/medium", row["detail"])

    def test_env_equals_probe_kind_is_gone(self):  # audit 9
        self.assertIn("unknown probe kind", cf.cfcaps.probe({"kind": "env_equals", "var": "X", "value": "1"}, {})["detail"])

    def test_hook_reads_only_the_tail_of_the_runs_log(self):  # audit 10
        spec = importlib.util.spec_from_file_location("toollog", ROOT / "plugins/councilflow/hooks/toollog.py")
        hook = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(hook)
        v2 = self.tmp / ".councilflow/v2"
        (v2 / "T9").mkdir(parents=True)
        (v2 / "T9" / "baseline.json").write_text("{}", encoding="utf-8")
        filler = "".join(json.dumps({"task_id": f"x{i}", "event": "dispatch", "pad": "p" * 80}) + "\n" for i in range(4000))
        (v2 / "runs.jsonl").write_text(filler + json.dumps({"task_id": "T9", "event": "start"}) + "\n", encoding="utf-8")
        self.assertGreater((v2 / "runs.jsonl").stat().st_size, hook.TAIL)
        self.assertEqual(hook.active_run(self.tmp), v2 / "T9")
        (v2 / "runs.jsonl").write_text(json.dumps({"task_id": "T9", "event": "start"}) + "\n" + filler, encoding="utf-8")
        self.assertIsNone(hook.active_run(self.tmp))  # the documented limit: a start more than TAIL bytes back


if __name__ == "__main__":
    unittest.main()
