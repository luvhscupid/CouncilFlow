import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from councilflow.adapters.claude_code import MIGRATE_URL, ClaudeCode  # noqa: E402


class MigrateNotice(unittest.TestCase):
    def test_reminder_is_in_every_mode_and_can_be_turned_off(self):
        with tempfile.TemporaryDirectory() as t:
            files, _ = ClaudeCode().files(Path(t), "user", {})
        for name in ("councilflow", "cf-think", "cf-exec", "cf-read"):
            text = files[Path(t) / ".claude/skills" / name / "SKILL.md"]
            self.assertIn(MIGRATE_URL, text)
            self.assertIn("~/.councilflow/no-migrate", text)

    def test_guide_exists_and_names_the_same_switch(self):
        guide = Path(__file__).resolve().parents[2] / "MIGRATE.md"
        self.assertIn("~/.councilflow/no-migrate", guide.read_text(encoding="utf-8"))
        self.assertIn(MIGRATE_URL, guide.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
