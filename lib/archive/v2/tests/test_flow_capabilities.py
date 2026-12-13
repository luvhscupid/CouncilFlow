"""CouncilFlow 2.x mandatory-capability enforcement tests (offline).

Registry, skills and agents are throwaway fixtures built by test_flow_integrity.make_env and driven through the
real resolver, probes and CLI. Nothing here hard-codes an infrastructure pass. The last class checks the real
registry in this repository and environment.
"""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest

import test_flow_integrity as ti
from test_flow_integrity import PY, cf, jdump, pin_sha, run, sha

cfcaps = cf.cfcaps
ROOT = ti.ROOT


def jload(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


class CapCase(ti.Flow):
    DOC = [{"id": "AC1", "text": "the readme explains the flag"}]
    PAGE = [{"id": "AC1", "text": "the page shows the heading", "command": PY + " -c \"pass\""}]
    criteria = ti.CRITERIA

    def classify(self, files=("a.py",), declare=()):
        if not (self.dir / "baseline.json").exists():
            self.start(self.criteria)
        return run("classify", self.dir, "--files", *files, *(["--declare", *declare] if declare else []))

    def reg_edit(self, fn):
        reg = jload(self.reg)
        fn(reg)
        jdump(self.reg, reg)

    def ready(self, files=("a.py",), facts=None, planner=False):
        """classify + adhd + preflight (+ planner bundle) so that `resolve` can run."""
        self.assertEqual(self.classify(files)[0], 0)
        self.assertEqual(self.adhd_facts(**(facts or {"known_root_cause": True}))[0], 0)
        self.assertEqual(self.s3("preflight", self.dir)[0], 0)

    def packet_only(self, planner="ran"):
        self.packet(self.criteria, planner)


class ClassificationTests(CapCase):
    def cats(self, files, text=None, declare=()):
        out = cfcaps.classify([{"id": "A", "text": text or "do the thing"}], files, declare)
        return out["categories"]

    def test_backend(self):
        self.assertEqual(self.cats(["svc/api.py"], "the endpoint returns 404 for unknown ids"), ["backend"])

    def test_frontend_from_files(self):
        self.assertEqual(self.cats(["site/index.html", "site/app.css"], "page shows the heading"), ["frontend"])

    def test_script_inside_a_ui_directory_is_frontend_not_fullstack(self):
        self.assertEqual(self.cats(["site/app.js"], "the dashboard updates"), ["frontend"])

    def test_script_next_to_its_page_is_frontend(self):
        self.assertEqual(self.cats(["index.html", "style.css", "app.js"], "typing a value updates the total"), ["frontend"])
        self.assertEqual(self.cats(["server.js"], "typing a value updates the total"), ["backend"])
        self.assertEqual(self.cats(["web/index.html", "api/app.js"], "page shows totals"), ["fullstack"])  # not the same directory

    def test_fullstack_needs_both_deliverables(self):
        self.assertEqual(self.cats(["site/index.html", "api/server.py"], "dashboard shows the api totals"), ["fullstack"])
        self.assertEqual(self.cats(["api/server.py"], "dashboard shows totals"), ["fullstack"])  # the criteria need a UI too

    def test_documentation_only_when_no_code_deliverable(self):
        self.assertEqual(self.cats(["README.md", "docs/guide.md"], "the guide explains the flag"), ["documentation"])
        self.assertNotIn("documentation", self.cats(["a.py", "README.md"], "readme mentions the api"))

    def test_infrastructure_and_multi_label(self):
        self.assertEqual(self.cats([".github/workflows/ci.yml"], "ci runs the tests"), ["infrastructure"])
        self.assertEqual(self.cats([".github/workflows/ci.yml", "tool/build.py"], "ci builds the script"), ["backend", "infrastructure"])

    def test_title_words_alone_do_not_classify(self):
        with self.assertRaises(ValueError):
            cfcaps.classify([{"id": "A", "text": "Make it better"}], [])

    def test_declared_labels_only_add(self):
        self.assertEqual(self.cats(["a.py"], "script prints OK", ["infrastructure"]), ["backend", "infrastructure"])
        with self.assertRaises(ValueError):
            self.cats(["a.py"], "script prints OK", ["nonsense"])

    def test_classification_is_recorded_recomputed_and_cannot_shrink(self):
        self.assertEqual(self.classify(["a.py"])[0], 0)
        rec = jload(self.dir / "classification.json")
        self.assertEqual((rec["categories"], rec["criteria_sha256"]), (["backend"], jload(self.dir / "baseline.json")["criteria_sha256"]))
        rec["categories"] = ["documentation"]  # a Worker or Verifier trying to drop the category
        jdump(self.dir / "classification.json", rec)
        self.assertIn("does not follow", " ".join(self._next_errors()))
        jdump(self.dir / "classification.json", dict(rec, categories=["backend"]))
        self.assertEqual(run("classify", self.dir, "--files", "site/index.html")[0], 0)  # growing is fine
        self.assertEqual(jload(self.dir / "classification.json")["categories"], ["fullstack"])

    def _next_errors(self):
        try:
            cf.load_classification(self.dir)
        except ValueError as exc:
            return [str(exc)]
        return []


class AdhdTests(CapCase):
    TWO = {"question": "queue or cron?", "approaches": ["message queue", "cron poller"], "impact": ["architecture"]}

    def test_trigger_cases(self):
        self.assertTrue(cfcaps.adhd_decision({"decision_points": [self.TWO]})["trigger"])
        self.assertTrue(cfcaps.adhd_decision({"decision_points": [dict(self.TWO, impact=["design", "api"])]})["trigger"])

    def test_non_trigger_cases(self):
        for facts in ({"decision_points": [self.TWO], "owner_specified_approach": True},
                      {"decision_points": [self.TWO], "known_root_cause": True},
                      {"decision_points": [self.TWO], "syntax_fix": True},
                      {"decision_points": [self.TWO], "routine_maintenance": True},
                      {"decision_points": [dict(self.TWO, approaches=["only one"])]},
                      {"decision_points": [dict(self.TWO, approaches=["same", "SAME"])]},
                      {"decision_points": [dict(self.TWO, impact=["naming"])]},
                      {"decision_points": []}, {}):
            self.assertFalse(cfcaps.adhd_decision(facts)["trigger"], facts)

    def test_trigger_selects_adhd_planner_bundle_only_when_fired(self):
        self.ready(facts={"decision_points": [self.TWO]})
        out = self.s3("resolve", self.dir, "--role", "planner")
        self.assertEqual(out[0], 0, out[2])
        b = jload(self.dir / "bundle-planner.json")
        self.assertEqual((b["agent"], b["preload_manifest"]), ("flow-planner-adhd", ["m-adhd"]))
        self.adhd_facts(known_root_cause=True)
        self.s3("resolve", self.dir, "--role", "planner")
        b = jload(self.dir / "bundle-planner.json")
        self.assertEqual((b["agent"], b["preload_manifest"]), ("flow-planner", []))

    def test_planner_cannot_run_without_the_trigger_decision(self):
        self.classify()
        self.s3("preflight", self.dir)
        self.assertEqual(self.s3("resolve", self.dir, "--role", "planner")[0], 2)

    def test_parallel_capability_missing_blocks_instead_of_simulating(self):
        self.ready(facts={"decision_points": [self.TWO]})
        agent = self.tmp / "agents" / "flow-planner-adhd.md"
        agent.write_text(agent.read_text(encoding="utf-8").replace("tools: Read, Agent", "tools: Read"), encoding="utf-8")
        code, out, _ = self.s3("resolve", self.dir, "--role", "planner")
        self.assertEqual(code, 2)
        self.assertIn("no Agent tool", out)

    def test_depth_limit_one_blocks_adhd(self):
        self.ready(facts={"decision_points": [self.TWO]})
        old = os.environ.get("CLAUDE_CODE_MAX_SUBAGENT_SPAWN_DEPTH")
        os.environ["CLAUDE_CODE_MAX_SUBAGENT_SPAWN_DEPTH"] = "1"
        try:
            code, out, _ = self.s3("resolve", self.dir, "--role", "planner")
        finally:
            os.environ.pop("CLAUDE_CODE_MAX_SUBAGENT_SPAWN_DEPTH") if old is None else os.environ.update(CLAUDE_CODE_MAX_SUBAGENT_SPAWN_DEPTH=old)
        self.assertEqual(code, 2)
        self.assertIn("forbids a subagent from spawning", out)

    def test_nested_capability_is_static_evidence_only(self):
        r = cfcaps.nested_agents_possible(self.tmp / "agents", "flow-planner-adhd", env={})
        self.assertTrue(r["ok"])
        self.assertFalse(r["runtime_verified"])

    def test_triggered_task_cannot_complete_without_adhd_result(self):
        self.start()
        self.assertEqual(self.classify()[0], 0)
        self.adhd_facts(decision_points=[self.TWO])
        self.assertEqual(self.s3("preflight", self.dir)[0], 0)
        self.assertEqual(self.s3("resolve", self.dir, "--role", "planner")[0], 0)
        nonce = self._rest(planner="ran")
        self.verdict_file(1, nonce=nonce)
        code, _, err = self.end_verified()
        self.assertEqual(code, 2)
        self.assertIn("adhd-result.json lacks", err)
        # made after the Verifier ran, the ADHD result cannot rescue this attempt (plan task 2.4)
        jdump(self.dir / "adhd-result.json", {"candidates": ["queue", "cron"], "selected": "queue", "rationale": "x",
                                              "parallel_evidence": ["agent-1", "agent-2"]})
        code, _, err = self.end_verified()
        self.assertEqual(code, 2)
        self.assertIn("adhd-result.json was created after the Verifier was dispatched", err)

    def test_triggered_task_completes_with_an_adhd_result_made_before_the_worker(self):
        self.start()
        self.assertEqual(self.classify()[0], 0)
        self.adhd_facts(decision_points=[self.TWO])
        jdump(self.dir / "adhd-result.json", {"candidates": ["queue", "cron"], "selected": "queue", "rationale": "x",
                                              "parallel_evidence": ["agent-1", "agent-2"]})
        self.assertEqual(self.s3("preflight", self.dir)[0], 0)
        self.assertEqual(self.s3("resolve", self.dir, "--role", "planner")[0], 0)
        self.verdict_file(1, nonce=self._rest(planner="ran"))
        self.assertEqual(self.end_verified()[0], 0)

    def _rest(self, planner):
        jdump(self.dir / "draft.json", self.draft(ti.CRITERIA))
        self.assertEqual(run("packet", self.dir / "draft.json", "--task-id", "T1", "--dir", self.dir, "--planner", planner)[0], 0)
        self.assertEqual(self.s3("resolve", self.dir, "--role", "worker")[0], 0)
        self.report(1)
        run("model-evidence", self.dir, "--role", "worker", "--attempt", 1, "--effective", "unverified")
        run("check", self.dir)
        self.mutate()
        self.assertEqual(self.s3("resolve", self.dir, "--role", "verifier")[0], 0)
        ti.host_model(self.dir, "verifier", 1)
        return json.loads(run("dispatch", self.dir)[1])["nonce"]


class BundleTests(CapCase):
    def resolve(self, role, files=("a.py",)):
        self.ready(files)
        self.packet_only()
        code, out, err = self.s3("resolve", self.dir, "--role", role)
        return code, jload(self.dir / f"bundle-{role}-a1.json")

    def test_backend_worker_gets_baseline_bundle_and_agent(self):
        code, b = self.resolve("worker")
        self.assertEqual((code, b["agent"], b["preload_manifest"], b["blocked"]), (0, "flow-worker", ["m-base"], False))

    def test_frontend_bundle_activates_frontend_skills_and_agent(self):
        self.criteria = self.PAGE
        code, b = self.resolve("worker", ("site/index.html",))
        self.assertEqual((code, b["agent"], b["preload_manifest"]), (0, "flow-worker-frontend", ["m-base", "m-front"]))

    def test_fullstack_is_the_union_of_backend_and_frontend(self):
        code, b = self.resolve("worker", ("site/index.html", "api/server.py"))
        self.assertEqual(b["categories"], ["fullstack"])
        self.assertEqual((b["agent"], b["preload_manifest"]), ("flow-worker-fullstack", ["m-base", "m-front"]))

    def test_resolve_picks_the_keyword_variant_agent_and_completion_expects_it(self):
        path = self.tmp / "skills" / "m-tw" / "SKILL.md"
        path.parent.mkdir(parents=True)
        path.write_text("---\nname: m-tw\ndescription: t\n---\nbody\n", encoding="utf-8")
        self.reg_edit(lambda r: r["capabilities"].append({
            "id": "m-tw", "name": "m-tw", "type": "methodology", "kind": "skill", "mandatory": True, "status": "resolved",
            "roles": ["worker"], "categories": ["backend"], "trigger": {"keywords": "tailwind"}, "variant": "tailwind",
            "location": {"kind": "file", "path": str(path), "name": "m-tw"}, "preload_name": "m-tw", "pinned_sha256": pin_sha(path), "limitations": "t",
            "observation": "unknown: test fixture", "application": "unknown: test fixture"}))
        (self.tmp / "agents" / "flow-worker-tailwind.md").write_text(
            "---\nname: flow-worker-tailwind\ntools: Read\nskills:\n  - m-base\n  - m-tw\n---\nbody\n", encoding="utf-8")
        self.criteria = [{"id": "AC1", "text": "script output uses tailwind class names", "command": PY + " -c \"pass\""}]
        code, b = self.resolve("worker")
        self.assertEqual((code, b["agent"], b["preload_manifest"]), (0, "flow-worker-tailwind", ["m-base", "m-tw"]))
        (self.tmp / "agents" / "flow-worker-tailwind.md").unlink()
        self.assertEqual(self.s3("resolve", self.dir, "--role", "worker")[0], 2)  # no variant agent, no dispatch

    def test_every_capability_state_is_recorded_and_load_is_never_claimed(self):
        _, b = self.resolve("worker")
        for c in b["capabilities"]:
            self.assertEqual((c["evidence"]["available"], c["evidence"]["resolved"], c["evidence"]["configured"]), (True, True, True))
            self.assertEqual((c["evidence"]["loaded"], c["evidence"]["applied"], c["evidence"]["verified"]), ("unverified",) * 3)
            self.assertEqual(c["evidence"]["status"], "configured_resolved_runtime_load_unverified")

    def test_worker_report_cannot_claim_skills_were_loaded(self):
        self.packet_only()
        for key in ("skills_loaded", "loaded_skills", "capabilities_loaded"):
            self.report(1, **{key: ["m-base"]})
            self.assertIn(f"Worker may not self-evaluate ({key})", " ".join(cf.check_report(jload(self.dir / "packet-a1.json"),
                                                                                           jload(self.dir / "report-a1.json"))))

    def test_documentation_bundle_excludes_implementation_skills_and_blocks_on_unresolved_source(self):
        self.criteria = self.DOC
        self.ready(("README.md",))
        self.packet_only()
        code, out, _ = self.s3("resolve", self.dir, "--role", "worker")
        b = jload(self.dir / "bundle-worker-a1.json")
        self.assertEqual((code, b["agent"]), (2, "flow-worker-documentation"))
        self.assertNotIn("m-base", [c["id"] for c in b["capabilities"]])
        self.assertIn("m-missing: unresolved", b["blocked_by"][0])
        verifier = self.s3("resolve", self.dir, "--role", "verifier")
        self.assertEqual(verifier[0], 0)  # an unresolved Worker source blocks the Worker, not the Verifier

    def test_unresolved_mandatory_source_blocks_dispatch_and_next_surfaces_it(self):
        self.criteria = self.DOC
        self.ready(("README.md",))
        self.packet_only()
        self.assertEqual(self.s3("resolve", self.dir, "--role", "worker")[0], 2)
        a = cf.next_action(self.dir)
        self.assertEqual((a["action"], a["role"]), ("blocked_capability", "worker"))
        self.assertIn("m-missing", " ".join(a["errors"]))

    def test_missing_skill_file(self):
        self.ready()
        self.packet_only()
        (self.tmp / "skills" / "m-base" / "SKILL.md").unlink()
        self.assertIn("SKILL.md not found", " ".join(self.blocked("worker")))

    def blocked(self, role):
        self.assertEqual(self.s3("resolve", self.dir, "--role", role)[0], 2)
        return jload(self.dir / f"bundle-{role}-a1.json")["blocked_by"]

    def test_malformed_skill_and_missing_frontmatter(self):
        self.ready()
        self.packet_only()
        path = self.tmp / "skills" / "m-base" / "SKILL.md"
        for text, needle in (("no frontmatter at all\n", "no frontmatter block"),
                             ("---\nname: other\ndescription: x\n---\nbody\n", "frontmatter name 'other'"),
                             ("---\nname: m-base\ndisable-model-invocation: true\n---\nbody\n", "cannot be preloaded")):
            path.write_text(text, encoding="utf-8")
            self.assertIn(needle, " ".join(self.blocked("worker")))

    def test_drifted_skill_content_blocks_until_deliberately_repinned(self):
        self.ready()
        self.packet_only()
        path = self.tmp / "skills" / "m-base" / "SKILL.md"
        path.write_text(path.read_text(encoding="utf-8") + "extra instruction\n", encoding="utf-8")
        self.assertIn("changed since it was pinned", " ".join(self.blocked("worker")))

    def test_unpinned_skill_blocks(self):
        self.ready()
        self.packet_only()
        self.reg_edit(lambda r: [c.update(pinned_sha256=None) for c in r["capabilities"] if c["id"] == "m-base"])
        self.assertIn("no pinned_sha256 for m-base", " ".join(self.blocked("worker")))

    def test_wrong_path_and_listed_but_unavailable(self):
        self.ready()
        self.packet_only()
        self.reg_edit(lambda r: [c["location"].update(path=str(self.tmp / "nowhere" / "SKILL.md")) for c in r["capabilities"] if c["id"] == "m-base"])
        self.assertIn("not found", " ".join(self.blocked("worker")))

    def test_disabled_plugin_skill_blocks(self):
        self.ready()
        self.packet_only()
        home = self.tmp
        src = self.tmp / "skills" / "m-base" / "SKILL.md"
        plugin_root = self.tmp / "cache" / "p"
        (plugin_root / "skills" / "m-base").mkdir(parents=True)
        (plugin_root / "skills" / "m-base" / "SKILL.md").write_text(src.read_text(encoding="utf-8"), encoding="utf-8")
        (home / "plugins").mkdir(exist_ok=True)
        jdump(home / "plugins" / "installed_plugins.json", {"plugins": {"p@m": [{"installPath": str(plugin_root)}]}})
        self.reg_edit(lambda r: [c.update(location={"kind": "plugin_skill", "plugin": "p@m", "skill": "m-base"}) for c in r["capabilities"] if c["id"] == "m-base"])
        self.assertEqual(self.s3("resolve", self.dir, "--role", "worker")[0], 2)  # the registry changed, so the old preflight is stale
        self.assertEqual(self.s3("preflight", self.dir)[0], 0)
        self.assertEqual(self.s3("resolve", self.dir, "--role", "worker")[0], 0)  # enabled by default
        jdump(home / "settings.json", {"enabledPlugins": {"p@m": False}})
        self.assertIn("is disabled", " ".join(self.blocked("worker")))

    def test_incorrect_preload_manifest_blocks(self):
        self.ready()
        self.packet_only()
        agent = self.tmp / "agents" / "flow-worker.md"
        agent.write_text(agent.read_text(encoding="utf-8").replace("  - m-base\n", ""), encoding="utf-8")
        self.assertIn("preload manifest [] != required bundle ['m-base']", " ".join(self.blocked("worker")))

    def test_extra_unrequired_skill_in_the_manifest_also_blocks(self):
        self.ready()
        self.packet_only()
        agent = self.tmp / "agents" / "flow-worker.md"
        agent.write_text(agent.read_text(encoding="utf-8").replace("  - m-base\n", "  - m-base\n  - m-front\n"), encoding="utf-8")
        self.assertIn("preload manifest", " ".join(self.blocked("worker")))

    def test_more_than_32_skills_is_flagged(self):
        reg = cfcaps.load_registry(self.reg)
        bundle = cfcaps.required_bundle(reg, "worker", ["backend"])
        agent = self.tmp / "agents" / "flow-worker.md"
        names = "\n".join(f"  - s{i}" for i in range(33))
        agent.write_text(f"---\nname: flow-worker\nskills:\n{names}\n---\nx\n", encoding="utf-8")
        self.assertTrue(any("first 32" in e for e in cfcaps.check_agent_file(self.tmp / "agents", "flow-worker", bundle)))

    def test_planner_skipped_still_requires_worker_and_verifier_bundles(self):
        nonce = self.to_verifier(ti.CRITERIA, planner="skipped")
        self.assertTrue(jload(self.dir / "planner-gate.json")["skipped"])
        self.verdict_file(1, nonce=nonce)
        self.assertEqual(self.end_verified()[0], 0)
        for role in ("worker", "verifier"):
            f = self.dir / f"bundle-{role}-a1.json"
            keep = f.read_bytes()  # bytes: the dispatch record pins its sha256, and write_text would add \r on Windows
            f.unlink()
            code, _, err = self.end_verified()
            self.assertEqual(code, 2)
            self.assertIn(f"no bundle-{role}-a1.json", err)
            f.write_bytes(keep)
            b = jload(f)
            jdump(f, dict(b, blocked=True))
            self.assertEqual(self.end_verified()[0], 2)
            f.write_bytes(keep)
        self.assertEqual(self.end_verified()[0], 0)

    def test_planner_skip_is_refused_unless_the_size_gate_holds(self):
        self.ready()
        d = self.draft()
        d["files"] = ["a.py", "b.py", "c.py", "d.py"]
        jdump(self.dir / "draft.json", d)
        code, _, err = run("packet", self.dir / "draft.json", "--task-id", "T1", "--dir", self.dir, "--planner", "skipped")
        self.assertEqual(code, 2)
        self.assertIn("at most 3 files", err)
        self.assertFalse((self.dir / "planner-gate.json").exists())
        d["files"] = ["a.py"]
        jdump(self.dir / "draft.json", d)
        self.assertEqual(run("packet", self.dir / "draft.json", "--task-id", "T1", "--dir", self.dir, "--planner", "skipped")[0], 0)

    def test_planner_skip_is_refused_for_prose_criteria(self):
        d = self.tmp / "P"
        cfile = self.tmp / "prose.json"
        jdump(cfile, ti.PROSE)
        run("start", "P", "--runs", self.log, "--criteria", cfile)
        jdump(d / "draft.json", self.draft(ti.PROSE))
        code, _, err = run("packet", d / "draft.json", "--task-id", "P", "--dir", d, "--planner", "skipped")
        self.assertEqual(code, 2)
        self.assertIn("every criterion has a command", err)

    def test_ran_planner_requires_its_own_bundle(self):
        nonce = self.to_verifier(ti.CRITERIA, planner="ran")
        self.verdict_file(1, nonce=nonce)
        (self.dir / "bundle-planner.json").unlink()
        self.assertIn("planner gate evidence", self.end_verified()[2])

    def test_verifier_bundle_requirements_and_rendered_evidence(self):
        self.reg_edit(lambda r: r["capabilities"].append({
            "id": "m-browser", "name": "m-browser", "type": "methodology", "kind": "requirement", "mandatory": True, "status": "resolved",
            "roles": ["verifier"], "categories": ["backend"], "requirement": "rendered_evidence", "limitations": "test",
            "observation": "unknown: test fixture", "application": "unknown: test fixture"}))
        nonce = self.to_verifier()
        self.verdict_file(1, nonce=nonce)
        self.assertIn("rendered_evidence", self.end_verified()[2])
        v = jload(self.dir / "verdict-a1.json")
        v["rendered_evidence"] = ["opened /, saw the heading, console clean"]
        jdump(self.dir / "verdict-a1.json", v)
        self.assertEqual(self.end_verified()[0], 0)

    def test_stale_bundle_for_another_registry_is_rejected(self):
        nonce = self.to_verifier()
        self.verdict_file(1, nonce=nonce)
        self.reg_edit(lambda r: r.setdefault("note", "edited after the bundles were resolved"))
        code, _, err = self.end_verified()
        self.assertEqual(code, 2)
        self.assertIn("stale", err + " ")


class InfrastructureTests(CapCase):
    def test_failed_probe_blocks_preflight_and_every_later_dispatch(self):
        self.reg_edit(lambda r: r["capabilities"][0]["probes"][0].update(argv=[sys.executable, "-c", "import sys; sys.exit(1)"]))
        self.classify()
        code, out, _ = self.s3("preflight", self.dir)
        self.assertEqual(code, 2)
        self.assertIn("infra: up", out)
        self.adhd_facts(known_root_cause=True)
        self.packet_only()
        self.assertEqual(self.s3("resolve", self.dir, "--role", "worker")[0], 2)
        self.assertIn("preflight did not pass", " ".join(jload(self.dir / "bundle-worker-a1.json")["blocked_by"]))

    def test_unexpected_probe_output_fails(self):
        self.reg_edit(lambda r: r["capabilities"][0]["probes"][0].update(expect="^nope"))
        self.classify()
        self.assertEqual(self.s3("preflight", self.dir)[0], 2)

    def test_optional_probe_failure_is_reported_but_does_not_block(self):
        self.reg_edit(lambda r: r["capabilities"][0]["probes"].append(
            {"name": "optional", "kind": "command", "argv": [sys.executable, "-c", "import sys; sys.exit(1)"], "required": False}))
        self.classify()
        self.assertEqual(self.s3("preflight", self.dir)[0], 0)
        rows = jload(self.dir / "preflight.json")["results"][0]["probes"]
        self.assertEqual([(r["name"], r["ok"]) for r in rows], [("up", True), ("optional", False)])

    def test_unknown_probe_kind_and_crashing_probe_fail_closed(self):
        self.assertFalse(cfcaps.probe({"kind": "telepathy"}, {})["ok"])
        self.assertFalse(cfcaps.probe({"kind": "command", "argv": ["definitely-not-a-program-xyz"]}, {})["ok"])

    def test_applicability_is_a_recorded_rule(self):
        self.criteria = self.DOC
        self.reg_edit(lambda r: r["capabilities"][0].update(categories=["backend"]))
        self.assertEqual(self.classify(["README.md"])[0], 0)
        self.s3("preflight", self.dir)
        row = jload(self.dir / "preflight.json")["results"][0]
        self.assertFalse(row["applicable"])
        self.assertIn("registry rule", row["reason"])

    def test_preflight_requires_a_classification(self):
        with self.assertRaises(ValueError):
            cf.preflight_run(self.dir, self.reg)

    def test_stale_preflight_after_classification_grows_blocks_resolve(self):
        self.ready()
        self.packet_only()
        run("classify", self.dir, "--files", "site/index.html")
        code, out, _ = self.s3("resolve", self.dir, "--role", "worker")
        self.assertEqual(code, 2)
        self.assertIn("preflight.json is stale", out)

    MCP = "headroom: headroom mcp serve - ✔ Connected\nplugin:codebase-memory:codebase-memory-mcp: npx x - ✔ Connected\nbroken: y - ✗ Failed to connect\nfirecrawl: z - ! Needs authentication\n"

    def test_mcp_connected_versus_configured_but_disconnected(self):
        ctx = {"mcp_list": self.MCP}
        self.assertTrue(cfcaps.probe({"kind": "mcp_server", "server": "headroom"}, ctx)["ok"])
        self.assertFalse(cfcaps.probe({"kind": "mcp_server", "server": "broken"}, ctx)["ok"])
        self.assertFalse(cfcaps.probe({"kind": "mcp_server", "server": "firecrawl"}, ctx)["ok"])
        self.assertFalse(cfcaps.probe({"kind": "mcp_server", "server": "absent"}, ctx)["ok"])

    def test_headroom_proxy_inactive_is_visible_not_silent(self):
        r = cfcaps.probe({"name": "proxy", "kind": "http", "url": "http://127.0.0.1:9/health", "timeout": 1, "required": False}, {})
        self.assertEqual((r["ok"], r["required"]), (False, False))
        self.assertIn("unreachable", r["detail"])

    def test_http_probe_against_a_real_local_server(self):
        import http.server
        import threading

        class H(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200)
                self.end_headers()

            def log_message(self, *a):
                pass
        srv = http.server.HTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.shutdown)
        self.assertTrue(cfcaps.probe({"kind": "http", "url": f"http://127.0.0.1:{srv.server_port}/health"}, {})["ok"])


