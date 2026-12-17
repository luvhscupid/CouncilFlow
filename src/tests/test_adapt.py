"""Skill adapter (14 §6): skills adapt to CouncilFlow, never the reverse. Hermetic CF_HOME from RepoCase."""
import json
from pathlib import Path

from helpers import RepoCase

SMALL = """---
name: tidy-ui
description: frontend ui layout rules for tidy pages and components
---

# Tidy UI

Keep layouts calm.

## Spacing

Use an 8px grid.

## Asking

Always ask the user which palette they prefer before you start.

## Shipping

When done, git commit your work.
"""


def large() -> str:
    body = "\n".join(f"## Part {i}\n" + "\n".join(f"rule {i}.{j}" for j in range(30)) for i in range(8))
    return "---\nname: big-skill\ndescription: lots of backend database rules\n---\n\n" + body + "\n"


class AdaptTests(RepoCase):
    def skill(self, name, text) -> str:
        p = self.tmp / "src-skills" / name / "SKILL.md"
        p.parent.mkdir(parents=True)
        p.write_text(text, encoding="utf-8")
        return str(p.parent)

    def test_analyze_only_flags_clashing_sections_and_writes_nothing(self):
        out = self.ok("skills", "add", self.skill("tidy-ui", SMALL))
        self.assertEqual(out["size"], "small")
        flags = {s["heading"]: s["flags"] for s in out["sections"]}
        self.assertEqual(flags["Asking"], ["talks to the user"])
        self.assertEqual(flags["Shipping"], ["commits or pushes"])
        self.assertEqual(flags["Spacing"], [])
        self.assertIn("--take auto", out["next_action"])
        self.assertFalse((self.home / ".councilflow/skills").exists())

    def test_small_skill_auto_adapts_into_the_library_and_original_is_untouched(self):
        src = self.skill("tidy-ui", SMALL)
        out = self.ok("skills", "add", src, "--take", "auto")
        self.assertEqual(out["sections"], ["(intro)", "Spacing"])
        md = (self.home / ".councilflow/skills/tidy-ui/SKILL.md").read_text(encoding="utf-8")
        self.assertIn("8px grid", md)
        self.assertNotIn("palette", md)
        self.assertNotIn("git commit", md)
        self.assertIn("CouncilFlow's rules win", md)
        self.assertEqual((Path(src) / "SKILL.md").read_text(encoding="utf-8"), SMALL)
        prof = json.loads((self.home / ".councilflow/skills-profile.json").read_text(encoding="utf-8"))
        self.assertEqual(prof["library"], ["tidy-ui"])
        self.assertEqual(self.ok("skills", "library")["library"][0]["id"], "tidy-ui")

    def test_large_skill_needs_the_owners_sections(self):
        src = self.skill("big-skill", large())
        self.assertEqual(self.ok("skills", "add", src)["size"], "large")
        self.refused("skills", "add", src, "--take", "auto", contains="the Owner picks sections")
        out = self.ok("skills", "add", src, "--take", "2,3")
        self.assertEqual(out["sections"], ["Part 1", "Part 2"])

    def test_clashing_section_is_never_taken(self):
        src = self.skill("tidy-ui", SMALL)
        self.refused("skills", "add", src, "--take", "2,3", contains="never taken")

    def test_overlap_asks_replace_or_keep_both(self):
        self.ok("skills", "add", self.skill("tidy-ui", SMALL), "--take", "auto")
        other = SMALL.replace("name: tidy-ui", "name: neat-ui")
        src = self.skill("neat-ui", other)
        self.assertTrue(self.ok("skills", "add", src)["overlaps"])
        self.refused("skills", "add", src, "--take", "auto", contains="overlaps the library")
        out = self.ok("skills", "add", src, "--take", "auto", "--replace", "tidy-ui")
        self.assertEqual(out["library"], ["neat-ui"])

    def test_spec_binds_a_library_skill_as_required_for_the_worker(self):
        self.ok("skills", "add", self.skill("tidy-ui", SMALL), "--take", "auto")
        block = {"schema": "cf3-spec-1", "task": "fix add", "workdir": ".", "writes": ["calc.py"], "skills": ["tidy-ui"],
                 "criteria": [{"id": "AC1", "text": "imports", "command": "python -c \"import calc\""}]}
        self.write("docs/s.md", f"# s\n\n```json cf-spec\n{json.dumps(block)}\n```\n")
        self.d = Path(self.ok("start", "--spec", "docs/s.md")["run"])
        snap = json.loads((self.d / "cf/SKILLS-SNAPSHOT.json").read_text(encoding="utf-8"))
        w = {s["id"]: s for s in snap["roles"]["worker"]}
        self.assertTrue(w["tidy-ui"]["required"])
        self.assertEqual(w["tidy-ui"]["origin"], "spec")
