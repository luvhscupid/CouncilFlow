"""s3: generated host text, templates, criteria skill and docs carry the outbox, nonce-hash and script wording."""
from pathlib import Path
import unittest

from helpers import RepoCase

from councilflow.adapters.claude_code import ClaudeCode
from councilflow.adapters.codex import Codex

ROOT = Path(__file__).resolve().parents[2]
TPL = ROOT / "src/councilflow/templates"
DOCS = ROOT / "lib/docs/councilflow-3.0"


def read(p: Path) -> str:
    return p.read_text(encoding="utf-8")


def texts(files: dict, name: str) -> str:
    return "\n".join(t for p, t in files.items() if p.name == name or p.parent.name == name)


class HostTests(RepoCase):
    def test_claude_code_planner_and_verifier_write_only_their_outbox(self):
        files, _ = ClaudeCode().files(self.home, "user", {}, self.repo)
        tools = lambda role: next(l for l in texts(files, f"cf-{role}.md").splitlines() if l.startswith("tools:"))
        self.assertIn("Write", tools("verifier"))
        # Owner decision 2026-12-15 (think/exec redesign): the Planner writes its cf3-think-1 JSON to the outbox,
        # by contract the only file it may write; it still cannot edit files in place or run commands.
        self.assertIn("Write", tools("planner"))
        self.assertNotIn("Edit", tools("planner"))
        self.assertNotIn("Bash", tools("planner"))
        planner = texts(files, "cf-planner.md")
        self.assertIn("Never edit repository files", planner)
        self.assertIn("the only file you may write", planner)
        self.assertIn("outbox", texts(files, "councilflow"))

    def test_codex_verifier_is_read_only_by_contract_with_outbox(self):
        files, _ = Codex().files(self.home, "user", {}, self.repo)
        v = texts(files, "cf_verifier.toml")
        self.assertIn("read-only by contract", v)
        self.assertIn("outbox", v)


class TemplateTests(unittest.TestCase):
    def test_outbox_wording(self):
        for f in ("worker.md", "verifier.md", "lead.SKILL.md", "exec.SKILL.md"):
            self.assertIn("outbox", read(TPL / f), f)
        for f in ("worker.md", "verifier.md"):
            self.assertIn("saved <path>", read(TPL / f), f)

    def test_no_from_for_report_and_verdict(self):
        for f in ("lead.SKILL.md", "exec.SKILL.md"):
            t = read(TPL / f)
            self.assertNotIn("--kind report --from", t, f)
            self.assertNotIn("--kind verdict --from", t, f)

    def test_script_and_glob_guidance(self):
        think = read(TPL / "think.SKILL.md")
        self.assertIn("cf-check", think)
        self.assertIn("/**", think)
        self.assertIn("cf-check", read(ROOT / "src/councilflow/builtin_skills/cf-criteria-discipline/SKILL.md"))


class DocsTests(unittest.TestCase):
    def test_docs(self):
        spec = read(DOCS / "05-spec.md")
        self.assertIn("nonce_sha256", spec)
        self.assertIn("<run>/outbox/", spec)
        self.assertIn("outbox/", read(DOCS / "02-architecture.md"))
        self.assertIn("chooses the outbox path", read(DOCS / "12-owner-additions.md"))


if __name__ == "__main__":
    unittest.main()