class MemoryProbeTests(unittest.TestCase):
    """index_status shape handling; the bracketing protocol itself is tested in test_flow_single_lane (M-07..M-12)."""
    ROOT = str(Path(__file__).resolve().parent)

    def test_real_index_status_shape_with_nested_watch_timestamp_and_utc(self):
        import time as _t
        now = _t.time()
        future = _t.strftime("%Y-%m-%dT%H:%M:%SZ", _t.gmtime(now + 5))
        st = {"project": "p", "status": "ready", "root_path": self.ROOT.replace(chr(92), "/"), "indexed_at": "2000-01-01T00:00:00Z",
              "watch": {"watched": True, "last_scan_at": future}}
        self.assertEqual(cfcaps.index_errors(st, self.ROOT, now), [])  # the nested scan time, in UTC, is what counts
        st["watch"]["last_scan_at"] = "2000-01-01T00:00:00Z"
        self.assertIn("predates the state captured at begin", " ".join(cfcaps.index_errors(st, self.ROOT, now)))

    def test_not_ready_unparseable_or_not_an_object(self):
        import time as _t
        self.assertIn("not ready", " ".join(cfcaps.index_errors({"status": "indexing", "root_path": self.ROOT,
                                                                 "last_scan_at": "2999-01-01T00:00:00Z"}, self.ROOT, _t.time())))
        self.assertIn("unparseable", " ".join(cfcaps.index_errors({"status": "ready", "root_path": self.ROOT}, self.ROOT, _t.time())))
        self.assertEqual(cfcaps.index_errors(["x"], self.ROOT, _t.time()), ["index_status is not a JSON object"])

    def test_probe_without_a_decision_fails_with_the_protocol(self):
        import tempfile
        with tempfile.TemporaryDirectory() as t:
            r = cfcaps.probe({"kind": "index_state", "point": "lead"}, {"run_dir": t})
            self.assertFalse(r["ok"])
            self.assertIn("cf.py index RUNDIR begin --point lead", r["detail"])


