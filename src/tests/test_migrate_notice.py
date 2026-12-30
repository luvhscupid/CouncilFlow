"""The move to Cupid.js is paused: nobody is sent to something they can't install (council review, Dec 30 2026, 5)."""
import re
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from councilflow.adapters.claude_code import ClaudeCode  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
CUPID = "https://github.com/luvhscupid/cupid.js"


class MigrateNotice(unittest.TestCase):
    def test_no_mode_reminds_anyone_to_move(self):
        with tempfile.TemporaryDirectory() as t:
            files, _ = ClaudeCode().files(Path(t), "user", {})
        for p, text in files.items():
            self.assertNotIn("Cupid.js", text, p)
            self.assertNotIn("MIGRATE.md", text, p)

    def test_the_guide_says_paused_and_turns_old_reminders_off(self):
        """Installed copies read this page live, so it has to help an agent that was told to follow it."""
        guide = (ROOT / "MIGRATE.md").read_text(encoding="utf-8")
        self.assertIn("paused", guide.splitlines()[0])
        self.assertIn(CUPID, guide)
        self.assertIn("~/.councilflow/no-migrate", guide)
        self.assertIn("Install nothing", guide)

    def test_neither_page_has_a_command_that_installs_cupid(self):
        for name in ("MIGRATE.md", "README.md"):
            text = (ROOT / name).read_text(encoding="utf-8")
            self.assertIsNone(re.search(r"claude plugin|marketplace add|move me to", text), name)
        self.assertIn("paused", (ROOT / "README.md").read_text(encoding="utf-8")[:600])


if __name__ == "__main__":
    unittest.main()
