"""M4: skills profile, merge, discovery, sidecars, conditional binding, acknowledgement, evidence keys, role
implementations, strict pins, and product language."""
from __future__ import annotations

import json
from pathlib import Path
import re

from helpers import CRITERIA, FIXED, SRC, RepoCase

from councilflow import skills as sk
from councilflow.state import Refused

PKG = SRC / "councilflow"


def profile(**roles) -> dict:
    return {"schema": sk.PROFILE_SCHEMA, "roles": roles}


class SkillCase(RepoCase):
    def skill(self, base: Path, sid: str, desc: str = "a skill", sidecar: dict | None = None) -> Path:
        d = base / sid
        d.mkdir(parents=True, exist_ok=True)
        (d / "SKILL.md").write_text(f"---\nname: {sid}\ndescription: {desc}\n---\n\n# {sid}\n", encoding="utf-8")
        if sidecar is not None:
            (d / "councilflow.json").write_text(json.dumps({"schema": sk.SIDECAR_SCHEMA, **sidecar}), encoding="utf-8")
        return d / "SKILL.md"

    def user_skill(self, sid, **kw) -> Path:
        return self.skill(self.home / ".claude" / "skills", sid, **kw)

    def global_profile(self, obj) -> None:
        p = self.home / ".councilflow" / "skills-profile.json"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(obj), encoding="utf-8")

    def repo_profile(self, obj) -> None:
        p = self.repo / ".councilflow" / "skills-profile.json"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(obj), encoding="utf-8")

    def snap(self) -> dict:
        return json.loads((self.d / "cf/SKILLS-SNAPSHOT.json").read_text(encoding="utf-8"))

    def packet_json(self, n=1) -> dict:
        return json.loads((self.d / f"lead/PACKET-{n}.json").read_text(encoding="utf-8"))


class ProfileTests(SkillCase):
    def test_merge_scalars_lists_and_exclude(self):
        g = sk.validate_profile({"schema": sk.PROFILE_SCHEMA, "strict_pins": False, "roles": {
            "worker": {"skills": ["a", {"id": "b", "required": True}], "model": "sonnet"}}}, "g")
        r = sk.validate_profile({"schema": sk.PROFILE_SCHEMA, "strict_pins": True, "roles": {
            "worker": {"skills": [{"id": "b", "required": False}, "c"], "exclude": ["a"], "model": "opus"}}}, "r")
        merged, origins = sk.merge(g, r)
        w = merged["roles"]["worker"]
        self.assertTrue(merged["strict_pins"])
        self.assertEqual(w["model"], "opus")
        self.assertEqual([(s["id"], s["required"]) for s in w["skills"]], [("b", False), ("c", False)])
        self.assertEqual(origins["worker"], {"b": "repo", "c": "repo"})

    def test_invalid_profile_refused(self):
        for bad in ({"schema": "x"}, {"schema": sk.PROFILE_SCHEMA, "roles": {"boss": {}}},
                    {"schema": sk.PROFILE_SCHEMA, "roles": {"worker": {"skills": [{"id": "a", "required": "yes"}]}}}):
            with self.assertRaises(Refused):
                sk.validate_profile(bad, "p")

    def test_empty_profile_runs_the_four_roles(self):
        self.verified_run()
        self.ok("end", self.d, "--outcome", "verified")
        self.assertEqual(self.snap()["roles"]["worker"], [])

    def test_discovery_duplicates_and_host_order(self):
        self.user_skill("tdd")
        self.skill(self.repo / ".claude" / "skills", "tdd")
        found = sk.discover(self.repo)
        self.assertEqual(found["tdd"][0]["source"], "repo")  # repo copy is the one the host loads
        self.assertEqual(len(found["tdd"]), 2)

    def test_overlap_and_conflict(self):
        a = {"id": "ui-a", "description": "design beautiful ui components layout", "sidecar": {"category": ["ui"]}}
        b = {"id": "ui-b", "description": "ui design", "sidecar": {"category": ["ui"], "conflicts": ["ui-a"]}}
        self.assertTrue(sk.overlaps([a, b]))
        self.assertEqual(sk.conflicts([a, b]), ["ui-b declares a conflict with ui-a"])

    def test_conflicting_skills_pause_the_start(self):
        self.user_skill("ui-a")
        self.user_skill("ui-b", sidecar={"conflicts": ["ui-a"]})
        self.global_profile(profile(worker={"skills": ["ui-a", "ui-b"]}))
        code, out = self.cf("start", "--task", "t", "--criteria", self.jfile("c.json", CRITERIA))
        self.assertEqual(code, 3, out)
        self.assertIn("conflict", out["preflight"]["required_missing"][0]["why"])

    def test_categories(self):
        self.assertEqual(sk.task_categories("Fix the React page layout"), ["frontend"])
        self.assertIn("frontend", sk.path_categories(["web/App.tsx"]))
        self.assertIn("documentation", sk.path_categories(["README.md"]))