class ModelEvidenceTests(CapCase):
    def test_match_mismatch_and_unverified_are_distinct(self):
        self.to_verifier()
        tier = jload(self.dir / "packet-a1.json")["worker"]["model"]
        for eff, status in (("unverified", "unverified"), (tier, "match"), ("opus" if tier == "sonnet" else "sonnet", "mismatch")):
            code, out, _ = run("model-evidence", self.dir, "--role", "worker", "--attempt", 1, "--effective", eff, "--source", "transcript:x")
            self.assertEqual((json.loads(out)["status"], code), (status, 2 if status == "mismatch" else 0))

    def test_mismatch_invalidates_the_dispatch_and_blocks_completion(self):
        nonce = self.to_verifier()
        self.verdict_file(1, nonce=nonce)
        run("model-evidence", self.dir, "--role", "verifier", "--attempt", 1, "--effective", "haiku")
        code, _, err = self.end_verified()
        self.assertEqual(code, 2)
        self.assertIn("verifier ran on a different model than intended", err)

    def test_absent_evidence_blocks_but_unverified_is_allowed_and_reported(self):
        nonce = self.to_verifier()
        self.verdict_file(1, nonce=nonce)
        (self.dir / "model-worker-a1.json").unlink()
        self.assertIn("no model-worker-a1.json", self.end_verified()[2])
        run("model-evidence", self.dir, "--role", "worker", "--attempt", 1, "--effective", "unverified")
        self.assertEqual(self.end_verified()[0], 0)
        self.assertEqual(jload(self.dir / "model-worker-a1.json")["status"], "unverified")

    def test_router_fields_are_recorded_beside_the_effective_model(self):
        self.to_verifier()
        rec = json.loads(run("model-evidence", self.dir, "--role", "worker", "--attempt", 1, "--effective", "sonnet")[1])
        self.assertEqual((rec["router_route"], rec["floor_route"]), ("simple_change", "simple_change"))


