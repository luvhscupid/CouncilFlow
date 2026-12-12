"""CouncilFlow 2.2 corrective-pass regressions from the independent review of 2152abb.

F4 fresh copies per run, F5 no enclosing-repository discovery, F2 Worker-controlled changed_files, F3 mutation evidence in
the completion output, F10 nonce-less dispatch records. The F-tests fail against the reviewed cf.py (2152abb).
"""
import json
import os
from pathlib import Path
import shutil
import subprocess
import time
import unittest
from unittest import mock

from test_flow_exec_safety import ADD, IMPORTS, PY, ExecCase
from test_flow_integrity import cf, clean_snapshot, jdump, run, sha

MKDIR = {"id": "M1", "text": "creates a marker directory", "command": "mkdir marker"}
ONCE = {"id": "M2", "text": "fails when run twice in one tree", "command":
        f"{PY} -c \"import pathlib, sys; p = pathlib.Path('count'); n = int(p.read_text()) + 1 if p.exists() else 1; "
        f"p.write_text(str(n)); sys.exit(0 if n == 1 else 1)\""}
SEES_MARKER = {"id": "M3", "text": "fails if another run left a marker", "command":
               f"{PY} -c \"import os, sys; sys.exit(1 if os.path.exists('marker') else 0)\""}


class FreshCopyTests(ExecCase):
    """F4: the control run and the reverted run each start from their own fresh copy."""

    def test_mkdir_marker_does_not_falsely_discriminate(self):
        res = cf.mutation_probe(self.git_repo(), "HEAD", ["calc.py"], [ADD, MKDIR])
        rows = {r["id"]: r for r in res["criteria"]}
        self.assertEqual((rows["M1"]["control_exit"], rows["M1"]["baseline_exit"], rows["M1"]["discriminates"]), (0, 0, False))
        self.assertTrue(rows["AC1"]["discriminates"])  # a genuinely discriminating command is unaffected

    def test_non_idempotent_command_sees_a_clean_tree_in_both_passes(self):
        res = cf.mutation_probe(self.git_repo(), "HEAD", ["calc.py"], [ONCE])
        row = res["criteria"][0]
        self.assertEqual((row["control_exit"], row["baseline_exit"], row["discriminates"]), (0, 0, False))

    def test_artifacts_of_one_run_are_invisible_to_every_other_run(self):
        res = cf.mutation_probe(self.git_repo(), "HEAD", ["calc.py"], [MKDIR, SEES_MARKER])
        row = {r["id"]: r for r in res["criteria"]}["M3"]
        self.assertEqual((row["control_exit"], row["baseline_exit"]), (0, 0))

    def test_a_criterion_timeout_applies_to_the_mutation_runs(self):
        slow = {"id": "T1", "text": "sleeps past its own pinned limit", "timeout": 1,
                "command": f"{PY} -c \"import time; time.sleep(4)\""}
        res = cf.mutation_probe(self.git_repo(), "HEAD", ["calc.py"], [slow])
        row = res["criteria"][0]
        self.assertEqual((cf.EXEC_TIMEOUT, row["control_exit"], row["discriminates"], row["needs_guard"]), (120, None, None, True))
        self.assertIn("control run on the unreverted copy timed out", row["reason"])

    def test_every_copy_is_removed_on_success_failure_and_timeout(self):
        made = []
        real = cf.tempfile.mkdtemp

        def spy(*a, **kw):
            made.append(Path(real(*a, **kw)))
            return str(made[-1])
        crit = [ADD, {"id": "F1", "text": "fails", "command": f"{PY} -c \"import sys; sys.exit(3)\""},
                {"id": "S1", "text": "hangs", "command": f"{PY} -c \"import time; time.sleep(30)\""}]
        with mock.patch.object(cf.tempfile, "mkdtemp", side_effect=spy), mock.patch.object(cf.cfexec, "EXEC_TIMEOUT", 3):
            res = cf.mutation_probe(self.git_repo(), "HEAD", ["calc.py"], crit)
        self.assertEqual([r["discriminates"] for r in res["criteria"]], [True, None, None])
        self.assertEqual(len(made), 4)  # AC1 control + reverted, F1 control, S1 control
        self.assertEqual([p for p in made if p.exists()], [])
        self.assertNotIn("cleanup_leftovers", res)

    def test_a_copy_that_cannot_be_removed_is_recorded(self):
        with mock.patch.object(cf.shutil, "rmtree"):
            res = cf.mutation_probe(self.git_repo(), "HEAD", ["calc.py"], [ADD])
        self.addCleanup(lambda: [shutil.rmtree(p, ignore_errors=True) for p in res.get("cleanup_leftovers", [])])
        self.assertEqual(len(res["cleanup_leftovers"]), 2)
        self.assertTrue(res["criteria"][0]["discriminates"])

    def test_the_real_tree_is_never_modified(self):
        repo = self.git_repo()
        before = {p.name: p.read_bytes() for p in repo.iterdir() if p.is_file()}
        cf.mutation_probe(repo, "HEAD", ["calc.py"], [ADD, MKDIR, ONCE])
        self.assertEqual({p.name: p.read_bytes() for p in repo.iterdir() if p.is_file()}, before)
        self.assertFalse((repo / "marker").exists())


