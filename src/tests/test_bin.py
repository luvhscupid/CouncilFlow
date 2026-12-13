"""OD-2 bin/: cf trash, cf tidy, cf empty-bin (M5)."""
from __future__ import annotations

import os
import time
import unittest

from helpers import RepoCase


class Bin(RepoCase):
    def test_trash_only_closed_runs(self):
        self.start()
        self.refused("trash", self.d, contains="only a closed run")
        self.ok("end", self.d, "--outcome", "abandoned")
        out = self.ok("trash", self.d)
        self.assertTrue(out["moved"].startswith(".councilflow/bin/"))
        self.assertFalse(self.d.exists())
        self.assertTrue((self.repo / out["moved"] / "ledger.jsonl").is_file())
        self.assertNotIn(self.d.name, (self.repo / ".councilflow/lib/index.md").read_text(encoding="utf-8"))

    def test_tidy_proposes_then_moves_with_yes(self):
        self.start()
        self.ok("end", self.d, "--outcome", "abandoned")
        old = time.time() - 40 * 86400
        os.utime(self.d / "ledger.jsonl", (old, old))
        self.write(".councilflow/lib/runs/stray.txt", "x")
        out = self.ok("tidy")
        self.assertEqual(sorted(f["why"][:9] for f in out["proposed"]), ["abandoned", "not a run"])
        self.assertTrue(self.d.exists())  # nothing moves without --yes
        self.assertEqual(len(self.ok("tidy", "--yes")["moved"]), 2)
        self.assertFalse(self.d.exists())

    def test_empty_bin_needs_yes(self):
        self.start()
        self.ok("end", self.d, "--outcome", "escalated")
        self.ok("trash", self.d)
        self.assertEqual(len(self.ok("empty-bin")["would_delete"]), 1)
        self.assertTrue((self.repo / ".councilflow/bin").is_dir())
        self.ok("empty-bin", "--yes")
        self.assertFalse((self.repo / ".councilflow/bin").exists())


if __name__ == "__main__":
    unittest.main()