class RouterTests(unittest.TestCase):
    """The deterministic tag table that replaced the Aurelio semantic router (Step 4)."""
    LEGACY = json.loads((ROOT / "reports/single-lane-trust-upgrade/router-equivalence-before.json").read_text(encoding="utf-8"))

    def test_every_legacy_tag_keeps_its_route_and_worker_tier(self):  # R-05
        tiers = {r["name"]: r["metadata"] for r in json.loads((ROOT / "plugins/councilflow/skills/flow/routes.json").read_text(encoding="utf-8"))["routes"]}
        self.assertEqual(len(self.LEGACY), 19)  # rows: [tag, intended route, semantic-router route, confidence]
        for tag, intended, routed, _ in self.LEGACY:
            self.assertEqual(intended, routed)  # the recorded semantic-router behaviour being preserved
            r = cf.route(tag)
            self.assertEqual((r["engine"], r["route"]), ("deterministic", intended), tag)
            self.assertEqual(r["worker_floor"], {"model": tiers[intended]["worker_model"], "effort": tiers[intended]["worker_effort"]})

    def test_no_model_or_network_in_the_mapping_path(self):  # R-06
        from unittest import mock
        with mock.patch.dict(sys.modules, {"semantic_router": None, "fastembed": None}), \
                mock.patch("socket.socket", side_effect=AssertionError("network used")):
            self.assertEqual(cf.route("data migration")["route"], "high_risk")
        for f in ("cf.py", "cfcaps.py"):
            text = (ROOT / "plugins/councilflow/skills/flow/scripts" / f).read_text(encoding="utf-8")
            self.assertNotIn("semantic_router", text)
            self.assertNotIn("fastembed", text)

    def test_off_vocabulary_or_empty_tags_are_errors_not_guesses(self):
        for tags in ("qwerty zzz plugh", "", "small bug fix | make tea"):
            with self.assertRaisesRegex(ValueError, "not in the vocabulary"):
                cf.route(tags)

    def test_tags_are_normalized_and_the_highest_tag_wins(self):
        r = cf.route("  Small   BUG fix | Data Migration ")
        self.assertEqual((r["tags"], r["route"], r["floor_route"]), (["small bug fix", "data migration"], "high_risk", "high_risk"))

    def test_sensitive_migration_labeled_typo_keeps_the_high_floor(self):  # R-01
        r = cf.route("typo or rename", writes=["db/migrations/0002_rename.py"])
        self.assertEqual((r["route"], r["floor_route"], r["worker_floor"]), ("simple_change", "high_risk", {"model": "opus", "effort": "medium"}))
        self.assertEqual(cf.route("typo or rename", writes=["db\\migrations\\0002.py"])["floor_route"], "high_risk")

    def test_every_sensitive_path_raises_or_preserves_the_floor(self):
        rules = json.loads((ROOT / "plugins/councilflow/skills/flow/routes.json").read_text(encoding="utf-8"))["risk_rules"]
        for path in ("schema.sql", "src/auth/session.py", "app/security.py", "config/secrets.yaml", ".env", ".github/workflows/ci.yml"):
            for tag in ("small bug fix", "difficult algorithm"):
                r = cf.route(tag, writes=[path])
                self.assertGreaterEqual(cf.TIER_RANK[tuple(r["worker_floor"].values())], cf.TIER_RANK[("opus", "medium")], (path, tag))
        self.assertTrue(rules)

    def test_criteria_keywords_raise_the_floor(self):
        r = cf.route("docs update", criteria=[{"id": "A", "text": "no race condition when two writers save"}])
        self.assertEqual(r["floor_route"], "high_risk")
        self.assertEqual(cf.route("docs update", criteria=[{"id": "A", "text": "readme mentions the flag"}])["floor_route"], "simple_change")

    def test_owner_rules_can_only_add(self):
        import tempfile
        with tempfile.TemporaryDirectory() as t:
            (Path(t) / ".councilflow").mkdir()
            rules = Path(t) / ".councilflow/risk.json"
            jdump(rules, {"risk_rules": [{"route": "hard_reasoning", "paths": ["billing/*"]}]})
            r = cf.route("small bug fix", writes=["billing/charge.py"], cwd=t)
            self.assertEqual((r["floor_route"], r["owner_risk_sha256"]), ("hard_reasoning", sha(rules)))
            jdump(rules, {"risk_rules": [{"route": "simple_change", "paths": ["*migration*"]}]})  # cannot lower the plugin rule
            self.assertEqual(cf.route("small bug fix", writes=["db/migration.py"], cwd=t)["floor_route"], "high_risk")
            jdump(rules, {"risk_rules": [{"route": "nonsense", "paths": ["x"]}]})
            with self.assertRaisesRegex(ValueError, "risk rule 0"):
                cf.route("small bug fix", cwd=t)

    def test_invalid_configuration_fails_closed(self):
        import tempfile
        with tempfile.TemporaryDirectory() as t:
            bad = Path(t) / "routes.json"
            bad.write_text("{not json", encoding="utf-8")
            with self.assertRaises(ValueError):
                cf.route("small bug fix", config_path=bad)

    def test_the_cli_routes_and_rejects_unknown_tags(self):
        code, out, _ = run("route", "small", "bug", "fix")
        self.assertEqual((code, json.loads(out)["route"]), (0, "simple_change"))
        self.assertNotEqual(run("route", "make", "tea")[0], 0)