class BindingTests(SkillCase):
    def setUp(self):
        super().setUp()
        self.k = self.user_skill("karpathy-guidelines")
        self.user_skill("frontend-design")
        self.user_skill("browser-check", sidecar={"evidence_keys": ["screenshot_path"], "roles": ["verifier"]})
        self.global_profile(profile(
            worker={"skills": [{"id": "karpathy-guidelines", "required": True}],
                    "conditional": [{"when_category": "frontend", "skills": [{"id": "frontend-design", "required": True}]}]},
            verifier={"conditional": [{"when_keyword": "screenshot", "skills": ["browser-check"]}]}))

    def test_snapshot_bind_and_acknowledge(self):
        self.start()
        self.assertEqual([s["id"] for s in self.snap()["roles"]["worker"]], ["karpathy-guidelines"])
        self.packet()
        p = self.packet_json()
        self.assertEqual([(s["id"], s["required"]) for s in p["required_skills"]], [("karpathy-guidelines", True)])
        self.assertEqual(p["required_skills"][0]["path"], str(self.k))
        self.write("calc.py", FIXED)
        # a report that does not acknowledge the required skill is rejected and kept for audit
        self.refused("save-json", self.d, "--kind", "report", "--from", self.jfile("r.json", self.report_obj()),
                     contains="karpathy-guidelines")
        self.assertTrue(list((self.d / "rejected").glob("REPORT-1-*.json")))
        self.report(skills_read=["karpathy-guidelines"])
        self.ok("check", self.d)
        out = self.ok("dispatch", self.d)
        self.assertEqual(out["worker_required_skills"], ["karpathy-guidelines"])
        self.assertEqual(self.save_verdict(self.verdict_obj())[0], 0)
        self.ok("end", self.d, "--outcome", "verified")

    def test_conditional_fires_from_writes_paths(self):
        self.start()
        self.write("web/App.tsx", "export {}\n")
        self.packet(writes=("calc.py", "web/App.tsx"))
        p = self.packet_json()
        self.assertEqual({s["id"] for s in p["required_skills"]}, {"karpathy-guidelines", "frontend-design"})
        self.assertIn({"id": "frontend", "source": "cf", "reason": "writes paths"}, p["categories"])

    def test_lead_cannot_remove_cf_categories(self):
        self.start()
        self.packet(writes=("calc.py", "web/App.tsx"), categories=[{"id": "docs-only", "reason": "lead says so"}])
        ids = {c["id"] for c in self.packet_json()["categories"]}
        self.assertTrue({"frontend", "docs-only"} <= ids)

    def test_missing_required_skill_pauses_at_start(self):
        self.k.unlink()
        code, out = self.cf("start", "--task", "fix add", "--criteria", self.jfile("c.json", CRITERIA))
        self.assertEqual(code, 3, out)
        self.assertEqual(out["preflight"]["required_missing"][0]["item"], "karpathy-guidelines")

    def test_missing_conditional_skill_pauses_at_packet(self):
        (self.home / ".claude/skills/frontend-design/SKILL.md").unlink()
        self.start()
        code, out = self.cf("packet", self.d, "--from", self.jfile("p.json", self.packet_obj(writes=("web/App.tsx",))))
        self.assertEqual(code, 3, out)
        self.assertEqual(self.run_json()["pause"]["state_before"], "PLANNING")
        self.assertFalse((self.d / "lead/PACKET-1.json").exists())
        self.ok("resume", self.d, "--decision", "skip", "--override")
        self.ok("packet", self.d, "--from", self.jfile("p.json", self.packet_obj(writes=("web/App.tsx",))))

    def test_keyword_conditional_fires_only_on_its_keyword(self):
        self.start(CRITERIA)
        # optional skill (browser-check) fires only on keyword "screenshot" in the task; this task has none
        self.assertEqual(sk.resolve_packet(self.snap(), "fix add", ["calc.py"], [])[1]["verifier"], [])
        fired = sk.resolve_packet(self.snap(), "take a screenshot", ["calc.py"], [])[1]["verifier"]
        self.assertEqual([s["id"] for s in fired], ["browser-check"])