class GitCeilingTests(ExecCase):
    """F5: git run by a probe command cannot reach a repository enclosing the temporary copy."""

    def enclosing(self):
        outer = (self.tmp / "outer").resolve()
        (outer / "scratch").mkdir(parents=True)
        subprocess.run(["git", "-C", str(outer), "init", "-q"], check=True, capture_output=True)
        self.addCleanup(setattr, cf.tempfile, "tempdir", cf.tempfile.tempdir)
        cf.tempfile.tempdir = str(outer / "scratch")  # every probe copy is now inside `outer`
        return outer

    def test_git_does_not_discover_the_enclosing_repository(self):
        repo = self.git_repo()
        outer = self.enclosing()
        config = (outer / ".git" / "config").read_bytes()
        crit = [ADD, {"id": "G1", "text": "t", "command": "git rev-parse --show-toplevel"},
                {"id": "G2", "text": "t", "command": "git config user.name intruder"}]
        res = cf.mutation_probe(repo, "HEAD", ["calc.py"], crit)
        rows = {r["id"]: r for r in res["criteria"]}
        self.assertTrue(rows["AC1"]["discriminates"])  # ordinary commands still work inside the enclosed temp dir
        for i in ("G1", "G2"):
            self.assertNotEqual(rows[i]["control_exit"], 0, rows[i])
            self.assertEqual((rows[i]["discriminates"], rows[i]["needs_guard"]), (None, True))
        self.assertIn("not a git repository", rows["G1"]["reason"])
        self.assertEqual((outer / ".git" / "config").read_bytes(), config)

    def test_git_dir_from_the_environment_is_not_inherited(self):
        repo = self.git_repo()
        with mock.patch.dict(os.environ, {"GIT_DIR": str(repo / ".git"), "GIT_WORK_TREE": str(repo)}):
            res = cf.mutation_probe(repo, "HEAD", ["calc.py"], [{"id": "G1", "text": "t", "command": "git rev-parse --git-dir"}])
        self.assertNotEqual(res["criteria"][0]["control_exit"], 0)


