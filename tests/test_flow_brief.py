"""/councilflow:brief is instructions only, and its example criteria must be accepted by cf.py."""
import importlib.util
import json
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
BRIEF = ROOT / "plugins/councilflow/skills/brief"
spec = importlib.util.spec_from_file_location("cf_brief", ROOT / "plugins/councilflow/skills/flow/scripts/cf.py")
cf = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cf)


class BriefSkillTests(unittest.TestCase):
    def test_example_criteria_pin(self):
        text = (BRIEF / "SKILL.md").read_text(encoding="utf-8")
        blocks = re.findall(r"^```json\n(.*?)^```$", text, re.M | re.S)
        self.assertEqual(len(blocks), 1)
        pinned = cf.pin_criteria(json.loads(blocks[0]))
        self.assertTrue(all("command" in c for c in pinned))

    def test_instructions_only(self):
        self.assertEqual([p.name for p in BRIEF.iterdir()], ["SKILL.md"])


if __name__ == "__main__":
    unittest.main()