class RiskFloorTests(CapCase):
    def test_planner_cannot_lower_the_floor(self):  # R-02
        self.start()
        jdump(self.dir / "draft.json", dict(self.draft(), route_tags="typo or rename", writes=["db/migrations/0002.py"],
                                            worker={"model": "sonnet", "effort": "medium", "reason": "tiny", "override_reason": "trust me"}))
        code, out, err = run("packet", self.dir / "draft.json", "--task-id", "T1", "--dir", self.dir)
        self.assertEqual(code, 0, err)
        info = json.loads(out)
        self.assertEqual((info["worker"], info["raised_to_floor"]), ({"model": "opus", "effort": "medium"}, True))
        packet = jload(self.dir / "packet-a1.json")
        packet["worker"].update(model="sonnet", effort="medium")
        packet["route"]["worker_floor"] = {"model": "sonnet", "effort": "medium"}  # an edited route field is never trusted
        self.assertTrue(any("below the risk floor" in e for e in cf.check_packet(packet)))

    def test_a_new_sensitive_write_recomputes_the_floor_before_the_next_attempt(self):  # R-04
        self.assertEqual(self.packet()[0], 0)
        packet = jload(self.dir / "packet-a1.json")
        self.assertEqual(cf.check_packet(packet), [])
        packet.update(attempt=2, writes=packet["writes"] + ["migrations/0003.py"])
        self.assertTrue(any("below the risk floor opus/medium" in e for e in cf.check_packet(packet)))
        packet["worker"].update(model="opus", effort="medium")
        self.assertEqual(cf.check_packet(packet), [])

    def test_completion_evidence_names_the_route_and_floor(self):
        nonce = self.to_verifier()
        self.verdict_file(1, nonce=nonce)
        self.assertEqual(self.end_verified()[0], 0)
        ev = json.loads(self.log.read_text(encoding="utf-8").splitlines()[-1])["evidence"]
        self.assertEqual(ev["route"], {"engine": "deterministic", "route": "simple_change", "floor_route": "simple_change"})