class ChangedFilesTests(ExecCase):
    """F2: the Worker's changed_files cannot switch the mutation gate off."""

    def packet_with(self, criteria):
        return {"task_id": "T1", "attempt": 1, "criteria": criteria}

    def report_errors(self, files, criteria=(ADD,), status="done"):
        report = {"task_id": "T1", "attempt": 1, "status": status, "changed_files": files, "commands": [],
                  **({"blocker": "b"} if status == "blocked" else {})}
        return cf.check_report(self.packet_with(list(criteria)), report)

    def test_reviewed_values_and_other_malformed_paths_are_rejected(self):
        for files in ([], ["../outside.txt"], ["C:/Windows/win.ini"], ["/etc/passwd"], ["C:calc.py"], ["\\\\server\\share\\x"],
                      ["a//b.py"], ["src/"], ["./"], ["src/../calc.py"], [" calc.py"], [""], [7], ["calc.py", "calc.py"],
                      ["src\\calc.py", "src/calc.py"], ["calc.py:stream"]):
            with self.subTest(files=files):
                self.assertTrue(self.report_errors(files), files)

    def test_valid_relative_nested_and_windows_separated_paths_are_accepted(self):
        for files in (["calc.py"], ["src/pkg/calc.py"], ["src\\pkg\\calc.py"], ["./calc.py"], ["calc.py", "README.md"]):
            with self.subTest(files=files):
                self.assertEqual(self.report_errors(files), [])

    def test_rules_apply_only_when_a_mutation_check_depends_on_them(self):
        self.assertEqual(self.report_errors([], criteria=[{"id": "P1", "text": "prose"}]), [])
        self.assertEqual(self.report_errors([], status="blocked"), [])

    def test_an_empty_list_is_fix_invalid_at_the_report(self):
        repo = self.git_repo()
        self.chdir(repo)
        self.assertEqual(self.packet([ADD])[0], 0)
        self.report(1, changed_files=[])
        act = cf.next_action(self.dir)
        self.assertEqual((act["action"], Path(act["file"]).name), ("fix_invalid", "report-a1.json"))

    def probe(self, repo, files, crit=(ADD,)):
        return cf.mutation_probe(repo, "HEAD", files, list(crit))

    def test_a_listed_file_that_was_not_changed_is_an_invalid_report(self):
        repo = self.git_repo()
        for files in (["never_existed.py"], ["calc.py", "never_existed.py"]):
            res = self.probe(repo, files)
            self.assertEqual(res["status"], "invalid_report", files)
            self.assertIn("never_existed.py", res["reason"])
        (repo / "calc.py").write_text("def add(a, b):\n    return a - b\n", encoding="utf-8")  # back to base: unchanged
        res = self.probe(repo, ["calc.py"])
        self.assertEqual(res["status"], "invalid_report")
        self.assertIn("does not differ from HEAD", res["reason"])

    def test_absolute_or_escaping_paths_are_invalid_even_without_check_report(self):
        repo = self.git_repo()
        for files in ([], ["../outside.txt"], ["C:/Windows/win.ini"], [str(repo / "calc.py")]):
            self.assertEqual(self.probe(repo, files)["status"], "invalid_report", files)

    def test_deleted_renamed_and_untracked_files_are_valid(self):
        repo = self.git_repo()
        (repo / "helper.py").write_text("X = 1\n", encoding="utf-8")
        subprocess.run(["git", "-C", str(repo), "add", "helper.py"], check=True)
        subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c",
                        "commit.gpgsign=false", "commit", "-qm", "helper"], check=True)
        (repo / "helper.py").rename(repo / "util.py")  # a rename: helper.py deleted, util.py untracked
        uses_util = {"id": "U1", "text": "util imports", "command": f"{PY} -c \"import util\""}
        res = cf.mutation_probe(repo, "HEAD", ["helper.py", "util.py"], [uses_util], clean_snapshot(repo))  # the tree was clean at start
        self.assertEqual(res["status"], "ran", res)
        self.assertTrue(res["criteria"][0]["discriminates"])
        self.assertEqual(sorted(res["reverted"]), ["helper.py", "util.py"])
        # without the start snapshot, util.py may have predated the Worker: deleting it is no evidence (R2)
        row = self.probe(repo, ["helper.py", "util.py"], [uses_util])["criteria"][0]
        self.assertEqual((row["discriminates"], row["new_files_kept_exit"], row["needs_guard"]), (None, 0, True))

    def test_unreported_changes_are_recorded_for_the_verifier(self):
        repo = self.git_repo({"calc.py": "def add(a, b):\n    return a + b\n", "notes.txt": "n\n"})
        res = self.probe(repo, ["calc.py"])
        self.assertEqual((res["status"], res["unreported_changes"]), ("ran", ["notes.txt"]))

    def test_a_symlink_out_of_the_repository_is_an_invalid_report(self):
        repo = self.git_repo()
        outside = self.tmp / "outside"
        outside.mkdir()
        (outside / "x.py").write_text("x", encoding="utf-8")
        try:
            (repo / "link").symlink_to(outside, target_is_directory=True)
        except OSError as exc:
            self.skipTest(f"cannot create a symlink on this host: {exc}")
        res = self.probe(repo, ["calc.py", "link/x.py"])
        self.assertEqual(res["status"], "invalid_report")
        self.assertIn("symlink", res["reason"])

    def test_mutate_refuses_an_invalid_report_and_writes_nothing(self):
        repo = self.git_repo()
        self.chdir(repo)
        self.assertEqual(self.packet([ADD])[0], 0)
        self.report(1, changed_files=["never_existed.py"])
        self.assertEqual(run("check", self.dir)[0], 0)
        code, _, err = run("mutate", self.dir, "--repo", repo)
        self.assertEqual(code, 2)
        self.assertIn("report-a1.json: changed_files cannot drive the mutation check", err)
        self.assertFalse((self.dir / "mutation-a1.json").exists())
        self.assertEqual(cf.next_action(self.dir)["action"], "run_mutation")


