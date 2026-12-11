"""CouncilFlow 2.x capability evidence: CONFIGURED, PRELOADED, OBSERVED and APPLIED stay separate, and the gates do not move.

Class names carry one selector word each (-k is a case-sensitive substring match), so the groups stay disjoint.
"""
import json
from pathlib import Path
import sys
import tempfile
import unittest

import test_flow_capabilities as tc
import test_flow_integrity as ti
from test_flow_integrity import cf, jdump, run

cfcaps = cf.cfcaps
ROOT = ti.ROOT
FLOW = ROOT / "plugins/councilflow/skills/flow"
EXPECTED_IDS = {
    "headroom", "semantic-router", "codebase-memory", "ponytail-ultra", "karpathy-guidelines", "independent-verification", "adhd",
    "frontend-design", "impeccable", "ui-ux-pro-max", "web-design-guidelines", "website-stack", "tailwind", "react", "antislop",
    "antislop-code", "antislop-ui", "antislop-human", "antislop-layoutmobile", "antislop-copywriting", "antislop-pixel",
    "browser-verification"}
SUMMARY_KEYS = ["mandatory_satisfied", "unavailable", "configured_not_observed", "observed_application_unverified", "application_evidenced"]
FIX = {"observation": "unknown: test fixture", "application": "unknown: test fixture"}


class EvCase(tc.CapCase):
    def rep(self, *extra):
        code, out, err = run("capability-report", self.dir, *extra)
        self.assertEqual(code, 0, err)
        return json.loads(out)

    def row(self, rep, role, cid):
        return next(r for r in rep["roles"][role]["rows"] if r["capability"] == cid)

    def host(self, role, skills, **kw):
        jdump(self.dir / f"host-evidence-{role}-a1.json", {"schema": "cf-host-evidence-1", "role": role, "attempt": 1,
                                                          "preloaded_by_host": skills, **kw})

    def snapshot(self):
        return sorted((p.relative_to(self.dir).as_posix(), p.stat().st_size, p.stat().st_mtime_ns) for p in self.dir.rglob("*"))

    def verified_run(self, **extra):
        nonce = self.to_verifier()
        self.verdict_file(1, nonce=nonce, **extra)