class EvidenceTests(SkillCase):
    def test_required_evidence_key_gates_verified(self):
        self.user_skill("tdd", sidecar={"evidence_keys": ["red_test_path"]})
        self.global_profile(profile(worker={"skills": [{"id": "tdd", "required": True}]}))
        self.start()
        self.to_dispatch_with(report_kw={"skills_read": ["tdd"]})
        self.assertEqual(self.save_verdict(self.verdict_obj())[0], 0)
        self.refused("end", self.d, "--outcome", "verified", contains="red_test_path")

    def test_required_evidence_file_present_verifies_and_is_hashed(self):
        self.user_skill("tdd", sidecar={"evidence_keys": ["red_test_path"]})
        self.global_profile(profile(worker={"skills": [{"id": "tdd", "required": True}]}))
        self.start()
        self.write("red.txt", "FAILED test_add\n")
        self.to_dispatch_with(report_kw={"skills_read": ["tdd"], "evidence": {"red_test_path": "red.txt"}},
                              writes=("calc.py", "red.txt"))
        self.assertEqual(self.save_verdict(self.verdict_obj())[0], 0)
        self.ok("end", self.d, "--outcome", "verified")
        self.assertIn("red_test_path", self.run_json()["evidence_files"])

    def test_optional_evidence_key_only_records_a_gap(self):
        self.user_skill("tdd", sidecar={"evidence_keys": ["red_test_path"]})
        self.global_profile(profile(worker={"skills": ["tdd"]}))
        self.start()
        self.to_dispatch_with()
        self.assertEqual(self.save_verdict(self.verdict_obj())[0], 0)
        out = self.ok("end", self.d, "--outcome", "verified")
        self.assertTrue(any("red_test_path" in g["why"] for g in out["gaps"]))

    def test_skill_verification_verifier_needs_assessments(self):
        self.user_skill("k")
        self.global_profile(profile(worker={"skills": [{"id": "k", "required": True}]}))
        self.start(CRITERIA, "--skill-verification", "verifier")
        self.to_dispatch_with(report_kw={"skills_read": ["k"]})
        self.assertEqual(self.save_verdict(self.verdict_obj())[0], 0)
        self.refused("end", self.d, "--outcome", "verified", contains="skill_assessments")

    def test_skill_verification_not_followed_blocks(self):
        self.user_skill("k")
        self.global_profile(profile(worker={"skills": [{"id": "k", "required": True}]}))
        self.start(CRITERIA, "--skill-verification", "verifier")
        self.to_dispatch_with(report_kw={"skills_read": ["k"]})
        v = self.verdict_obj(skill_assessments=[{"id": "k", "followed": "no", "basis": "b", "evidence_refs": ["calc.py"]}])
        self.assertEqual(self.save_verdict(v)[0], 0)
        self.refused("end", self.d, "--outcome", "verified", contains="not followed")

    def test_strict_pins_detects_skill_drift(self):
        path = self.user_skill("k")
        self.global_profile(profile(worker={"skills": [{"id": "k", "required": True}]}))
        self.start(CRITERIA, "--strict-pins", "on")
        self.to_dispatch_with(report_kw={"skills_read": ["k"]})
        self.assertEqual(self.save_verdict(self.verdict_obj())[0], 0)
        path.write_text(path.read_text(encoding="utf-8") + "\nnew rule\n", encoding="utf-8")
        self.refused("end", self.d, "--outcome", "verified", contains="strict_pins")

    def to_dispatch_with(self, report_kw=None, writes=("calc.py",)):
        self.packet(writes=writes)
        self.write("calc.py", FIXED)
        self.ok("save-json", self.d, "--kind", "report", "--from",
                self.jfile("r.json", self.report_obj(changed=writes, **(report_kw or {}))))
        self.ok("check", self.d)
        self.ok("dispatch", self.d)


