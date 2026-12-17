"""Core library for the ceremony cuts: folder globs, check scripts, orphan-artifact check, hashed nonce."""
import json

from helpers import RepoCase
from councilflow import gates, spec, state
from councilflow.state import Refused, Tampered, sha


def spec_md(writes=("calc.py",), criteria=None, blocks=(), **extra) -> str:
    crit = criteria or [{"id": "AC1", "text": "add returns the sum", "script": "AC1.py"}]
    block = {"schema": "cf3-spec-1", "task": "t", "workdir": ".", "criteria": crit, "writes": list(writes), **extra}
    fences = "".join(f"\n```python cf-check {k}\n{v}```\n" for k, v in blocks)
    return f"# S\n\n```json cf-spec\n{json.dumps(block)}\n```\n{fences}"


OK_BLOCKS = [("AC1", "import sys\nsys.exit(0)\n")]


class ExpandTests(RepoCase):
    def setUp(self):
        super().setUp()
        self.write("docs/a.md", "a")
        self.write("docs/b.md", "b")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "docs")
        self.write("docs/c.md", "c")  # untracked

    def parsed(self, writes, **kw):
        crit = [{"id": "AC1", "text": "x", "command": "true"}]
        return spec.parse(spec_md(writes, crit, **kw))

    def test_expands_tracked_and_untracked(self):
        sp = self.parsed(["docs/**", "calc.py"])
        found = spec.expand(self.repo, sp)
        self.assertEqual(sp["writes"], ["calc.py", "docs/a.md", "docs/b.md", "docs/c.md"])
        self.assertEqual(len(found["docs/**"]), 3)
        self.assertEqual(len(found), 1)
        self.write("docs/late.md", "x")
        self.assertNotIn("docs/late.md", sp["writes"])

    def test_empty_refused(self):
        with self.assertRaises(Refused) as cm:
            spec.expand(self.repo, self.parsed(["empty/**"]))
        self.assertIn("matches no files", str(cm.exception))

    def test_cap(self):
        old, spec.EXPAND_CAP = spec.EXPAND_CAP, 2
        self.addCleanup(setattr, spec, "EXPAND_CAP", old)
        with self.assertRaises(Refused) as cm:
            spec.expand(self.repo, self.parsed(["docs/**"]))
        self.assertIn("--allow-large-expansion", str(cm.exception))
        self.assertEqual(len(spec.expand(self.repo, self.parsed(["docs/**"]), allow_large=True)["docs/**"]), 3)

    def test_other_wildcards_refused(self):
        for w in ("docs/*", "**", "docs/**/x", "docs/**x"):
            with self.assertRaises(Refused, msg=w) as cm:
                self.parsed([w])
            self.assertIn("only a trailing /** folder glob", str(cm.exception))

    def test_slice_writes_expanded(self):
        sl = [{"slice_id": "s1", "goal": "g", "writes": ["docs/**"], "criteria": ["AC1"]}]
        sp = self.parsed(["docs/**"], slices=sl)
        spec.expand(self.repo, sp)
        self.assertEqual(sp["slices"][0]["writes"], ["docs/a.md", "docs/b.md", "docs/c.md"])


class ScriptSpecTests(RepoCase):
    def refused(self, text, contains):
        with self.assertRaises(Refused) as cm:
            spec.parse(text)
        self.assertIn(contains, str(cm.exception))

    def test_valid(self):
        sp = spec.parse(spec_md(blocks=OK_BLOCKS))
        self.assertEqual(sp["scripts"], {"AC1.py": "import sys\nsys.exit(0)\n"})
        self.assertEqual(list(spec.script_files(sp)), ["checks/AC1.py"])
        c = spec.script_criteria(sp, self.tmp / "checks")[0]
        self.assertIn("AC1.py", c["command"])
        self.assertIn("checks", c["command"])
        self.assertEqual(c["script_sha256"], sha(b"import sys\nsys.exit(0)\n"))
        self.assertNotIn("command", sp["criteria"][0])

    def test_refusals(self):
        both = [{"id": "AC1", "text": "x", "command": "true", "script": "AC1.py"}]
        self.refused(spec_md(criteria=both, blocks=OK_BLOCKS), "use command or script, not both")
        wrong = [{"id": "AC1", "text": "x", "script": "other.py"}]
        self.refused(spec_md(criteria=wrong, blocks=OK_BLOCKS), "script must be named AC1.py")
        self.refused(spec_md(), "script criterion has no python cf-check AC1 block")
        self.refused(spec_md(blocks=OK_BLOCKS + [("AC9", "x\n")]), "block for AC9 has no script criterion")
        self.refused(spec_md(blocks=OK_BLOCKS * 2), "duplicate")
        self.refused(spec_md(blocks=[("AC1", "  \n")]), "blank")


class OrphanTests(RepoCase):
    def test_stray_role_file_is_tampered(self):
        self.start()
        state.verify(self.d)
        (self.d / "outbox").mkdir()
        (self.d / "outbox" / "x.json").write_text("{}", encoding="utf-8")
        state.verify(self.d)
        (self.d / "verifier").mkdir(exist_ok=True)
        (self.d / "verifier" / "VERDICT-1.json").write_text("{}", encoding="utf-8")
        with self.assertRaises(Tampered) as cm:
            state.verify(self.d)
        self.assertIn("verifier/VERDICT-1.json", str(cm.exception))

    def test_old_run_not_flagged(self):
        self.start()
        run = json.loads((self.d / "run.json").read_text(encoding="utf-8"))
        self.assertTrue(state.cf_since(run, (3, 1)))
        self.assertFalse(state.cf_since({"cf_version": "3.0.9"}, (3, 1)))
        self.assertTrue(state.cf_since({"cf_version": "3.1.0.dev0"}, (3, 1)))


class NonceTests(RepoCase):
    def test_nonce_ok(self):
        h = {"nonce_sha256": sha(b"abc")}
        self.assertTrue(gates.nonce_ok({"nonce": "abc"}, h))
        self.assertTrue(gates.nonce_ok({"nonce": "abc"}, {"nonce": "abc"}))
        self.assertFalse(gates.nonce_ok({"nonce": sha(b"abc")}, h))
        self.assertFalse(gates.nonce_ok({"nonce": "abd"}, h))