class ReportTests(EvCase):
    def test_rows_exist_per_role_with_four_states_and_provenance(self):
        self.to_verifier()
        rep = self.rep()
        self.assertEqual(sorted(rep["roles"]), ["planner", "verifier", "worker"])
        for role, r in rep["roles"].items():
            self.assertEqual(r["bundle_file"], "bundle-planner.json" if role == "planner" else f"bundle-{role}-a1.json")
            for row in r["rows"]:
                for k in ("task_id", "attempt", "role", "capability", "kind", "mandatory", "sha256", "bundle_ts", "source_file",
                          "configured", "preloaded", "observed", "applied"):
                    self.assertIn(k, row)
                self.assertEqual((row["task_id"], row["attempt"], row["role"], row["source_file"]), ("T1", 1, role, r["bundle_file"]))
                self.assertIn(row["observed"]["state"], ("observed", "declared", "not_observed", "unknown"))
                self.assertIn(row["applied"]["state"], ("evidenced", "unknown"))
                self.assertTrue(row["observed"]["source"] and row["applied"]["source"])
        w = self.row(rep, "worker", "m-base")
        self.assertEqual((w["configured"], w["preloaded"], w["kind"], w["sha256"]), (True, True, "skill", ti.sha(self.tmp / "skills/m-base/SKILL.md")))
        infra = self.row(rep, "planner", "infra")
        self.assertEqual((infra["configured"], infra["preloaded"], infra["sha256"]), (True, None, None))

    def test_default_attempt_is_the_latest_and_the_option_selects_another(self):
        self.to_verifier()
        for name in ("packet", "bundle-worker", "bundle-verifier"):
            data = json.loads((self.dir / f"{name}-a1.json").read_text(encoding="utf-8"))
            data["attempt"] = 2
            jdump(self.dir / f"{name}-a2.json", data)
        self.assertEqual(self.rep()["attempt"], 2)
        self.assertEqual(self.rep("--attempt", 1)["roles"]["worker"]["bundle_file"], "bundle-worker-a1.json")
        self.assertEqual(self.rep("--attempt", 2)["roles"]["worker"]["bundle_file"], "bundle-worker-a2.json")

    def test_preloaded_without_host_evidence_stays_unknown(self):
        self.to_verifier()
        row = self.row(self.rep(), "worker", "m-base")
        self.assertTrue(row["preloaded"])
        self.assertEqual(row["observed"]["state"], "unknown")
        self.assertIn("host-evidence-worker-a1.json", row["observed"]["source"])

    def test_observed_does_not_produce_applied(self):
        self.to_verifier()
        self.host("worker", ["m-base"])
        row = self.row(self.rep(), "worker", "m-base")
        self.assertEqual((row["observed"]["state"], row["applied"]["state"]), ("observed", "unknown"))

    def test_the_command_writes_nothing(self):
        self.to_verifier()
        before = self.snapshot()
        self.rep()
        self.rep("--attempt", 1)
        self.assertEqual(self.snapshot(), before)

    def test_old_style_bundles_are_still_readable_and_report_unknown(self):
        self.to_verifier()
        for name in ("bundle-planner", "bundle-worker-a1", "bundle-verifier-a1"):
            f = self.dir / f"{name}.json"
            b = json.loads(f.read_text(encoding="utf-8"))
            b.pop("infrastructure")
            for c in b["capabilities"]:
                c.pop("evidence")
            jdump(f, b)
        rep = self.rep()
        self.assertTrue(any("predates infrastructure rows" in n for n in rep["notes"]))
        row = self.row(rep, "worker", "m-base")
        self.assertEqual((row["configured"], row["preloaded"], row["observed"]["state"], row["applied"]["state"]), (False, False, "unknown", "unknown"))
        self.assertNotIn("infra", [r["capability"] for r in rep["roles"]["worker"]["rows"]])

    def test_a_skipped_planner_is_not_listed(self):
        self.to_verifier(planner="skipped")
        self.assertNotIn("planner", self.rep()["roles"])

    def test_a_gate_file_that_says_skipped_hides_an_existing_planner_bundle(self):
        self.to_verifier()
        self.assertIn("planner", self.rep()["roles"])
        gate = json.loads((self.dir / "planner-gate.json").read_text(encoding="utf-8"))
        jdump(self.dir / "planner-gate.json", {**gate, "skipped": True})
        self.assertNotIn("planner", self.rep()["roles"])

    def test_a_missing_bundle_is_a_note_and_no_bundle_at_all_is_an_error(self):
        self.to_verifier()
        (self.dir / "bundle-verifier-a1.json").unlink()
        rep = self.rep()
        self.assertNotIn("verifier", rep["roles"])
        self.assertTrue(any("bundle-verifier-a1.json" in n for n in rep["notes"]))
        empty = self.tmp / "empty"
        empty.mkdir()
        self.assertEqual(run("capability-report", empty)[0], 2)
        self.assertEqual(run("capability-report", self.tmp / "nope")[0], 2)