class MutationEvidenceTests(ExecCase):
    """F3: the completion evidence and the `end` output carry per-row mutation outcomes."""

    def complete(self, crit, guard=()):
        repo = self.git_repo()
        self.chdir(repo)
        nonce = self.to_verifier(crit, changed=["calc.py"], repo=repo)
        v = self.verdict_file(1, nonce=nonce, criteria=crit)
        for a in v["command_assessments"]:
            if a["id"] in guard:
                a.update(regression_guard=True, reason="guards it")
        jdump(self.dir / "verdict-a1.json", v)
        code, out, err = self.end_verified()
        self.assertEqual(code, 0, err)
        logged = [json.loads(line) for line in self.log.read_text(encoding="utf-8").splitlines()][-1]["evidence"]["mutation"]
        self.assertEqual(json.loads(out)["mutation"], logged)  # CLI output and stored evidence agree
        return logged

    def test_all_discriminating(self):
        m = self.complete([ADD])
        self.assertEqual((m["outcome"], m["discriminating"], m["needs_regression_guard"], m["guarded"]), ("all_discriminating", 1, 0, []))

    def test_all_inconclusive_is_not_shown_as_clean(self):
        # pass in the real repository (the command check), fail in every copy (no .git there): the review's F1/F3 shape
        fails = [{"id": f"X{i}", "text": "t", "command": f"{PY} -c \"import os, sys; sys.exit(0 if os.path.isdir('.git') else {i})\""}
                 for i in (1, 2)]
        m = self.complete(fails, guard=("X1", "X2"))
        self.assertEqual((m["status"], m["reason"], m["outcome"], m["inconclusive"], m["needs_regression_guard"]),
                         ("ran", "", "inconclusive", 2, 2))

    def test_non_discriminating_needs_and_shows_guards(self):
        m = self.complete([ADD, IMPORTS], guard=("AC2",))
        self.assertEqual((m["outcome"], m["non_discriminating"], m["needs_regression_guard"], m["guarded"]),
                         ("non_discriminating", 1, 1, ["AC2"]))

    def test_summary_states_for_unavailable_and_error(self):
        self.assertEqual(cf.mutation_summary({"status": "unavailable", "reason": "r", "criteria": []})["outcome"], "unavailable")
        self.assertEqual(cf.mutation_summary({"status": "error", "reason": "r", "criteria": []})["outcome"], "error")
        self.assertIsNone(cf.mutation_summary(None))


class DispatchNonceTests(ExecCase):
    """F10: a dispatch record without a nonce is malformed, so no default value can match it."""

    def test_nonce_less_dispatch_record_is_rejected(self):
        nonce = self.to_verifier([{"id": "AC1", "text": "prose"}], stage3=False)
        rec = json.loads((self.dir / "dispatch-a1.json").read_text(encoding="utf-8"))
        rec.pop("nonce")
        jdump(self.dir / "dispatch-a1.json", rec)
        for echoed in ("x", "", None, nonce):
            v = self.verdict_file(1, nonce=echoed, criteria=[{"id": "AC1", "text": "prose"}])
            errors, _ = cf.check_independent_verdict(self.dir, 1, json.loads((self.dir / "packet-a1.json").read_text(encoding="utf-8")), v)
            self.assertIn("dispatch record is malformed or belongs to another task/attempt", errors)