class ImplementationTests(SkillCase):
    def impl(self, role="worker", **side) -> Path:
        pkg = self.home / "packs" / f"my-{role}"
        (pkg / "templates").mkdir(parents=True, exist_ok=True)
        (pkg / "SKILL.md").write_text("---\nname: my-worker\ndescription: x\n---\n", encoding="utf-8")
        (pkg / "templates" / f"{role}.md").write_text("# TDD Worker\nWrite the failing test first.\n", encoding="utf-8")
        (pkg / "councilflow.json").write_text(json.dumps({"schema": sk.SIDECAR_SCHEMA, "implements": role,
                                                          "contract": ">=1,<2", "trust": "community", **side}),
                                              encoding="utf-8")
        return pkg

    def test_valid_implementation_is_snapshotted(self):
        pkg = self.impl()
        self.global_profile(profile(worker={"implementation": "my-worker", "implementation_path": str(pkg)}))
        self.start()
        impl = self.snap()["implementations"]["worker"]
        self.assertEqual((impl["id"], impl["trust"]), ("my-worker", "community"))

    def test_bad_implementations_pause_not_crash(self):
        cases = [({"contract": ">=2"}, "does not include"), ({"implements": "verifier"}, "implements"),
                 ({"template": "../evil.md"}, "inside the package")]
        for side, msg in cases:
            with self.subTest(msg=msg):
                pkg = self.impl(**side)
                self.global_profile(profile(worker={"implementation": "my-worker", "implementation_path": str(pkg)}))
                code, out = self.cf("start", "--task", "t", "--criteria", self.jfile("c.json", CRITERIA))
                self.assertEqual(code, 3, out)
                self.assertIn(msg, out["preflight"]["required_missing"][0]["why"])

    def test_same_package_cannot_be_worker_and_verifier(self):
        pkg = self.impl()
        self.global_profile(profile(worker={"implementation": "x", "implementation_path": str(pkg)},
                                    verifier={"implementation": "x", "implementation_path": str(pkg)}))
        _, problems = sk.snapshot(self.repo, "t")
        self.assertTrue(any("both the Worker and the Verifier" in p or "implements" in p for p in problems))

    def test_alternative_worker_cannot_produce_an_accepted_verdict(self):
        pkg = self.impl()
        self.global_profile(profile(worker={"implementation": "my-worker", "implementation_path": str(pkg)}))
        self.start()
        self.packet()
        self.write("calc.py", FIXED)
        fake = {"schema": "cf3-verdict-1", "attempt": 1, "nonce": "made-up", "outcome": "PASS",
                "criteria": [{"id": c["id"], "result": "pass", "basis": "trust me"} for c in CRITERIA],
                "command_meaningfulness": []}
        self.refused("save-json", self.d, "--kind", "verdict", "--from", self.jfile("v.json", fake))
        self.refused("save-json", self.d, "--kind", "report", "--from",
                     self.jfile("r.json", dict(self.report_obj(), outcome="PASS")), contains="verdict fields")


class ProductTests(SkillCase):
    def test_core_ships_no_category_agents_or_third_party_skills(self):
        self.assertEqual(sorted(p.name for p in (PKG / "templates").iterdir()),
                         ["exec.SKILL.md", "lead.SKILL.md", "planner.md", "read.SKILL.md", "think.SKILL.md",
                          "verifier.md", "worker.md"])
        self.assertEqual([p.name for p in (PKG / "builtin_skills").iterdir()], ["cf-criteria-discipline"])

    def test_product_text_never_claims_skills_applied(self):
        pat = re.compile(r"skills?\W+(were|was|are|is)?\W*(applied|enforced)", re.I)
        for p in list(PKG.rglob("*.py")) + list(PKG.rglob("*.md")):
            for i, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
                if pat.search(line) and "never" not in line.lower() and "not" not in line.lower():
                    self.fail(f"{p.name}:{i}: {line.strip()}")


class ExamplePackTests(SkillCase):
    def test_tdd_worker_example_is_a_valid_implementation_with_evidence_key(self):
        pkg = SRC / "examples" / "tdd-worker"
        impl, why = sk.implementation("worker", "tdd-worker", str(pkg))
        self.assertIsNone(why)
        self.assertEqual(impl["trust"], "community")
        self.assertEqual(sk.read_sidecar(pkg)["evidence_keys"], ["red_test_path"])