class ObservedTests(EvCase):
    ROUTER = {"id": "semantic-router", "name": "router", "type": "infrastructure", "mandatory": True, "status": "resolved",
              "categories": ["backend"], "roles": ["planner", "worker", "verifier"], "limitations": "t", **FIX,
              "probes": [{"name": "up", "kind": "command", "argv": [sys.executable, "-c", "print('up')"], "expect": "^up"}]}

    def test_a_skill_is_observed_not_observed_or_unknown_from_host_evidence(self):
        self.to_verifier()
        state = lambda: self.row(self.rep(), "worker", "m-base")["observed"]
        self.assertEqual(state()["state"], "unknown")
        self.host("worker", ["other-skill"])
        self.assertEqual(state()["state"], "not_observed")
        self.host("worker", ["m-base", "other-skill"])
        got = state()
        self.assertEqual((got["state"], got["source"]), ("observed", "host-evidence-worker-a1.json preloaded_by_host"))
        self.assertEqual(self.row(self.rep(), "verifier", "m-base")["observed"]["state"], "unknown")  # another role's file is not this role's evidence

    def test_the_planner_reads_host_evidence_of_attempt_zero_else_the_first_one(self):
        path = self.tmp / "skills" / "m-plan" / "SKILL.md"
        path.parent.mkdir(parents=True)
        path.write_text("---\nname: m-plan\ndescription: t\n---\nbody\n", encoding="utf-8")
        self.reg_edit(lambda r: r["capabilities"].append({
            "id": "m-plan", "name": "m-plan", "type": "methodology", "kind": "skill", "mandatory": True, "status": "resolved",
            "roles": ["planner"], "categories": "*", "location": {"kind": "file", "path": str(path), "name": "m-plan"},
            "preload_name": "m-plan", "pinned_sha256": ti.sha(path), "limitations": "t", **FIX}))
        (self.tmp / "agents" / "flow-planner.md").write_text(
            "---\nname: flow-planner\ndescription: test\ntools: Read\nskills:\n  - m-plan\n---\nbody\n", encoding="utf-8")
        self.to_verifier()
        get = lambda: self.row(self.rep(), "planner", "m-plan")
        self.assertEqual((get()["preloaded"], get()["observed"]["state"]), (True, "unknown"))
        jdump(self.dir / "host-evidence-planner-a1.json", {"preloaded_by_host": ["m-plan"]})
        self.assertEqual(get()["observed"], {"state": "observed", "source": "host-evidence-planner-a1.json preloaded_by_host"})
        jdump(self.dir / "host-evidence-planner-a0.json", {"preloaded_by_host": []})
        self.assertEqual(get()["observed"], {"state": "not_observed", "source": "host-evidence-planner-a0.json preloaded_by_host"})

    def test_the_router_route_is_declared_not_observed(self):
        """F7: the packet's route field is an editable record, so it is never reported as an independent observation."""
        self.reg_edit(lambda r: r["capabilities"].append(self.ROUTER))
        self.to_verifier()
        got = self.row(self.rep(), "worker", "semantic-router")["observed"]
        self.assertEqual(got["state"], "declared")
        self.assertIn("packet-a1.json route engine=aurelio-labs/semantic-router", got["source"])
        self.assertIn("fallback=False", got["source"])
        self.assertIn("not independently observed", got["source"])
        p = json.loads((self.dir / "packet-a1.json").read_text(encoding="utf-8"))
        jdump(self.dir / "packet-a1.json", {**p, "route": {"engine": "aurelio-labs/semantic-router", "route": "forged"}})
        self.assertEqual(self.row(self.rep(), "worker", "semantic-router")["observed"]["state"], "declared")  # an edit cannot reach observed
        self.assertIn("worker:semantic-router", cf.capability_summary(self.rep())["configured_not_observed"])

    def test_a_fallback_or_another_engine_is_not_observed(self):
        self.reg_edit(lambda r: r["capabilities"].append(self.ROUTER))
        self.to_verifier()
        p = json.loads((self.dir / "packet-a1.json").read_text(encoding="utf-8"))
        for route in ({"engine": "fallback-engine", "fallback": True}, {**p["route"], "fallback": True}, {"engine": "something-else"}):
            jdump(self.dir / "packet-a1.json", {**p, "route": route})
            got = self.row(self.rep(), "worker", "semantic-router")["observed"]
            self.assertEqual(got["state"], "not_observed", route)
            self.assertIn(f"engine={route['engine']}", got["source"])
        jdump(self.dir / "packet-a1.json", {k: v for k, v in p.items() if k != "route"})
        self.assertEqual(self.row(self.rep(), "worker", "semantic-router")["observed"]["state"], "unknown")

    def test_a_passing_probe_is_availability_and_other_infrastructure_stays_unknown(self):
        self.to_verifier()
        self.assertTrue(json.loads((self.dir / "preflight.json").read_text(encoding="utf-8"))["ok"])
        for role in ("planner", "worker", "verifier"):
            row = self.row(self.rep(), role, "infra")
            self.assertTrue(row["configured"])
            self.assertEqual(row["observed"]["state"], "unknown")
            self.assertEqual(row["applied"]["state"], "unknown")

    def test_nothing_is_manufactured(self):
        self.to_verifier()
        before = self.snapshot()
        self.host("worker", ["m-base"])
        extra = self.snapshot()
        self.rep()
        self.assertEqual(self.snapshot(), extra)
        self.assertEqual(len(extra) - len(before), 1)


