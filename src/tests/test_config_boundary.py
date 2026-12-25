"""CF31-007: only `cf init`, `cf skills add --take` and `cf adapter install|uninstall` write global configuration."""
import hashlib
import json
from pathlib import Path
from unittest import mock

from helpers import FIXED, RepoCase
from councilflow.adapters.claude_code import ClaudeCode  # noqa: E402
from test_adapt import SMALL  # noqa: E402
from test_spec import spec_md  # noqa: E402


def tree(p: Path) -> dict:
    return {str(f.relative_to(p)): hashlib.sha256(f.read_bytes()).hexdigest() for f in sorted(p.rglob("*")) if f.is_file()}


class GlobalConfigBoundaryTests(RepoCase):
    def skill_src(self) -> str:
        p = self.tmp / "src-skills" / "tidy-ui" / "SKILL.md"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(SMALL, encoding="utf-8")
        return str(p.parent)

    def test_passive_commands_leave_global_home_untouched(self):
        before = tree(self.home)
        src = self.tmp / "spec-in.md"
        src.write_text(spec_md(), encoding="utf-8")
        self.write("calc.py", FIXED)
        self.ok("think", "save", "--from", str(src), "--to", "docs/specs/fix.md", "--kind", "spec")
        out = self.ok("review", "start", "docs/specs/fix.md")
        disp = json.loads((Path(out["review"]) / "REVIEW.json").read_text(encoding="utf-8"))
        verdict = {"schema": "cf3-verdict-1", "attempt": 1, "nonce": disp["nonce"], "outcome": "FAIL",
                   "criteria": [{"id": c["id"], "result": "fail", "basis": "x"} for c in disp["criteria"]],
                   "command_meaningfulness": [], "issues": [], "findings": []}
        self.ok("review", "verdict", out["review"], "--from", self.jfile("v.json", verdict))
        self.ok("start", "--spec", "docs/specs/fix.md")
        self.cf("doctor")
        self.ok("skills", "list")
        self.ok("skills", "library")
        self.ok("skills", "add", self.skill_src())  # analyze only: no --take
        self.assertEqual(tree(self.home), before)

    def test_init_writes_documented_global_paths(self):
        with mock.patch.object(ClaudeCode, "detect", return_value=True):
            self.ok("init", "--non-interactive", "--yes", "--host", "claude-code", "--work", "backend")
            profile = self.home / ".councilflow" / "skills-profile.json"
            self.assertTrue(profile.is_file())
            self.ok("init", "--non-interactive", "--yes", "--host", "claude-code", "--work", "backend")
        self.assertTrue(profile.with_name(profile.name + ".bak").is_file())

    def test_skills_add_take_writes_documented_global_paths(self):
        profile = self.home / ".councilflow" / "skills-profile.json"
        profile.parent.mkdir(parents=True)
        profile.write_text(json.dumps({"schema": "cf-skills-profile-1", "roles": {}, "library": ["older"]}), encoding="utf-8")
        self.ok("skills", "add", self.skill_src(), "--take", "auto")
        self.assertTrue((self.home / ".councilflow" / "skills" / "tidy-ui" / "SKILL.md").is_file())
        self.assertEqual(json.loads(profile.read_text(encoding="utf-8"))["library"], ["older", "tidy-ui"])

    def test_adapter_install_writes_only_target(self):
        before, target = tree(self.home), self.tmp / "target"
        target.mkdir()
        self.ok("adapter", "install", "--host", "claude-code", "--target", str(target))
        self.assertTrue(tree(target))
        self.assertEqual(tree(self.home), before)