class SecondReviewTests(ExecCase):
    """Regressions from the independent review of 1cc2cbf (R1-R8); each fails against 1cc2cbf."""

    def test_r1_an_aliased_name_cannot_delete_the_real_file_in_the_reverted_copy(self):
        repo = self.git_repo()
        for files in (["calc.py", "CALC.PY"], ["calc.py."], ["CALC.PY"], ["Calc.py"]):
            res = cf.mutation_probe(repo, "HEAD", files, [IMPORTS], clean_snapshot(repo))
            self.assertEqual(res["status"], "invalid_report", (files, res))
        self.assertEqual(cf.mutation_probe(repo, "HEAD", ["calc.py"], [IMPORTS], clean_snapshot(repo))["criteria"][0]["discriminates"], False)

    def test_r2_start_records_untracked_and_ignored_paths_before_any_worker(self):
        repo = self.git_repo()
        fixed = (repo / "calc.py").read_bytes()
        (repo / "calc.py").write_text("def add(a, b):\n    return a - b\n", encoding="utf-8")  # before the Worker
        (repo / ".gitignore").write_text("build/\n.env\n", encoding="utf-8")
        (repo / "settings.py").write_text("S = 1\n", encoding="utf-8")
        (repo / ".env").write_text("K=1\n", encoding="utf-8")
        (repo / "build").mkdir()
        (repo / "build" / "out.py").write_text("", encoding="utf-8")
        snap = cf.start_snapshot(repo)
        self.assertEqual(Path(snap["root"]), repo)
        self.assertIn("settings.py", snap["files"])
        self.assertTrue({".env", "build/"} <= set(snap["ignored"]), snap)
        self.assertIsNone(cf.start_snapshot(self.tmp))  # not a repository: nothing is recorded
        (repo / "calc.py").write_bytes(fixed)  # the Worker's change
        settings = {"id": "S1", "text": "settings import", "command": f"{PY} -c \"import calc, settings\""}
        res = cf.mutation_probe(repo, "HEAD", ["calc.py", "settings.py"], [settings], snap)
        self.assertEqual(res["status"], "invalid_report")  # the Worker never touched settings.py
        self.assertIn("unchanged since `cf.py start`", res["reason"])
        # a pre-existing untracked file the Worker edits cannot make a command discriminate by being deleted
        (repo / "settings.py").write_text("S = 2\n", encoding="utf-8")
        row = cf.mutation_probe(repo, "HEAD", ["calc.py", "settings.py"], [settings], snap)["criteria"][0]
        self.assertEqual((row["discriminates"], row["needs_guard"]), (None, True))
        self.assertIn("settings.py", row["reason"])

    def test_r2_run_mutation_uses_the_start_snapshot_only_for_the_same_repository(self):
        repo = self.git_repo({"calc.py": "def add(a, b):\n    return a + b\n", "extra.py": "X = 1\n"})
        self.chdir(repo)  # cf.py runs in the repository root; the scope gate reads it from there
        crit = [{"id": "AC1", "text": "extra exists", "command": f"{PY} -c \"import extra\""},
                {"id": "AC2", "text": "the change reads clearly"}]
        self.assertEqual(self.packet(crit)[0], 0)
        self.report(1, changed_files=["calc.py", "extra.py"])
        self.assertEqual(run("check", self.dir)[0], 0)
        snap = {"schema": "cf-start-snapshot-2", **clean_snapshot(repo)}
        jdump(self.dir / "start-snapshot.json", {**snap, "root": str(self.tmp)})
        code, _, err = run("mutate", self.dir, "--repo", repo)  # another root's state proves nothing: fail closed
        self.assertEqual(code, 2)
        self.assertIn("for another repository root", err)
        self.assertFalse((self.dir / "mutation-a1.json").exists())
        jdump(self.dir / "start-snapshot.json", {**snap, "root": str(repo)})
        code, out, err = run("mutate", self.dir, "--repo", repo)
        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads(out)["criteria"][0]["discriminates"], True, err)

    def test_r6_a_probe_that_did_not_run_needs_a_guard_on_every_command(self):
        for status in ("error", "unavailable"):
            s = cf.mutation_summary({"status": status, "reason": "r", "criteria": []}, None, {"criteria": [{"command": "x"}] * 2})
            self.assertEqual((s["outcome"], s["needs_regression_guard"]), (status, 2))

    def test_r7_other_spellings_of_the_repository_path_are_not_run(self):
        repo = self.git_repo()
        p = repo.as_posix()
        variants = [p.replace("/", "//"), p.replace("/", "/./", 1), p + "/"]
        if os.name == "nt":
            variants += [str(repo).replace("\\", "\\\\"), str(repo).replace("\\", "\\.\\", 1), str(repo).upper()]
        res = cf.mutation_probe(repo, "HEAD", ["calc.py"], [{"id": f"P{i}", "text": "t", "command": f"echo {v}"}
                                                           for i, v in enumerate(variants)], clean_snapshot(repo))
        for row in res["criteria"]:
            self.assertTrue(row["reason"].startswith("not run"), row)

    def test_r8_quoted_values_slashed_url_passwords_and_non_secrets(self):
        cases = {'DB_PASSWORD="correct horse battery" x': 'DB_PASSWORD="[REDACTED]" x',
                 "API_TOKEN='two words'": "API_TOKEN='[REDACTED]'",
                 "postgres://u:pa%2Fss@host/db": "postgres://u:[REDACTED]@host/db",
                 "MAX_TOKENS=4096 SSH_AUTH_SOCK=/tmp/agent.sock1234": "MAX_TOKENS=4096 SSH_AUTH_SOCK=/tmp/agent.sock1234"}
        with mock.patch.dict(os.environ, {"SSH_AUTH_SOCK": "/tmp/agent.sock1234", "MAX_TOKENS": "40960000"}):
            for text, want in cases.items():
                self.assertEqual(cf._redact(text), want)


