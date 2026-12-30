"""Reproductions against CouncilFlow 744e8b7. Each test asserts the CURRENT (defective) behaviour:
PASS here == defect reproduced. Run from repo root:
  python3 -m unittest discover -s <this dir> -t <this dir>   (with PYTHONPATH=src/tests:src)
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys

from helpers import CRITERIA, FIXED, PY, RepoCase
from test_skills import SkillCase, profile

from councilflow import skills as sk
from councilflow import cli


class R_G001_VerifierSkillsNotEnforced(SkillCase):
    def test_verifier_required_evidence_key_ignored(self):
        self.user_skill("browser-check", sidecar={"evidence_keys": ["screenshot_path"], "roles": ["verifier"]})
        self.global_profile(profile(verifier={"skills": [{"id": "browser-check", "required": True}]}))
        self.start(CRITERIA, "--skill-verification", "verifier")
        self.packet()
        p = self.packet_json()
        self.assertEqual([s["id"] for s in p["verifier_skills"]], ["browser-check"])
        self.write("calc.py", FIXED)
        self.report()
        self.ok("check", self.d)
        self.ok("dispatch", self.d)
        self.assertEqual(self.save_verdict(self.verdict_obj())[0], 0)
        code, out = self.cf("end", self.d, "--outcome", "verified")
        self.assertEqual(code, 0, out)  # DEFECT: verified with no screenshot_path and no skill_assessments


class R_G002_SymlinkRetarget(RepoCase):
    def test_symlink_retarget_after_dispatch_undetected(self):
        self.write("t1.txt", "one\n"); self.write("t2.txt", "two\n")
        os.symlink("t1.txt", self.repo / "link.txt")
        self.git("add", "-A"); self.git("commit", "-q", "-m", "link")
        self.start()
        self.packet(writes=("calc.py", "link.txt"))
        self.write("calc.py", FIXED)
        self.report()
        self.ok("check", self.d)
        self.ok("dispatch", self.d)
        (self.repo / "link.txt").unlink()
        os.symlink("t2.txt", self.repo / "link.txt")
        code, out = self.save_verdict(self.verdict_obj())
        self.assertEqual(code, 0, out)  # DEFECT: post-dispatch change accepted
        self.ok("end", self.d, "--outcome", "verified")


class R_G002b_SymlinkCreatedOutsideWrites(RepoCase):
    def test_new_symlink_outside_writes(self):
        """Is a NEW symlink outside writes caught by the scope gate at all?"""
        self.start()
        self.packet()
        self.write("calc.py", FIXED)
        os.symlink("calc.py", self.repo / "sneaky.py")
        self.report()
        code, out = self.cf("check", self.d)
        self.record = (code, out)
        # Recorded for evidence; assertion documents observed behaviour.
        print("\n[G002b] check exit", code, json.dumps(out.get("scope", out))[:300])


class R_G003_PacketIgnoresMcp(SkillCase):
    def test_conditional_required_mcp_not_checked_at_packet(self):
        self.user_skill("fe", sidecar={"requires": {"mcp": ["nonexistent_mcp_xyz"]}})
        self.global_profile(profile(worker={"conditional": [
            {"when_category": "frontend", "skills": [{"id": "fe", "required": True}]}]}))
        code, out = self.cf("start", "--task", "fix add in calc", "--criteria", self.jfile("c.json", CRITERIA))
        self.assertEqual(code, 0, out)  # start does not pause: conditional not active yet
        self.d = Path(out["run"])
        self.write("web/App.tsx", "export {}\n")
        code, out = self.cf("packet", self.d, "--from", self.jfile("p.json", self.packet_obj(writes=("web/App.tsx",))))
        self.assertEqual(code, 0, out)  # DEFECT: should pause (exit 3) for missing required MCP


class R_G004_StrictPinsSkipConditional(SkillCase):
    def test_conditional_skill_not_pinned(self):
        path = self.user_skill("fe")
        self.global_profile(profile(worker={"conditional": [
            {"when_category": "frontend", "skills": [{"id": "fe", "required": True}]}]}))
        self.start(CRITERIA, "--strict-pins", "on")
        self.assertNotIn(str(path), self.snap().get("pins", {}))  # DEFECT
        self.write("web/App.tsx", "export {}\n")
        self.packet(writes=("calc.py", "web/App.tsx"))
        self.write("calc.py", FIXED)
        self.report(changed=("calc.py",), skills_read=["fe"])
        self.ok("check", self.d); self.ok("dispatch", self.d)
        self.assertEqual(self.save_verdict(self.verdict_obj())[0], 0)
        path.write_text(path.read_text(encoding="utf-8") + "\ndrift\n", encoding="utf-8")
        self.ok("end", self.d, "--outcome", "verified")  # DEFECT: drift undetected


class R_G005_DoctorPluginLayout(RepoCase):
    def test_doctor_plugin_layout_crashes(self):
        with self.assertRaises(ValueError):  # DEFECT: raw exception, not JSON
            self.cf("doctor", "--layout", "plugin", "--target", str(self.tmp / "plug"))


class R_G006_IgnoredDirSensitive(RepoCase):
    def test_env_inside_preexisting_ignored_dir(self):
        self.write(".gitignore", "node_modules/\n.env*\nbuild/\n")
        self.git("add", "-A"); self.git("commit", "-q", "-m", "ign")
        self.write("build/out.txt", "x\n")
        self.start()
        self.packet()
        self.write("calc.py", FIXED)
        self.write("build/.env", "SECRET=1\n")
        self.report()
        out = self.ok("check", self.d)
        self.assertEqual(out.get("scope", {}).get("problems", []), [], out)  # DEFECT

    def test_env_at_root_is_caught_control(self):
        self.start()
        self.packet()
        self.write("calc.py", FIXED)
        self.write(".env", "SECRET=1\n")
        self.report()
        code, out = self.cf("check", self.d)
        print("\n[G006 control] check exit", code, json.dumps(out.get("scope", out))[:300])


class R_G007_DotWrites(RepoCase):
    def test_dot_write_accepted(self):
        self.start()
        out = self.ok("packet", self.d, "--from", self.jfile("p.json", self.packet_obj(writes=(".",))))
        p = json.loads((self.d / "lead/PACKET-1.json").read_text(encoding="utf-8"))
        self.assertEqual(p["writes"], [""])  # DEFECT


class R_DS001_DirectoryWrites(RepoCase):
    def test_directory_write_accepted_then_blocks_inner_edit(self):
        self.write("pkg/m.py", "x = 1\n"); self.git("add", "-A"); self.git("commit", "-q", "-m", "pkg")
        self.start()
        self.ok("packet", self.d, "--from", self.jfile("p.json", self.packet_obj(writes=("calc.py", "pkg/"))))
        self.write("calc.py", FIXED)
        self.write("pkg/m.py", "x = 2\n")
        self.report(changed=("calc.py", "pkg/m.py"))
        code, out = self.cf("check", self.d)
        print("\n[DS001] check exit", code, json.dumps(out)[:400])
        self.assertIn("pkg/m.py", json.dumps(out))


class R_G009_OverrideKind(SkillCase):
    def test_required_tool_override_labelled_skill(self):
        self.user_skill("t", sidecar={"requires": {"cli": ["nonexistent_tool_xyz"]}})
        self.global_profile(profile(worker={"skills": [{"id": "t", "required": True}]}))
        code, out = self.cf("start", "--task", "fix add in calc", "--criteria", self.jfile("c.json", CRITERIA))
        self.assertEqual(code, 3, out)
        self.d = Path(out["run"])
        self.ok("resume", self.d, "--decision", "skip", "--override")
        ov = self.run_json()["overrides"]
        print("\n[G009] overrides", ov)
        self.assertEqual([o["kind"] for o in ov if o["item"] == "nonexistent_tool_xyz"], ["skill"])  # DEFECT


class R_G010_UnhandledExceptions(RepoCase):
    def test_adapter_bad_model(self):
        with self.assertRaises(ValueError):
            self.cf("adapter", "install", "--host", "claude-code", "--target", str(self.tmp / "h"), "--model", "worker")

    def test_finalize_missing_review(self):
        self.verified_run()
        self.ok("end", self.d, "--outcome", "verified")
        try:
            code, out = self.cf("finalize", self.d, "--review", str(self.tmp / "nope.md"))
            print("\n[G010 finalize] exit", code, out)
            self.fail("expected unhandled exception")
        except (OSError, ValueError) as e:
            print("\n[G010 finalize] raised", type(e).__name__)


class R_G011_Slices(RepoCase):
    def _crit(self):
        return [{"id": "AC1", "text": "a", "command": PY + " -c \"import calc\""}]

    def test_overlap_and_escape_accepted(self):
        self.start(self._crit())
        out = self.ok("save-json", self.d, "--kind", "slices", "--from", self.jfile("s.json", {
            "schema": "cf3-slices-1", "attempt": 1, "slices": [
                {"slice_id": "s1", "goal": "g", "writes": ["calc.py", "../outside"], "criteria": ["AC1"]},
                {"slice_id": "s2", "goal": "g", "writes": ["calc.py"], "depends_on": ["s1"], "criteria": ["AC1"]}]}))
        self.assertTrue(out)  # DEFECT: overlap + ../ accepted


class R_G012_McpPrefix(RepoCase):
    def test_prefix_false_positive(self):
        self.assertTrue(sk.mcp_present("git", {"git-helper"}))  # DEFECT


class R_G014_RunNumbering(RepoCase):
    def test_run_1000(self):
        runs = self.repo / ".councilflow" / "lib" / "runs"
        runs.mkdir(parents=True)
        (runs / "999_2026-01-01_0000_x").mkdir()
        self.start()
        self.assertTrue(self.d.name.startswith("1000_"))
        self.d2 = self.ok("start", "--task", "again", "--criteria", self.jfile("c2.json", CRITERIA))["run"]
        print("\n[G014] next after 1000:", Path(self.d2).name)
        self.assertTrue(Path(self.d2).name.startswith("1000_"))  # DEFECT: does not advance to 1001

    def test_run_1000_same_slug_same_minute_hangs(self):
        """Same task slug in the same minute after run 1000: mkdir collides forever (busy loop)."""
        runs = self.repo / ".councilflow" / "lib" / "runs"
        runs.mkdir(parents=True)
        (runs / "999_2026-01-01_0000_x").mkdir()
        self.start()
        self.git("status")  # repo fine
        crit = self.jfile("c3.json", CRITERIA)
        code = ("import sys; sys.path.insert(0, %r); from councilflow import cli; "
                "sys.exit(cli.main(['start', '--task', 'fix add in calc', '--criteria', %r]))") % (
                    str(Path(cli.__file__).parents[1]), crit)
        try:
            r = subprocess.run([sys.executable, "-c", code], cwd=self.repo, capture_output=True, text=True, timeout=20,
                               env={**os.environ})
            print("\n[G014 hang] finished exit", r.returncode, r.stdout[:200], "(may differ if the minute rolled over)")
        except subprocess.TimeoutExpired:
            print("\n[G014 hang] TIMED OUT after 20s: infinite loop confirmed")


class R_DS005_FabricatedCheck(RepoCase):
    def test_hand_written_check_not_accepted(self):
        self.start()
        self.packet()
        self.write("calc.py", "def add(a, b):\n    return a * b\n")  # fails AC1 (2*2==4 passes! use 3)
        self.write("calc.py", "def add(a, b):\n    return 0\n")
        self.report()
        fake = {"schema": "cf3-check-1", "attempt": 1, "independent": False,
                "results": [{"id": c["id"], "exit_code": 0} for c in CRITERIA], "scope": {"problems": []}}
        (self.d / "cf").mkdir(exist_ok=True)
        (self.d / "cf/CHECK-1.json").write_text(json.dumps(fake), encoding="utf-8")
        code, out = self.cf("dispatch", self.d)
        print("\n[DS005] dispatch with forged check exit", code, out)
        self.assertNotEqual(code, 0)  # expected: rejected (state machine / ledger)


class R_DS005b_TamperedRealCheck(RepoCase):
    def test_overwrite_committed_check(self):
        self.start()
        self.packet()
        self.write("calc.py", "def add(a, b):\n    return 0\n")
        self.report()
        code, out = self.cf("check", self.d)
        print("\n[DS005b] real check exit", code, out.get("failed"), out.get("state"))
        p = self.d / "cf/CHECK-1.json"
        c = json.loads(p.read_text(encoding="utf-8"))
        for r in c["results"]:
            r["exit_code"] = 0
        p.write_text(json.dumps(c), encoding="utf-8")
        code, out = self.cf("dispatch", self.d)
        print("[DS005b] dispatch after forging exit", code, out)
        self.assertNotEqual(code, 0)


class R_G008_TrashSkipsRecover(RepoCase):
    def test_trash_after_crashed_end(self):
        from test_crash_consistency import POINTS
        results = {}
        for point in POINTS:
            RepoCase.setUp(self)
            self.verified_run()
            os.environ.update(CF_TEST="1", CF_CRASH_AT=point)
            try:
                self.cf("end", self.d, "--outcome", "verified")
            except SystemExit:
                pass
            finally:
                os.environ.pop("CF_CRASH_AT"); os.environ.pop("CF_TEST", None)
            code, out = self.cf("trash", self.d)
            r = [code, out.get("tampered"), (out.get("error") or "")[:70]]
            if code != 0:
                self.cf("next", self.d)
                r += ["after next ->", self.cf("trash", self.d)[0]]
            results[point] = r
        for k, v in results.items():
            print("\n[G008]", k, v)


class R_IND001_DotSatisfiesEvidence(SkillCase):
    def test_dot_evidence_ref_and_key(self):
        self.user_skill("tdd", sidecar={"evidence_keys": ["red_test_path"]})
        self.global_profile(profile(worker={"skills": [{"id": "tdd", "required": True}]}))
        self.start()
        self.packet()
        self.write("calc.py", FIXED)
        self.report(skills_read=["tdd"], evidence={"red_test_path": "."})
        self.ok("check", self.d); self.ok("dispatch", self.d)
        v = self.verdict_obj()
        for m in v["command_meaningfulness"]:
            m["evidence_refs"] = ["."]
        code, out = self.save_verdict(v)
        self.assertEqual(code, 0, out)
        code, out = self.cf("end", self.d, "--outcome", "verified")
        print("\n[IND001] end with '.' as evidence ->", code, out.get("error", out.get("status")))
        self.assertEqual(code, 0, out)  # DEFECT: "." (the repo root) counts as an existing evidence file