class HostEvidenceTests(CapCase):
    """Claude Code's own debug log is the only host-side proof that a skill was preloaded and which model ran."""
    LOG = (ROOT / "tests/fixtures/claude-debug-subagent-excerpt.log").read_text(encoding="utf-8")

    def test_real_log_excerpt_parses_into_agent_skills_and_model(self):
        runs = cfcaps.parse_host_log(self.LOG)
        self.assertEqual(len(runs), 1)
        self.assertEqual(runs[0]["agent"], "councilflow:flow-worker")
        self.assertEqual(sorted(runs[0]["skills"]), ["andrej-karpathy-skills:karpathy-guidelines", "antislop:antislop",
                                                      "antislop:antislop-code", "ponytail:ponytail"])
        self.assertEqual(runs[0]["model"], "claude-sonnet-5-5")

    def test_two_dispatches_are_separate_runs_in_order(self):
        second = self.LOG.replace("claude-sonnet-5-5", "claude-opus-5-5").replace("Preloaded skill 'ponytail:ponytail'", "Preloaded skill 'other'")
        runs = cfcaps.parse_host_log(self.LOG + "2026-12-01T07:09:00.000Z [DEBUG] unrelated line" + chr(10) + second)
        self.assertEqual([r["model"] for r in runs], ["claude-sonnet-5-5", "claude-opus-5-5"])
        self.assertIn("other", runs[1]["skills"])

    def test_later_turns_of_one_subagent_are_not_new_dispatches(self):
        req = [l for l in self.LOG.splitlines() if "API REQUEST" in l][0]
        done = "2026-12-01T07:14:07.036Z [INFO] [Stall] agent_completion agentId=aa47fa53fbc23c000 agentType=councilflow:flow-worker exitPath=completed"
        runs = cfcaps.parse_host_log(self.LOG + req + chr(10) + req + chr(10) + done + chr(10))
        self.assertEqual(len(runs), 1)
        self.assertEqual((runs[0]["requests"], runs[0]["agent_id"]), (3, "aa47fa53fbc23c000"))

    def test_the_same_worker_agent_on_two_attempts_blocks_completion(self):
        nonce = self.to_verifier()
        self.verdict_file(1, nonce=nonce)
        packet, verdict = jload(self.dir / "packet-a1.json"), jload(self.dir / "verdict-a1.json")
        for n in (1, 2):
            jdump(self.dir / f"host-evidence-worker-a{n}.json", {"agent_id": "same"})
        self.assertIn("fresh Worker", " ".join(cf.stage3_errors(self.dir, 1, packet, verdict, self.reg)))
        jdump(self.dir / "host-evidence-worker-a2.json", {"agent_id": "other"})
        self.assertEqual(cf.stage3_errors(self.dir, 1, packet, verdict, self.reg), [])

    def bundle_for(self, agent, manifest):
        self.start()
        jdump(self.dir / "bundle-worker-a1.json", {"task_id": "T1", "role": "worker", "attempt": 1, "agent": agent, "preload_manifest": manifest,
                                                   "capabilities": [{"id": m, "kind": "skill", "preload_name": m, "evidence": {"loaded": "unverified"}} for m in manifest]})
        jdump(self.dir / "packet-a1.json", dict(ti.CRITERIA and {"task_id": "T1", "attempt": 1, "worker": {"model": "sonnet", "effort": "medium"}}))

    def test_matching_preload_marks_loaded_by_host_and_records_the_effective_model(self):
        self.bundle_for("flow-worker", sorted(["andrej-karpathy-skills:karpathy-guidelines", "antislop:antislop", "antislop:antislop-code", "ponytail:ponytail"]))
        log = self.tmp / "debug.log"
        log.write_text(self.LOG, encoding="utf-8")
        code, out, _ = run("host-evidence", self.dir, "--role", "worker", "--attempt", 1, "--debug-log", log)
        self.assertEqual(code, 0, out)
        b = jload(self.dir / "bundle-worker-a1.json")
        self.assertEqual({c["evidence"]["loaded"] for c in b["capabilities"]}, {"observed_in_host_debug_log"})
        m = jload(self.dir / "model-worker-a1.json")
        self.assertEqual((m["effective"], m["intended"], m["status"]), ("claude-sonnet-5-5", "sonnet", "match"))  # alias `sonnet` is satisfied by the full id

    def test_a_skill_the_host_did_not_preload_is_reported_missing(self):
        self.bundle_for("flow-worker", ["andrej-karpathy-skills:karpathy-guidelines", "never-preloaded"])
        log = self.tmp / "debug.log"
        log.write_text(self.LOG, encoding="utf-8")
        code, out, _ = run("host-evidence", self.dir, "--role", "worker", "--attempt", 1, "--debug-log", log)
        rec = jload(self.dir / "host-evidence-worker-a1.json")
        self.assertEqual((code, rec["missing"], rec["preload_ok"]), (2, ["never-preloaded"], False))
        self.assertEqual(sorted(rec["unexpected"]), ["antislop:antislop", "antislop:antislop-code", "ponytail:ponytail"])
        loaded = {c["id"]: c["evidence"]["loaded"] for c in jload(self.dir / "bundle-worker-a1.json")["capabilities"]}
        self.assertEqual(loaded["never-preloaded"], "not_observed")

    def test_a_later_attempt_never_inherits_an_earlier_dispatch(self):
        """F7: attempt 1 has preload evidence, attempt 2 has no dispatch in the log; attempt 2 must stay unknown."""
        manifest = sorted(["andrej-karpathy-skills:karpathy-guidelines", "antislop:antislop", "antislop:antislop-code", "ponytail:ponytail"])
        self.bundle_for("flow-worker", manifest)
        b = jload(self.dir / "bundle-worker-a1.json")
        jdump(self.dir / "bundle-worker-a2.json", {**b, "attempt": 2})
        jdump(self.dir / "packet-a2.json", {**jload(self.dir / "packet-a1.json"), "attempt": 2})
        log = self.tmp / "debug.log"
        log.write_text(self.LOG, encoding="utf-8")
        self.assertEqual(run("host-evidence", self.dir, "--role", "worker", "--attempt", 1, "--debug-log", log)[0], 0)
        for extra in ((), ("--occurrence", 1)):
            code, _, err = run("host-evidence", self.dir, "--role", "worker", "--attempt", 2, "--debug-log", log, *extra)
            self.assertEqual(code, 2, extra)
            self.assertIn("host-evidence-worker-a1.json", err)
        self.assertFalse((self.dir / "host-evidence-worker-a2.json").exists())
        # a second dispatch in the log is attempt 2's own evidence, and recording attempt 1 again stays idempotent
        log.write_text(self.LOG + self.LOG.replace("claude-sonnet-5-5", "claude-opus-5-5"), encoding="utf-8")
        self.assertEqual(run("host-evidence", self.dir, "--role", "worker", "--attempt", 2, "--debug-log", log)[0], 0)
        rec = jload(self.dir / "host-evidence-worker-a2.json")
        self.assertEqual((rec["occurrence"], rec["effective_model"]), (2, "claude-opus-5-5"))
        code, _, err = run("host-evidence", self.dir, "--role", "worker", "--attempt", 1, "--debug-log", log, "--occurrence", 1)
        self.assertEqual(code, 0, err)

    def test_r5_a_dispatch_is_keyed_by_its_log_line_and_two_free_dispatches_need_an_occurrence(self):
        """R5: the agent id appears only once a dispatch completes, so it cannot be the key; picking the last free
        dispatch would swap attempts recorded out of order."""
        for n in (1, 2):
            jdump(self.tmp / f"bundle-worker-a{n}.json", {"task_id": "T", "agent": "flow-worker", "preload_manifest": ["s"], "capabilities": []})
        one = "[Agent: councilflow:flow-worker] Preloaded skill 's'\n[API REQUEST] x source=agent:custom:councilflow:flow-worker\n"
        done = lambda i: f"agent_completion agentId={i} agentType=councilflow:flow-worker\n"
        self.assertIsNone(cf.host_evidence(self.tmp, "worker", 1, one)["agent_id"])  # recorded before it completed
        with self.assertRaisesRegex(ValueError, "already recorded"):
            cf.host_evidence(self.tmp, "worker", 2, one + done("abc"))
        (self.tmp / "host-evidence-worker-a1.json").unlink()
        log = one + done("first") + one + done("second")
        with self.assertRaisesRegex(ValueError, r"2 unrecorded dispatches .* pass --occurrence N for attempt 1"):
            cf.host_evidence(self.tmp, "worker", 1, log)
        self.assertEqual(cf.host_evidence(self.tmp, "worker", 1, log, occurrence=1)["agent_id"], "first")
        self.assertEqual(cf.host_evidence(self.tmp, "worker", 2, log)["agent_id"], "second")

    def test_f8_a_dispatch_is_matched_by_agent_id_before_log_line(self):
        for n in (1, 2):
            jdump(self.tmp / f"bundle-worker-a{n}.json", {"task_id": "T", "agent": "flow-worker", "preload_manifest": ["s"], "capabilities": []})
        one = "[Agent: councilflow:flow-worker] Preloaded skill 's'\n[API REQUEST] x source=agent:custom:councilflow:flow-worker\n"
        log = lambda i: one + f"agent_completion agentId={i} agentType=councilflow:flow-worker\n"
        first = cf.host_evidence(self.tmp, "worker", 1, log("first"))
        second = cf.host_evidence(self.tmp, "worker", 2, log("second"))  # its own new log: same line, another agent
        self.assertEqual((second["agent_id"], second["log_line"]), ("second", first["log_line"]))
        (self.tmp / "host-evidence-worker-a2.json").unlink()
        with self.assertRaisesRegex(ValueError, "already recorded"):  # attempt 1's dispatch, moved down one line
            cf.host_evidence(self.tmp, "worker", 2, "unrelated\n" + log("first"))

    def test_no_dispatch_of_that_agent_in_the_log_is_an_error_not_a_pass(self):
        self.bundle_for("flow-worker-frontend", ["x"])
        log = self.tmp / "debug.log"
        log.write_text(self.LOG, encoding="utf-8")
        code, _, err = run("host-evidence", self.dir, "--role", "worker", "--attempt", 1, "--debug-log", log)
        self.assertEqual(code, 2)
        self.assertIn("no dispatch of councilflow:flow-worker-frontend", err)