class AppliedTests(EvCase):
    CITE = [{"id": "m-base", "evidence": "a.py:1 the smallest change"}]

    def refused_with(self, needle):
        self.assertIn(needle, " ".join(self.next().get("errors", [])))
        code, _, err = self.end_verified()
        self.assertEqual(code, 2, err)
        self.assertNotIn('"outcome": "verified"', self.log.read_text(encoding="utf-8"))

    def test_a_cited_worker_capability_is_accepted_and_marked_evidenced(self):
        self.verified_run(capability_application=self.CITE)
        self.assertEqual(self.next(), {"action": "done", "attempt": 1})
        self.assertEqual(self.end_verified()[0], 0)
        row = self.row(self.rep(), "worker", "m-base")
        self.assertEqual(row["applied"], {"state": "evidenced", "source": "verdict-a1.json", "evidence": "a.py:1 the smallest change"})
        self.assertEqual(row["observed"]["state"], "unknown")  # applied does not imply observed either

    def test_an_id_outside_the_worker_bundle_is_rejected(self):
        nonce = self.to_verifier()
        for bad in ("nope", "m-front"):
            self.verdict_file(1, nonce=nonce, capability_application=[{"id": bad, "evidence": "a.py:1"}])
            self.assertEqual(self.next()["action"], "fix_invalid")
            self.refused_with(f"capability_application id {bad} is not in bundle-worker-a1.json")

    def test_empty_or_whitespace_evidence_is_rejected(self):
        nonce = self.to_verifier()
        for ev in ("", "   \t"):
            self.verdict_file(1, nonce=nonce, capability_application=[{"id": "m-base", "evidence": ev}])
            self.refused_with("non-empty string id and evidence")

    def test_malformed_entries_are_rejected(self):
        nonce = self.to_verifier()
        for bad in (["m-base"], [{"evidence": "a.py:1"}], [{"id": "m-base"}], [{"id": 3, "evidence": "x"}], {"id": "m-base"}, "m-base", None):
            self.verdict_file(1, nonce=nonce, capability_application=bad)
            self.assertEqual(self.next()["action"], "fix_invalid", bad)
            self.assertEqual(self.end_verified()[0], 2, bad)

    def test_duplicate_ids_are_rejected(self):
        self.verified_run(capability_application=self.CITE + self.CITE)
        self.refused_with("duplicate capability_application id m-base")

    def test_a_verdict_without_the_field_or_with_an_empty_list_still_passes(self):
        nonce = self.to_verifier()
        self.verdict_file(1, nonce=nonce)
        self.assertEqual(self.next()["action"], "done")
        self.verdict_file(1, nonce=nonce, capability_application=[])
        self.assertEqual(self.end_verified()[0], 0)

    def test_an_invalid_missing_or_malformed_verdict_evidences_nothing(self):
        """F7: the standalone report holds the verdict to the same check as `end verified`."""
        nonce = self.to_verifier()
        applied = lambda: self.row(self.rep(), "worker", "m-base")["applied"]
        self.assertEqual(applied()["state"], "unknown")  # missing
        self.verdict_file(1, nonce="forged-nonce", capability_application=self.CITE)
        got, rep = applied(), self.rep()
        self.assertEqual(got["state"], "unknown")
        self.assertIn("not a valid verdict for this attempt: verdict nonce does not match", got["source"])
        self.assertTrue(any("evidences no application" in n for n in rep["notes"]))
        self.assertNotIn("worker:m-base", cf.capability_summary(rep)["application_evidenced"])
        (self.dir / "verdict-a1.json").write_text("{not json", encoding="utf-8")
        self.assertEqual(applied()["state"], "unknown")  # malformed
        self.verdict_file(1, nonce=nonce, capability_application=self.CITE, regressions=["broke b.py"])  # PASS with a regression
        self.assertEqual(applied()["state"], "unknown")
        self.verdict_file(1, nonce=nonce, capability_application=self.CITE)
        self.assertEqual(applied()["state"], "evidenced")  # valid

    def test_without_an_entry_the_row_is_unknown_even_after_a_successful_dispatch(self):
        self.verified_run()
        self.assertEqual(self.end_verified()[0], 0)
        row = self.row(self.rep(), "worker", "m-base")
        self.assertEqual(row["applied"]["state"], "unknown")
        self.assertIn("no Verifier-cited capability_application", row["applied"]["source"])

    def test_a_verifier_row_is_never_evidenced(self):
        self.verified_run(capability_application=self.CITE)
        rep = self.rep()
        for row in rep["roles"]["verifier"]["rows"] + rep["roles"]["planner"]["rows"]:
            self.assertEqual(row["applied"]["state"], "unknown", row["capability"])

    def test_the_template_and_every_verifier_agent_ask_for_it(self):
        files = [FLOW / "templates/verifier.md", *sorted((ROOT / "plugins/councilflow/agents").glob("flow-verifier*.md"))]
        self.assertEqual(len(files), 8)
        for f in files:
            self.assertIn("capability_application", f.read_text(encoding="utf-8"), f.name)

    def test_generated_agents_show_no_drift(self):
        code, out, err = run("gen-agents", "--check")
        self.assertEqual((code, json.loads(out)["drifted"]), (0, []), err)


