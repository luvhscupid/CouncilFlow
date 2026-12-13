"""Invariant 12b: a crash at any commit-protocol boundary recovers to exactly the old or the new state, never a mix."""
import os
import unittest

from helpers import FIXED, WRONG, RepoCase

POINTS = ("pending:1", "pending:2", "pending:3", "before_prepare", "prepare_torn", "after_prepare", "rename:1",
          "rename:2", "commit_torn", "after_commit")


class CrashTests(RepoCase):
    def setUp(self):
        super().setUp()
        self.addCleanup(lambda: [os.environ.pop(k, None) for k in ("CF_TEST", "CF_CRASH_AT")])

    # each scenario: (set up the state before the verb, the verb's argv, old state, new state)
    def scenarios(self):
        def packet():
            self.start()
            return ["packet", self.d, "--from", self.jfile("p.json", self.packet_obj())]

        def report():
            packet_argv = packet()
            self.ok(*packet_argv)
            self.write("calc.py", FIXED)
            return ["save-json", self.d, "--kind", "report", "--from", self.jfile("r.json", self.report_obj())]

        def check():
            self.ok(*report())
            return ["check", self.d]

        def dispatch():
            self.ok(*check())
            return ["dispatch", self.d]

        def verdict():
            self.ok(*dispatch())
            return ["save-json", self.d, "--kind", "verdict", "--from", self.jfile("v.json", self.verdict_obj())]

        def end():
            self.ok(*verdict())
            return ["end", self.d, "--outcome", "verified"]

        def retry():
            self.start()
            self.to_dispatch(code=WRONG)
            self.assertEqual(self.save_verdict(self.verdict_obj(outcome="FAIL"))[0], 0)
            return ["retry", self.d]

        def pause():
            self.start()
            return ["pause", self.d, "--reason", "MCP stopped", "--item", "mcp"]

        def resume():
            self.ok(*pause())
            return ["resume", self.d, "--decision", "retry"]

        return {"pause": (pause, "PLANNING", "PAUSED"), "resume": (resume, "PAUSED", "PLANNING"),"packet": (packet, "PLANNING", "DISPATCH_WORKER"), "report": (report, "DISPATCH_WORKER", "CHECK"),
                "check": (check, "CHECK", "DISPATCH_VERIFIER"), "dispatch": (dispatch, "DISPATCH_VERIFIER", "VERIFYING"),
                "verdict": (verdict, "VERIFYING", "PASSED"), "retry": (retry, "FAILED", "PLANNING"),
                "end": (end, "PASSED", "VERIFIED")}

    def test_every_verb_at_every_point(self):
        names = list(self.scenarios())
        for name in names:
            for point in POINTS:
                with self.subTest(verb=name, point=point):
                    self.reset_repo()
                    setup, old, new = self.scenarios()[name]
                    argv = setup()
                    os.environ.update(CF_TEST="1", CF_CRASH_AT=point)
                    try:
                        self.cf(*argv)
                    except SystemExit:
                        pass
                    finally:
                        os.environ.pop("CF_CRASH_AT")
                    code, out = self.cf("next", self.d)  # the next verb recovers
                    self.assertEqual(code, 0, out)
                    state = self.run_json()["state"]
                    self.assertIn(state, (old, new))
                    self.assertIn(self.ledger_tail(), ("commit", "abort"))
                    if state == old:  # rolled back: the verb can simply run again
                        self.ok(*argv)
                        self.assertEqual(self.run_json()["state"], new)
                    # stray .pending files from a crash before prepare are cleared by the next state-changing verb
                    self.assertEqual(list(self.d.rglob("*.pending")), [])

    def test_start_crash_leaves_no_half_run(self):
        for point in POINTS:
            with self.subTest(point=point):
                self.reset_repo()
                os.environ.update(CF_TEST="1", CF_CRASH_AT=point)
                try:
                    self.cf("start", "--task", "t", "--criteria", self.jfile("c.json", [
                        {"id": "AC1", "text": "imports", "command": "git --version"}]))
                except SystemExit:
                    pass
                finally:
                    os.environ.pop("CF_CRASH_AT")
                (d,) = (self.repo / ".councilflow/lib/runs").glob("*")
                code, out = self.cf("next", d)
                self.assertFalse(out.get("tampered"), out)
                if code == 0:
                    self.assertEqual(out["state"], "PLANNING")
                else:
                    self.assertIn("not a CouncilFlow 3 run", out["error"])

    def test_crash_hook_ignored_without_test_flag(self):
        self.start()
        os.environ["CF_CRASH_AT"] = "after_prepare"
        os.environ.pop("CF_TEST", None)
        self.ok("packet", self.d, "--from", self.jfile("p.json", self.packet_obj()))

    def reset_repo(self):
        """Fresh repo per subtest (setUp runs once per test method)."""
        import shutil
        runs = self.repo / ".councilflow"
        if runs.exists():
            shutil.rmtree(runs)
        self.git("checkout", "-q", "--", ".")
        self.git("clean", "-qfdx", "-e", ".councilflow")
        os.environ.pop("CF_TEST", None)


if __name__ == "__main__":
    unittest.main()
