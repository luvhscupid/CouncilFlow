"""CF31-002: a skill id can never place files outside the skill library; a rejection writes nothing."""
import hashlib
import os
from pathlib import Path

from helpers import RepoCase
from test_adapt import SMALL


def tree(p: Path) -> dict:
    return {str(f.relative_to(p)): hashlib.sha256(f.read_bytes()).hexdigest() for f in sorted(p.rglob("*")) if f.is_file()}


class SkillIdBoundaryTests(RepoCase):
    def skill(self, name="tidy-ui", text=SMALL) -> str:
        p = self.tmp / "src-skills" / name / "SKILL.md"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
        return str(p.parent)

    def rejected(self, src, *flags):
        before = tree(self.home)
        self.refused("skills", "add", src, "--take", "auto", *flags, contains="invalid")
        self.assertEqual(tree(self.home), before)

    def test_dotdot_id_rejected_before_any_write(self):
        self.rejected(self.skill(), "--name", "..")
        self.assertFalse((self.home / ".councilflow" / "SKILL.md").exists())

    def test_dot_id_rejected(self):
        self.rejected(self.skill(), "--name", ".")

    def test_frontmatter_name_dotdot_rejected(self):
        self.rejected(self.skill("evil", SMALL.replace("name: tidy-ui", "name: ..")))

    def test_invalid_forms_rejected(self):
        src = self.skill()
        # --name "" means "use the skill's own name", so it is not an empty id
        for bad in ("a/b", "a\\b", "x" * 65, "..."):
            with self.subTest(bad=bad):
                self.rejected(src, "--name", bad)

    def test_valid_ids_still_accepted(self):
        src = self.skill()
        for ok in ("tidy-ui", "a.b_c-1", "Skill_2"):
            with self.subTest(ok=ok):
                out = self.ok("skills", "add", src, "--take", "auto", "--name", ok, "--keep-both")
                self.assertEqual(out["added"], ok)
                self.assertTrue((self.home / ".councilflow" / "skills" / ok / "SKILL.md").is_file())

    def test_symlinked_destination_rejected(self):
        outside = self.tmp / "outside"
        outside.mkdir()
        lib = self.home / ".councilflow" / "skills"
        lib.mkdir(parents=True)
        try:
            os.symlink(outside, lib / "linked", target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("symlinks unavailable")
        self.rejected(self.skill(), "--name", "linked")
        self.assertEqual(list(outside.iterdir()), [])

    def test_symlinked_library_root_is_the_boundary(self):
        real = self.tmp / "real-skills"
        real.mkdir()
        (self.home / ".councilflow").mkdir()
        try:
            os.symlink(real, self.home / ".councilflow" / "skills", target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("symlinks unavailable")
        self.ok("skills", "add", self.skill(), "--take", "auto")
        self.assertTrue((real / "tidy-ui" / "SKILL.md").is_file())
