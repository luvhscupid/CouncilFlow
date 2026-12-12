"""Single-Lane Trust Upgrade (2026-12-12): fixed Verifier, MCP freshness, write scope, risk floor, cause-aware retry.

IDs in test names refer to reports/single-lane-trust-upgrade/bundle/docs/09-TEST-MATRIX.md.
"""
import json
from pathlib import Path
import unittest

from test_flow_integrity import CRITERIA, Flow, cf, host_model, jdump, run

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "plugins/councilflow/skills/flow/SKILL.md"


def jload(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


class FixedVerifier(Flow):
    def test_v01_v02_v06_verifier_tier_ignores_route_and_planner(self):
        for route in ({"status": "NO_MATCH", "worker_floor": None, "verifier": None},
                      {"status": "MATCHED", "route": "simple_change", "verifier": {"model": "sonnet", "effort": "medium"}}):
            packet = {"worker": {"model": "sonnet", "effort": "medium", "reason": "r", "override_reason": "owner said so"},
                      "route": route}
            self.assertEqual(cf._tier(packet, "verifier"), {"model": "opus", "effort": "high"})

    def test_v01_next_dispatches_the_fixed_tier(self):
        self.to_verifier()
        (self.dir / "dispatch-a1.json").unlink()
        act = self.next()
        self.assertEqual(act["action"], "dispatch_verifier")
        self.assertEqual((act["model"], act["effort"]), ("opus", "high"))

    def test_v03_retry_keeps_the_fixed_tier(self):
        nonce = self.to_verifier()
        self.verdict_file(1, "FAIL", nonce=nonce)
        code, out, err = run("retry", self.dir / "packet-a1.json", self.dir / "verdict-a1.json")
        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads(out)["verifier"], {"model": "opus", "effort": "high"})

    def test_v05_lead_claims_unverified_and_wrong_effort_block_completion(self):
        nonce = self.to_verifier()
        self.verdict_file(1, nonce=nonce)
        cases = [
            (lambda: run("model-evidence", self.dir, "--role", "verifier", "--attempt", 1, "--effective", "unverified"), "status 'unverified'"),
            (lambda: run("model-evidence", self.dir, "--role", "verifier", "--attempt", 1, "--effective", "claude-opus-5-5"), "source 'lead_claim'"),
            (lambda: host_model(self.dir, "verifier", 1, effort="medium"), "different model than intended"),
            (lambda: host_model(self.dir, "verifier", 1, model="claude-sonnet-5-5"), "different model than intended"),
        ]
        for record, why in cases:
            with self.subTest(why=why):
                record()
                code, _, err = self.end_verified()
                self.assertEqual(code, 2)
                self.assertIn(why, err)
        (self.dir / "model-verifier-a1.json").unlink()
        self.assertIn("no model-verifier-a1.json", self.end_verified()[2])
        self.assertEqual(host_model(self.dir, "verifier", 1)[0], 0)
        code, _, err = self.end_verified()
        self.assertEqual(code, 0, err)

    def test_transcript_of_another_agent_or_reused_id_is_refused(self):
        self.to_verifier()
        tdir = self.tmp / "transcripts"
        tdir.mkdir(exist_ok=True)
        (tdir / "agent-zz11zz.jsonl").write_text(json.dumps({"type": "assistant", "message": {"model": "claude-opus-5-5"}}) + "\n",
                                               encoding="utf-8")
        jdump(tdir / "agent-zz11zz.meta.json", {"agentType": "general-purpose"})
        code, _, err = run("model-evidence", self.dir, "--role", "verifier", "--attempt", 1, "--transcript", tdir / "agent-zz11zz.jsonl")
        self.assertEqual(code, 2)
        self.assertIn("not 'councilflow:flow-verifier'", err)
        self.assertEqual(host_model(self.dir, "worker", 1, model="claude-sonnet-5-5", effort="medium", agent_id="same0001")[0], 0)
        jdump(self.dir / "model-worker-a2.json", jload(self.dir / "model-worker-a1.json"))
        (self.dir / "model-worker-a1.json").unlink()
        code, _, err = host_model(self.dir, "worker", 1, model="claude-sonnet-5-5", effort="medium", agent_id="same0001")
        self.assertEqual(code, 2)
        self.assertIn("already recorded in model-worker-a2.json", err)

    def test_transcript_tokens_and_effort_are_recorded(self):
        self.to_verifier()
        rec = jload(self.dir / "model-verifier-a1.json")
        self.assertEqual((rec["effective"], rec["effective_effort"], rec["source_kind"], rec["status"]),
                         ("claude-opus-5-5", "high", "host_transcript", "match"))
        self.assertEqual(rec["tokens"]["output_tokens"], 5)

    def test_v04_skill_has_no_model_less_fallback(self):
        text = SKILL.read_text(encoding="utf-8")
        self.assertNotIn("retry without `effort`, then without `model`", text)
        self.assertIn("never without `model`", text)

    def test_telemetry_keeps_unknown_distinct_from_zero(self):
        self.to_verifier()
        tel = jload_out(run("telemetry", self.dir))
        a1 = tel["attempts"][0]
        self.assertEqual(a1["worker"]["model"], "unverified")
        self.assertEqual(a1["worker"]["tokens"], "unknown")
        self.assertEqual(a1["verifier"]["tokens"]["output_tokens"], 5)
        self.assertEqual(a1["verdict"], "unknown")
        self.assertEqual(tel["final_outcome"], "open")
        self.assertIsNone(a1["retry_cause"])


def jload_out(res):
    code, out, err = res
    assert code == 0, err
    return json.loads(out)


if __name__ == "__main__":
    unittest.main()