class ThirdReviewTests(ExecCase):
    """Regressions from the independent review of b0e4a7d (F1-F7, F9)."""

    def test_f1_a_file_already_deleted_at_start_is_not_the_workers_deletion(self):
        repo = self.git_repo()
        (repo / "calc.py").unlink()  # gone before the run started; the Worker did nothing
        snap = {"head": None, "files": {"calc.py": None}, "ignored": []}
        res = cf.mutation_probe(repo, "HEAD", ["calc.py"], [ADD], snap)
        self.assertEqual(res["status"], "invalid_report", res)
        self.assertIn("unchanged since `cf.py start`", res["reason"])

    def git(self, repo, *a):
        return subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.invalid",
                               "-c", "commit.gpgsign=false", "-c", "protocol.file.allow=always", *a], capture_output=True)

    def clean_repo(self):
        """The fixture repository as it was before the Worker: calc.py back at the base commit."""
        repo = self.git_repo()
        self.git(repo, "checkout", "-q", "--", "calc.py")
        return repo

    def test_f1_a_file_staged_before_start_is_not_the_work_of_an_idle_worker(self):
        repo = self.git_repo()  # the fix is already there ...
        self.git(repo, "add", "calc.py")  # ... and staged when the run starts
        res = cf.mutation_probe(repo, "HEAD", ["calc.py"], [ADD], cf.start_snapshot(repo))
        self.assertEqual(res["status"], "invalid_report", res)
        self.assertIn("unchanged since `cf.py start`", res["reason"])

    def test_f4_a_user_edited_file_the_worker_edits_further_needs_a_guard(self):
        repo = self.git_repo()  # the user's uncommitted edit already fixes add
        snap = cf.start_snapshot(repo)
        (repo / "calc.py").write_text("def add(a, b):\n    return a + b  # worker\n", encoding="utf-8")
        row = cf.mutation_probe(repo, "HEAD", ["calc.py"], [ADD], snap)["criteria"][0]
        self.assertEqual((row["discriminates"], row["needs_guard"]), (None, True), row)

    def test_f2_a_case_only_rename_is_not_a_new_file(self):
        repo = self.clean_repo()
        (repo / "notes.py").write_text("N = 1\n", encoding="utf-8")  # untracked before the Worker
        snap = cf.start_snapshot(repo)
        (repo / "calc.py").rename(repo / "Calc.py")
        res = cf.mutation_probe(repo, "HEAD", ["Calc.py"], [IMPORTS], snap)
        self.assertEqual(res["status"], "invalid_report", res)
        self.assertIn("differs only in letter case", res["reason"])
        (repo / "notes.py").rename(repo / "Notes.py")
        res = cf.mutation_probe(repo, "HEAD", ["Notes.py"], [IMPORTS], snap)
        self.assertEqual(res["status"], "invalid_report", res)
        self.assertIn("unchanged since `cf.py start`", res["reason"])

    def test_f3_a_path_inside_a_submodule_is_an_invalid_report(self):
        repo = self.clean_repo()
        lib = self.tmp / "lib"
        lib.mkdir()
        (lib / "m.py").write_text("M = 1\n", encoding="utf-8")
        for a in (("init", "-q"), ("add", "."), ("commit", "-qm", "lib")):
            self.git(lib, *a)
        added = self.git(repo, "submodule", "add", "-q", lib.as_posix(), "sub")
        if added.returncode != 0:
            self.skipTest(f"git submodule add of a local path failed: {added.stderr.decode(errors='replace')}")
        for committed in (False, True):  # the gitlink only in the index, then also in the base
            if committed:
                self.git(repo, "commit", "-qm", "sub")
            (repo / "sub" / "m.py").write_text("M = 2\n", encoding="utf-8")
            res = cf.mutation_probe(repo, "HEAD", ["sub/m.py"], [IMPORTS])
            self.assertEqual(res["status"], "invalid_report", (committed, res))
            self.assertIn("submodule", res["reason"])

    def test_f7_a_mistyped_base_writes_nothing_and_the_right_one_then_works(self):
        repo = self.git_repo()
        self.chdir(repo)
        crit = [ADD, {"id": "AC2", "text": "the change reads clearly"}]
        self.assertEqual(self.packet(crit)[0], 0)
        self.report(1, changed_files=["calc.py"])
        self.assertEqual(run("check", self.dir)[0], 0)
        code, _, err = run("mutate", self.dir, "--repo", repo, "--base", "HAED")
        self.assertEqual(code, 2)
        self.assertIn("'HAED' is not a commit", err)
        self.assertFalse((self.dir / "mutation-a1.json").exists())
        code, out, err = run("mutate", self.dir, "--repo", repo, "--base", "HEAD")
        self.assertEqual(code, 0, err)
        self.assertTrue(json.loads(out)["criteria"][0]["discriminates"])

    def test_f5_f6_f9_nested_and_escaped_secrets_are_redacted_and_port_urls_are_not(self):
        cases = {'cmd="export API_TOKEN=abcdef123456"': 'cmd="export API_TOKEN=[REDACTED]"',
                 r'TOKEN="ab\"cd tailsecret"': 'TOKEN="[REDACTED]"',
                 "http://localhost:8080/users/@me": "http://localhost:8080/users/@me"}
        for text, want in cases.items():
            self.assertEqual(cf._redact(text), want)

    def test_f9_redaction_of_repeated_url_prefixes_is_not_quadratic(self):
        start = time.monotonic()
        cf._redact("a://b:/" * 20000)
        self.assertLess(time.monotonic() - start, 2)

    def test_the_start_snapshot_lists_only_files_that_differ_from_head(self):
        repo = self.clean_repo()
        for i in range(200):
            (repo / f"f{i}.txt").write_text(f"{i}\n", encoding="utf-8")
        self.git(repo, "add", ".")
        self.git(repo, "commit", "-qm", "many")
        self.assertEqual(cf.start_snapshot(repo)["files"], {})
        (repo / "f7.txt").write_text("edited\n", encoding="utf-8")
        (repo / "f8.txt").unlink()
        (repo / "new.txt").write_text("n\n", encoding="utf-8")
        self.assertEqual(cf.start_snapshot(repo)["files"],
                         {"f7.txt": sha(repo / "f7.txt"), "f8.txt": None, "new.txt": sha(repo / "new.txt")})


if __name__ == "__main__":
    unittest.main()
