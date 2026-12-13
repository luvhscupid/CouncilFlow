"""M7: sequential slices. Each slice gates its own criteria and writes; integration gates everything at the end."""
import json
import unittest

from helpers import PY, RepoCase

CRIT = [{"id": f"AC{i}", "text": f"{m}.f() returns {i}",
         "command": PY + f" -c \"import {m}, sys; sys.exit(0 if {m}.f() == {i} else 1)\""}
        for i, m in ((1, "a"), (2, "b"), (3, "c"))]
SLICES = [{"slice_id": "s1", "goal": "a.f", "writes": ["a.py"], "criteria": ["AC1"]},
          {"slice_id": "s2", "goal": "b.f", "writes": ["b.py"], "depends_on": ["s1"], "criteria": ["AC2"]},
          {"slice_id": "s3", "goal": "c.f", "writes": ["c.py"], "depends_on": ["s2"], "criteria": ["AC3"]}]


class SliceTests(RepoCase):
    def setUp(self):
        super().setUp()
        for m in "abc":
            self.write(f"{m}.py", "def f():\n    return 0\n")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "stubs")
        self.start(CRIT)

    def slices(self, items=SLICES, expect_ok=True):
        args = ("save-json", self.d, "--kind", "slices", "--from",
                self.jfile("slices.json", {"schema": "cf3-slices-1", "attempt": 1, "slices": items}))
        return self.ok(*args) if expect_ok else self.cf(*args)

    def attempt(self, n, writes, crit, edits, outcome="PASS"):
        self.packet(n, writes=writes)
        for name, text in edits.items():
            self.write(name, text)
        self.report(n, changed=tuple(edits))
        self.ok("check", self.d)
        self.ok("dispatch", self.d)
        code, out = self.save_verdict(self.verdict_obj(n, outcome, criteria=crit), f"v{n}.json")
        self.assertEqual(code, 0, out)

    def ret(self, i):
        return f"def f():\n    return {i}\n"

    def test_three_slices_then_integration_end_verified(self):
        self.slices()
        self.assertIn("slice s1 (1/4", self.ok("next", self.d)["next_action"])
        for i, m in ((1, "a"), (2, "b"), (3, "c")):
            self.attempt(i, (f"{m}.py",), [CRIT[i - 1]], {f"{m}.py": self.ret(i)})
            self.refused("end", self.d, "--outcome", "verified", contains="integration slice")
            out = self.ok("advance", self.d)
            self.assertEqual(out["attempt"], i + 1)
        self.assertEqual(out["active_slice"], "integration")
        self.packet(4, writes=("a.py",))
        self.assertEqual(json.loads((self.d / "lead/PACKET-4.json").read_text(encoding="utf-8"))["prior_failure"], None)
        self.report(4, changed=())
        check = self.ok("check", self.d)
        self.assertEqual((check["failed"], check["scope_problems"]), ([], []))
        self.ok("dispatch", self.d)
        self.assertEqual(self.save_verdict(self.verdict_obj(4, criteria=CRIT), "v4.json")[0], 0)
        self.assertEqual(self.ok("end", self.d, "--outcome", "verified")["status"], "VERIFIED")
        self.assertEqual([s["slice_id"] for s in self.run_json()["slices_done"]], ["s1", "s2", "s3"])

    def test_slice_cannot_touch_an_earlier_slice_or_another_slices_files(self):
        self.slices()
        self.attempt(1, ("a.py",), [CRIT[0]], {"a.py": self.ret(1)})
        self.ok("advance", self.d)
        self.refused("packet", self.d, "--from", self.jfile("p.json", self.packet_obj(2, writes=("b.py", "c.py"))),
                     contains="outside slice s2")
        self.attempt(2, ("b.py",), [CRIT[1]], {"b.py": self.ret(2), "a.py": "def f():\n    return 9\n"})
        self.refused("advance", self.d, contains="changed outside the declared writes: a.py")

    def test_reverting_an_earlier_slice_is_out_of_scope(self):
        self.slices()
        self.attempt(1, ("a.py",), [CRIT[0]], {"a.py": self.ret(1)})
        self.ok("advance", self.d)
        self.attempt(2, ("b.py",), [CRIT[1]], {"b.py": self.ret(2), "a.py": "def f():\n    return 0\n"})
        self.refused("advance", self.d, contains="a.py")

    def test_slices_validated_against_pins_and_order(self):
        bad_dep = [dict(SLICES[0], depends_on=["s2"]), SLICES[1]]
        self.assertIn("not an earlier slice", self.slices(bad_dep, expect_ok=False)[1]["error"])
        bad_crit = [dict(SLICES[0], criteria=["AC9"])]
        self.assertIn("pinned criteria", self.slices(bad_crit, expect_ok=False)[1]["error"])
        self.slices()
        self.assertIn("accepted once", self.slices(expect_ok=False)[1]["error"])

    def test_attempt_limit_is_per_slice_and_reset_cannot_undo_passed_slices(self):
        self.slices()
        self.attempt(1, ("a.py",), [CRIT[0]], {"a.py": self.ret(1)})
        self.ok("advance", self.d)
        self.attempt(2, ("b.py",), [CRIT[1]], {"b.py": self.ret(7)}, outcome="FAIL")
        self.refused("retry", self.d, "--reset", contains="undo slices")
        self.assertEqual(self.ok("retry", self.d)["attempt"], 3)  # attempt 2 of slice s2, under the default limit


if __name__ == "__main__":
    unittest.main()
