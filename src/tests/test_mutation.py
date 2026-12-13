"""Opt-in mutation probe (M5): cf mutate, the dispatch precondition and the completion gate."""
from __future__ import annotations

import json
import unittest

from helpers import ADD, CRITERIA, FIXED, RepoCase


class MutationProbe(RepoCase):
    def to_mutate(self, criteria):
        self.start(criteria, "--mutation-probe", "on")
        self.packet()
        self.write("calc.py", FIXED)
        self.report()
        self.ok("check", self.d)
        self.assertIn("cf mutate", self.ok("next", self.d)["next_action"])
        self.refused("dispatch", self.d, contains="cf mutate")
        return self.ok("mutate", self.d)

    def test_discriminating_command_verifies(self):
        out = self.to_mutate([ADD])
        self.assertEqual((out["status"], out["not_discriminating"]), ("ran", []))
        m = json.loads((self.d / "cf/MUTATION-1.json").read_text(encoding="utf-8"))
        self.assertEqual(m["reverted"], ["calc.py"])
        self.assertEqual((m["criteria"][0]["control_exit"], m["criteria"][0]["discriminates"]), (0, True))
        self.ok("dispatch", self.d)
        code, out = self.save_verdict(self.verdict_obj(criteria=[ADD]))
        self.assertEqual(code, 0, out)
        self.ok("end", self.d, "--outcome", "verified")
        self.assertEqual((self.repo / "calc.py").read_text(), FIXED)  # the probe ran in a copy

    def test_non_discriminating_command_blocks_verified(self):
        out = self.to_mutate(CRITERIA)
        self.assertEqual(out["not_discriminating"], ["AC2"])
        self.ok("dispatch", self.d)
        code, out = self.save_verdict(self.verdict_obj())
        self.assertEqual(code, 0, out)
        self.refused("end", self.d, "--outcome", "verified", contains="AC2: does not discriminate")

    def test_off_by_default(self):
        self.start()
        self.packet()
        self.write("calc.py", FIXED)
        self.report()
        self.ok("check", self.d)
        self.refused("mutate", self.d, contains="mutation_probe is off")


if __name__ == "__main__":
    unittest.main()