class GateTests(EvCase):
    def refused(self):
        code, _, err = self.end_verified()
        self.assertEqual(code, 2, err)
        self.assertNotIn('"outcome": "verified"', self.log.read_text(encoding="utf-8"))
        return err

    def test_a_missing_mandatory_capability_blocks_resolve_and_completion(self):
        self.criteria = self.DOC
        self.ready(("README.md",))
        self.packet_only()
        self.assertEqual(self.s3("resolve", self.dir, "--role", "worker")[0], 2)
        self.assertIn("m-missing: unresolved", json.loads((self.dir / "bundle-worker-a1.json").read_text(encoding="utf-8"))["blocked_by"][0])
        self.refused()

    def test_a_skill_missing_from_the_agent_preload_manifest_blocks_resolve(self):
        self.ready()
        self.packet_only()
        (self.tmp / "agents" / "flow-worker.md").write_text("---\nname: flow-worker\ntools: Read\n---\nbody\n", encoding="utf-8")
        code, out, _ = self.s3("resolve", self.dir, "--role", "worker")
        self.assertEqual(code, 2)
        self.assertIn("preload manifest", out + " ".join(json.loads((self.dir / "bundle-worker-a1.json").read_text(encoding="utf-8"))["blocked_by"]))
        self.refused()

    def test_a_pinned_hash_mismatch_blocks_resolve(self):
        self.ready()
        self.packet_only()
        skill = self.tmp / "skills" / "m-base" / "SKILL.md"
        skill.write_text(skill.read_text(encoding="utf-8") + "edited\n", encoding="utf-8")
        self.assertEqual(self.s3("resolve", self.dir, "--role", "worker")[0], 2)
        self.assertIn("changed since it was pinned", " ".join(json.loads((self.dir / "bundle-worker-a1.json").read_text(encoding="utf-8"))["blocked_by"]))
        self.refused()

    def test_a_stale_bundle_blocks_completion(self):
        self.verified_run()
        self.reg_edit(lambda r: r.setdefault("note", "edited after resolve"))
        self.assertIn("stale", self.refused())

    def test_an_incorrect_role_or_category_assignment_blocks_completion(self):
        self.verified_run()
        f = self.dir / "bundle-worker-a1.json"
        b = json.loads(f.read_text(encoding="utf-8"))
        b["agent"] = "flow-worker-frontend"
        jdump(f, b)
        self.assertIn("another category/agent", self.refused())

    def test_a_failing_optional_capability_does_not_block_anything(self):
        opt = {"id": "opt", "name": "opt", "type": "infrastructure", "mandatory": False, "status": "resolved", "limitations": "t", **FIX,
               "categories": ["backend"], "roles": ["worker"],
               "probes": [{"name": "down", "kind": "command", "argv": [sys.executable, "-c", "import sys; sys.exit(1)"]}]}
        self.reg_edit(lambda r: r["capabilities"].append(opt))
        self.verified_run()
        self.assertTrue(json.loads((self.dir / "preflight.json").read_text(encoding="utf-8"))["ok"])
        code, out, err = self.end_verified()
        self.assertEqual(code, 0, err)
        summary = json.loads(out)["capability_summary"]
        self.assertEqual(summary["unavailable"], ["worker:opt"])
        self.assertNotIn("worker:opt", summary["mandatory_satisfied"])

    def test_completion_needs_no_host_evidence_and_no_application_evidence(self):
        self.verified_run()
        self.assertEqual(list(self.dir.glob("host-evidence-*")), [])
        code, out, err = self.end_verified()
        self.assertEqual(code, 0, err)
        printed = json.loads(out)["capability_summary"]
        logged = json.loads(self.log.read_text(encoding="utf-8").splitlines()[-1])["evidence"]["capability_summary"]
        self.assertEqual(printed, logged)
        self.assertEqual(list(printed), SUMMARY_KEYS)
        self.assertEqual(printed["mandatory_satisfied"], ["planner:infra", "worker:m-base", "worker:infra", "verifier:m-base", "verifier:infra"])
        self.assertEqual(printed["configured_not_observed"], printed["mandatory_satisfied"])
        self.assertEqual((printed["unavailable"], printed["observed_application_unverified"], printed["application_evidenced"]), ([], [], []))

    def test_the_summary_moves_ids_between_lists_as_evidence_arrives(self):
        self.verified_run(capability_application=[{"id": "m-base", "evidence": "a.py:1"}])
        self.host("worker", ["m-base"], agent_id="w1")
        code, out, err = self.end_verified()
        self.assertEqual(code, 0, err)
        s = json.loads(out)["capability_summary"]
        self.assertNotIn("worker:m-base", s["configured_not_observed"])
        self.assertIn("verifier:m-base", s["configured_not_observed"])
        self.assertEqual(s["application_evidenced"], ["worker:m-base"])
        self.assertEqual(s["observed_application_unverified"], [])
        self.assertIn("worker:m-base", s["mandatory_satisfied"])

    def test_observed_without_an_application_entry_is_listed_as_unverified(self):
        self.verified_run()
        self.host("worker", ["m-base"], agent_id="w1")
        s = json.loads(self.end_verified()[1])["capability_summary"]
        self.assertEqual(s["observed_application_unverified"], ["worker:m-base"])
        self.assertEqual(s["application_evidenced"], [])

    def test_a_summary_that_cannot_be_computed_never_blocks(self):
        self.verified_run()
        orig = cf.cfgates.capability_report  # verify_completion looks it up in the gates module
        cf.cfgates.capability_report = lambda *a, **k: (_ for _ in ()).throw(ValueError("boom"))
        self.addCleanup(setattr, cf.cfgates, "capability_report", orig)
        code, out, err = self.end_verified()
        self.assertEqual((code, json.loads(out)["capability_summary"]), (0, {"error": "boom"}), err)


class RegistryContractTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.f = Path(self._tmp.name) / "registry.json"

    def shipped(self):
        return json.loads((FLOW / "capabilities.json").read_text(encoding="utf-8"))

    def test_every_shipped_entry_keeps_its_id_and_names_an_evidence_source(self):
        reg = self.shipped()["capabilities"]
        self.assertEqual({c["id"] for c in reg}, EXPECTED_IDS)
        self.assertEqual(len(reg), 22)
        for c in reg:
            for f in ("observation", "application"):
                self.assertTrue(isinstance(c[f], str) and c[f].strip(), (c["id"], f))
        cfcaps.load_registry()

    def test_the_loader_rejects_a_missing_blank_or_bare_unknown_field(self):
        for field in ("observation", "application"):
            for bad in ("__missing__", "", "   ", "unknown", " Unknown. ", "unknown:", 7, None):
                reg = self.shipped()
                if bad == "__missing__":
                    del reg["capabilities"][0][field]
                else:
                    reg["capabilities"][0][field] = bad
                jdump(self.f, reg)
                with self.assertRaises(ValueError, msg=(field, bad)) as cm:
                    cfcaps.load_registry(self.f)
                self.assertIn(f"headroom: {field}", str(cm.exception))
                self.assertIn("required since CouncilFlow 2.2", str(cm.exception))
        reg = self.shipped()
        reg["capabilities"][0]["observation"] = "unknown: a reason"
        jdump(self.f, reg)
        self.assertEqual(cfcaps.load_registry(self.f)["capabilities"][0]["observation"], "unknown: a reason")

    def test_a_2_1_registry_without_evidence_fields_is_rejected_with_the_migration_hint(self):
        """F11: the fields are mandatory on purpose; a default would invent evidence semantics."""
        reg = self.shipped()
        for c in reg["capabilities"]:
            c.pop("observation"), c.pop("application")
        jdump(self.f, reg)
        with self.assertRaises(ValueError) as cm:
            cfcaps.load_registry(self.f)
        self.assertIn("required since CouncilFlow 2.2", str(cm.exception))
        release = (ROOT / "RELEASE.md").read_text(encoding="utf-8")
        self.assertIn("`observation` and `application`", release)
        code, _, err = run("capabilities", "--registry", self.f)
        self.assertEqual(code, 2)
        self.assertIn("observation must name an evidence source", err)

    def test_the_docs_describe_the_four_states_and_the_command(self):
        text = (ROOT / "docs/councilflow-2.0.md").read_text(encoding="utf-8")
        for word in ("CONFIGURED", "PRELOADED", "OBSERVED", "APPLIED", "capability-report", "capability_application", "capability_summary"):
            self.assertIn(word, text)


if __name__ == "__main__":
    unittest.main()