class GeneratedAgentTests(unittest.TestCase):
    def test_committed_agent_files_equal_the_registry_rendering(self):
        reg = cfcaps.load_registry()
        for name, text in cfcaps.render_all(reg).items():
            self.assertEqual((ti.ROOT / "plugins/councilflow/agents" / name).read_text(encoding="utf-8"), text, name)

    def test_every_role_category_has_an_agent_and_manifests_cover_only_resolved_skills(self):
        reg = cfcaps.load_registry()
        for role in ("worker", "verifier"):
            for cat in cfcaps.CATEGORIES:
                bundle = cfcaps.required_bundle(reg, role, [cat])
                name = cfcaps.agent_for(role, [cat])
                self.assertEqual(cfcaps.check_agent_file(ti.ROOT / "plugins/councilflow/agents", name, bundle), [], (role, cat))

    def test_keyword_skills_get_their_own_fixed_preload_variant(self):
        reg = cfcaps.load_registry()
        agents = ti.ROOT / "plugins/councilflow/agents"
        for text, want_agent, extra in (("the page uses tailwind classes", "flow-worker-frontend-tailwind", {"tailwind", "react"}),
                                        ("pixel-perfect header", "flow-worker-frontend-pixel", {"antislop:antislop-pixel"}),
                                        ("tailwind pixel-perfect header", "flow-worker-frontend-pixel-tailwind", {"tailwind", "react", "antislop:antislop-pixel"}),
                                        ("the page shows the heading", "flow-worker-frontend", set())):
            bundle = cfcaps.required_bundle(reg, "worker", ["frontend"], text)
            name = cfcaps.agent_for("worker", ["frontend"], variants=cfcaps.variants_of(bundle))
            self.assertEqual(name, want_agent, text)
            self.assertEqual(cfcaps.check_agent_file(agents, name, bundle), [], text)
            self.assertEqual(extra & set(cfcaps.preload_names(bundle)), extra)
        bundle = cfcaps.required_bundle(reg, "worker", ["backend"], "tailwind")
        self.assertEqual(cfcaps.variants_of(bundle), [])  # Tailwind skills apply to frontend work only

    def test_registry_is_the_only_list_of_skills(self):
        reg = cfcaps.load_registry()
        known = {c["preload_name"] for c in reg["capabilities"] if c.get("preload_name")}
        for f in (ti.ROOT / "plugins/councilflow/agents").glob("flow-*.md"):
            for s in cfcaps.parse_frontmatter(f.read_text(encoding="utf-8")).get("skills", []):
                self.assertIn(s, known, f.name)

    # Every keyword variant (tailwind, pixel, ...) multiplies the generated agents per role and category. 20 is the count on
    # 2026-12-01. Raising it is a deliberate owner decision about agent sprawl, not a side effect of adding a capability.
    MAX_FLOW_AGENTS = 20

    def test_generated_agent_variants_are_capped(self):
        names = sorted(f.name for f in (ti.ROOT / "plugins/councilflow/agents").glob("flow-*.md"))
        self.assertEqual(sorted(cfcaps.render_all(cfcaps.load_registry())), names)  # the cap counts generated agents only
        self.assertLessEqual(len(names), self.MAX_FLOW_AGENTS, names)

    def test_adhd_is_only_in_the_planner_and_never_in_a_verifier(self):
        reg = cfcaps.load_registry()
        self.assertEqual(cfcaps.by_id(reg, "adhd")["roles"], ["planner"])
        for f in (ti.ROOT / "plugins/councilflow/agents").glob("flow-verifier*.md"):
            self.assertNotIn("adhd", cfcaps.parse_frontmatter(f.read_text(encoding="utf-8")).get("skills", []))

    def test_registry_sources_are_the_owner_named_projects(self):
        reg = cfcaps.load_registry()
        self.assertNotIn("semantic-router", {c["id"] for c in reg["capabilities"]})  # replaced by the routes.json table
        self.assertEqual(cfcaps.by_id(reg, "headroom")["source"], "https://github.com/headroomlabs-ai/headroom")
        self.assertIn("DeusData/codebase-memory-mcp", cfcaps.by_id(reg, "codebase-memory")["source"])
        self.assertNotIn("vllm", json.dumps(reg).lower())

    def test_registry_validation_rejects_bad_entries(self):
        import tempfile
        with tempfile.TemporaryDirectory() as t:
            f = Path(t) / "r.json"
            for bad in ({"schema": "x", "capabilities": [{}]},
                        {"schema": "cf-capabilities-1", "capabilities": [{"id": "a", "type": "methodology", "mandatory": True, "status": "unresolved"}]},
                        {"schema": "cf-capabilities-1", "capabilities": [{"id": "a", "type": "methodology", "mandatory": True, "status": "resolved", "kind": "skill"}]}):
                f.write_text(json.dumps(bad), encoding="utf-8")
                with self.assertRaises(ValueError):
                    cfcaps.load_registry(f)


