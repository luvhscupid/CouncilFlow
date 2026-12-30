"""`--reset` puts back only what the packets list, copies it first and says what it did (council review, Dec 30 2026, 1)."""
from __future__ import annotations

import json
import os
from pathlib import Path
import unittest
from unittest import mock

from helpers import BUGGY, CRITERIA, FIXED, WRONG, RepoCase

from councilflow import recovery, snapshot
from councilflow.snapshot import index_entries
from councilflow.state import Refused

PLAN = {"schema": "cf3-plan-1", "attempt": 1, "summary": "s", "risks": [], "issues": [], "findings": []}


class ResetTouchesOnlyThePacketsFiles(RepoCase):
    def interrupted(self, writes=("calc.py",)):
        self.packet(writes=writes)
        self.write("calc.py", "def add(a, b):\n    return a +")

    def pause(self):
        self.ok("pause", self.d, "--reason", "died", "--interrupted", "worker")

    def reset(self) -> dict:
        self.pause()
        return self.ok("resume", self.d, "--decision", "retry", "--reset").get("reset", {})

    def read(self, name) -> str:
        return (self.repo / name).read_text(encoding="utf-8")

    def test_the_persons_new_file_and_edit_stay(self):
        self.write("notes.md", "mine\n")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "notes")
        self.start()
        self.interrupted()
        self.write("ideas.txt", "a new idea\n")
        self.write("notes.md", "mine, edited during the run\n")
        out = self.reset()
        self.assertEqual(self.read("ideas.txt"), "a new idea\n")
        self.assertEqual(self.read("notes.md"), "mine, edited during the run\n")
        self.assertEqual(self.read("calc.py"), BUGGY)
        self.assertEqual(out["restored"], ["calc.py"])
        self.assertEqual(out["left_alone"], ["ideas.txt", "notes.md"])

    def test_ignored_files_from_before_the_run_survive_a_gitignore_change(self):
        self.write(".gitignore", "node_modules/\n.env*\ndata/\n")
        self.git("commit", "-qam", "ignore data")
        self.write("data/shop.db", "customers")
        self.start()
        self.interrupted(writes=("calc.py", ".gitignore"))
        self.write(".gitignore", "node_modules/\n")
        self.assertEqual(self.reset()["restored"], [".gitignore", "calc.py"])
        self.assertEqual(self.read("data/shop.db"), "customers")

    def test_a_listed_file_that_was_ignored_at_the_start_is_never_deleted(self):
        """cf has no start content for an ignored file, so it can't tell the person's data from the Worker's."""
        self.write(".gitignore", "node_modules/\n.env*\ndata/\n")
        self.git("commit", "-qam", "ignore data")
        self.write("data/shop.db", "customers")
        self.start()
        self.interrupted(writes=("calc.py", ".gitignore", "data/shop.db"))
        self.write(".gitignore", "node_modules/\n")
        self.write("data/shop.db", "changed")
        out = self.reset()
        self.assertEqual(self.read("data/shop.db"), "changed")
        self.assertIn("data/shop.db", out["left_alone"])

    def test_a_copy_of_everything_it_changes_is_kept_first(self):
        self.write("calc.py", BUGGY + "# my own line\n")
        self.start()
        self.packet(writes=("calc.py", "new.py"))
        self.write("calc.py", WRONG)
        self.write("new.py", "x = 1\n")
        self.git("add", "new.py")
        out = self.reset()
        self.assertEqual(self.read("calc.py"), BUGGY + "# my own line\n")
        self.assertFalse((self.repo / "new.py").exists())
        copy = Path(out["copy"])
        self.assertTrue(copy.is_relative_to(self.d))
        self.assertEqual((copy / "files/calc.py").read_text(encoding="utf-8"), WRONG)
        self.assertEqual((copy / "files/new.py").read_text(encoding="utf-8"), "x = 1\n")
        self.assertTrue((copy / "index").is_file())

    def test_files_from_every_packet_are_reset(self):
        self.start()
        self.packet(writes=("calc.py", "extra.py"))
        self.write("extra.py", "x = 1\n")
        self.write("calc.py", WRONG)
        self.report()
        self.ok("check", self.d)
        self.ok("dispatch", self.d)
        self.assertEqual(self.save_verdict(self.verdict_obj(outcome="FAIL"))[0], 0)
        self.assertEqual(self.ok("retry", self.d, "--reset")["reset"]["restored"], ["calc.py", "extra.py"])
        self.assertFalse((self.repo / "extra.py").exists())

    def test_what_the_person_staged_stays_staged(self):
        self.start()
        self.interrupted()
        self.write("mine.txt", "staged by me\n")
        self.git("add", "calc.py", "mine.txt")
        self.reset()
        entries = {e[3]: e for e in index_entries(self.repo)}
        self.assertIn("mine.txt", entries)
        self.assertEqual(self.git("diff", "--cached", "--name-only").split(), ["mine.txt"])

    def test_a_name_with_brackets_restores_only_that_file(self):
        self.write("pages/[id].tsx", "start\n")
        self.write("pages/i.tsx", "start\n")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "pages")
        self.start()
        self.interrupted(writes=("calc.py", "pages/[id].tsx"))
        self.write("pages/[id].tsx", "worker\n")
        self.write("pages/i.tsx", "mine\n")
        self.reset()
        self.assertEqual((self.read("pages/[id].tsx"), self.read("pages/i.tsx")), ("start\n", "mine\n"))

    @unittest.skipIf(os.name == "nt", "making a symlink needs extra rights on Windows")
    def test_a_file_replaced_by_a_link_does_not_write_through_it(self):
        outside = self.tmp / "outside.txt"
        outside.write_text("not yours\n", encoding="utf-8")
        self.write("calc.py", BUGGY + "# mine\n")  # dirty at the start, so cf writes the start content itself
        self.start()
        self.packet()
        (self.repo / "calc.py").unlink()
        (self.repo / "calc.py").symlink_to(outside)
        self.reset()
        self.assertEqual(outside.read_text(encoding="utf-8"), "not yours\n")
        self.assertEqual(self.read("calc.py"), BUGGY + "# mine\n")
        self.assertFalse((self.repo / "calc.py").is_symlink())

    def test_a_failed_reset_changes_nothing(self):
        """The start content was too large to keep: refused before anything is written."""
        self.write("calc.py", BUGGY + "# mine\n")
        with mock.patch.object(snapshot, "START_FILE_CAP", 5):
            self.start()
        self.packet(writes=("calc.py", "new.py"))
        self.write("calc.py", WRONG)
        self.write("new.py", "x = 1\n")
        self.pause()
        self.refused("resume", self.d, "--decision", "retry", "--reset", contains="nothing was changed")
        self.assertEqual((self.read("calc.py"), self.read("new.py")), (WRONG, "x = 1\n"))

    def test_a_reset_that_breaks_halfway_is_rolled_back(self):
        self.start()
        self.packet(writes=("calc.py", "new.py"))
        self.write("calc.py", WRONG)
        self.write("new.py", "x = 1\n")
        self.git("add", "new.py")
        before = index_entries(self.repo)
        self.pause()
        with mock.patch.object(recovery, "restore_index", side_effect=Refused("boom")):
            self.refused("resume", self.d, "--decision", "retry", "--reset", contains="boom")
        self.assertEqual((self.read("calc.py"), self.read("new.py")), (WRONG, "x = 1\n"))
        self.assertEqual(index_entries(self.repo), before)

    def test_the_lead_is_told_what_a_reset_undoes(self):
        self.start()
        self.interrupted()
        self.pause()
        text = self.ok("next", self.d)["next_action"]
        self.assertIn("--reset", text)
        self.assertIn("copy", text)
        lead = (Path(__file__).resolve().parents[1] / "councilflow/templates/lead.SKILL.md").read_text(encoding="utf-8")
        self.assertNotIn("(restore the start content after an interrupted Worker)", lead)

    def test_files_left_alone_are_named_in_the_next_step(self):
        self.start()
        self.interrupted()
        self.write("stray.py", "from the dead Worker?\n")
        self.pause()
        out = self.ok("resume", self.d, "--decision", "retry", "--reset")
        self.assertIn("stray.py", json.dumps(out["reset"]))
        self.assertIn("stray.py", out["next_action"])

    def test_undo_is_still_possible_when_the_run_is_given_up(self):
        self.start(CRITERIA, "--max-attempts", "1")
        self.to_dispatch(code=WRONG)
        self.assertEqual(self.save_verdict(self.verdict_obj(outcome="FAIL"))[0], 0)
        self.write("mine.txt", "mine\n")
        out = self.ok("end", self.d, "--outcome", "escalated", "--reset")
        self.assertEqual(out["reset"]["restored"], ["calc.py"])
        self.assertEqual(self.read("calc.py"), BUGGY)
        self.assertEqual(self.read("mine.txt"), "mine\n")

    def test_giving_up_names_the_edits_that_stay(self):
        self.start(CRITERIA, "--max-attempts", "1")
        self.to_dispatch(code=WRONG)
        self.assertEqual(self.save_verdict(self.verdict_obj(outcome="FAIL"))[0], 0)
        self.assertIn("--reset", self.ok("next", self.d)["next_action"])
        out = self.ok("end", self.d, "--outcome", "escalated")
        self.assertEqual(out["still_changed"], ["calc.py"])

    def test_verified_cannot_be_combined_with_reset(self):
        self.verified_run()
        self.refused("end", self.d, "--outcome", "verified", "--reset", contains="--reset")
        self.assertEqual(self.read("calc.py"), FIXED)


if __name__ == "__main__":
    unittest.main()