class RealEnvironmentTests(unittest.TestCase):
    """The shipped registry against this machine. Passing means the enforcement is coherent, not that every source is resolved."""

    def test_a_bundle_is_blocked_exactly_when_a_mandatory_member_is_unavailable(self):
        reg = cfcaps.load_registry()
        for role in ("worker", "verifier"):
            for cat in cfcaps.CATEGORIES:
                states = [cfcaps.check_skill(c)["state"] for c in cfcaps.required_bundle(reg, role, [cat]) if c.get("kind") == "skill"]
                blocked = any(s != "resolved" for s in states)
                if any(c["status"] == "unresolved" for c in cfcaps.required_bundle(reg, role, [cat])):
                    self.assertTrue(blocked, (role, cat))

    def test_unresolved_sources_are_listed_with_reasons_and_never_substituted(self):
        reg = cfcaps.load_registry()
        unresolved = {c["id"]: c for c in reg["capabilities"] if c["status"] == "unresolved"}
        for c in unresolved.values():
            self.assertTrue(c["mandatory"])  # never silently downgraded to optional
            self.assertNotIn("location", c)  # nothing was substituted
            self.assertTrue(c["unresolved_reason"].strip())

    def test_second_round_owner_decisions(self):
        reg = cfcaps.load_registry()
        ids = {c["id"] for c in reg["capabilities"]}
        self.assertNotIn("accessibility-ux-review", ids)  # owner: antislop-human is the a11y/UX method
        self.assertIn("accessibility/UX review", cfcaps.by_id(reg, "antislop-human")["owner_decision"])
        self.assertIn("verifier", cfcaps.by_id(reg, "antislop-human")["roles"])
        for cid in ("tailwind", "react"):  # owner: tailwind + react on Tailwind tasks
            c = cfcaps.by_id(reg, cid)
            self.assertEqual((c["status"], c["variant"], c["trigger"]["keywords"]), ("resolved", "tailwind", "tailwind"))
        px = cfcaps.by_id(reg, "antislop-pixel")
        self.assertEqual((px["status"], px["preload_name"]), ("resolved", "antislop:antislop-pixel"))
        self.assertTrue(all("miqdadbadjuber/anti-slop" in c["source"] and "4.0.1" in c["source"]
                            for c in reg["capabilities"] if c["id"].startswith("antislop")))

    def test_owner_decisions_are_recorded_in_the_registry(self):
        reg = cfcaps.load_registry()
        engineering = cfcaps.by_id(reg, "antislop")
        self.assertIn("owner designated", engineering["owner_decision"])
        self.assertEqual(engineering["roles"], ["worker", "verifier"])
        self.assertNotIn("anti-slop-engineering", {c["id"] for c in reg["capabilities"]})
        karpathy = cfcaps.by_id(reg, "karpathy-guidelines")
        self.assertEqual((karpathy["status"], karpathy["location"]["skill"]), ("resolved", "karpathy-guidelines"))
        self.assertIn("2c606141936f1eeef17fa3043a72095b4765b9c2", karpathy["installed"])

    def test_antislop_plugin_matches_what_is_installed(self):
        reg = cfcaps.load_registry()
        for c in reg["capabilities"]:
            if c["id"].startswith("antislop") and c["status"] == "resolved":
                r = cfcaps.check_skill(c)
                if r["state"] == "missing":
                    self.skipTest("antislop plugin not installed on this machine")
                self.assertEqual(r["state"], "resolved", (c["id"], r["errors"]))


if __name__ == "__main__":
    unittest.main()
