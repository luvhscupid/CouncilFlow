"""`cf check` ties its results to the files it really tested, and a test that writes files can't loop a run without end
(council review, Dec 30 2026, 2 and 3)."""
from __future__ import annotations

import json
import unittest

from helpers import ADD, FIXED, PY, WRONG, RepoCase

SUM = "import calc, sys; sys.exit(0 if calc.add(2, 2) == 4 else 1)"


class CheckCase(RepoCase):
    def script(self, name: str, body: str) -> str:
        """A criterion command that runs a script kept outside the repository (it sees the repository on sys.path)."""
        p = self.tmp / name
        p.write_text("import sys\nsys.dont_write_bytecode = True\nsys.path.insert(0, '.')\n" + body, encoding="utf-8")
        return f'{PY} "{p}"'

    def once(self) -> str:
        """Code that is true only the first time any command runs it."""
        return f"import pathlib\nmark = pathlib.Path({str(self.tmp / 'mark')!r})\nfirst = not mark.exists()\nmark.write_text('x')\n"

    def ready(self, command: str, *extra, **packet):
        self.crit = [dict(ADD, command=command), *extra]
        self.start(self.crit)
        self.packet(**packet)
        self.write("calc.py", FIXED)
        self.report()

    def check_file(self) -> dict:
        return json.loads((self.d / "cf/CHECK-1.json").read_text(encoding="utf-8"))


class SavedWhileTheTestsRun(CheckCase):
    def test_code_changed_after_it_was_tested_is_tested_again(self):
        self.ready(self.script("t.py", self.once() + "import calc\nok = calc.add(2, 2) == 4\n"
                               f"if first: pathlib.Path('calc.py').write_text({WRONG!r})\nsys.exit(0 if ok else 1)\n"))
        out = self.ok("check", self.d)
        self.assertEqual(out["failed"], ["AC1"])
        self.assertIn("calc.py", json.dumps(self.check_file()["moved"]))

    def test_a_later_command_that_rewrites_a_tested_file_is_caught(self):
        fmt = {"id": "AC2", "text": "formatted", "command": self.script("f.py", f"open('calc.py', 'w').write({WRONG!r})\n")}
        self.ready(self.script("t.py", SUM), fmt)
        self.assertEqual(self.ok("check", self.d)["failed"], ["AC1"])

    def test_a_check_where_nothing_moves_runs_each_command_once(self):
        log = self.tmp / "runs.txt"
        self.ready(self.script("t.py", f"open({str(log)!r}, 'a').write('x')\n"))
        self.ok("check", self.d)
        self.assertEqual(log.read_text(encoding="utf-8"), "x")

    def test_files_that_keep_moving_stop_before_a_verifier_is_paid(self):
        self.ready(self.script("t.py", "import time\nopen('calc.py', 'a').write(f'# {time.time_ns()}\\n')\n"))
        self.ok("check", self.d)
        self.refused("dispatch", self.d, contains="calc.py")


class CommandsThatWriteFiles(CheckCase):
    DB = "import time\nopen('test.db', 'a').write(f'{time.time_ns()}\\n')\n"

    def test_a_test_database_is_named_with_the_line_that_fixes_it(self):
        self.ready(self.script("t.py", self.DB + SUM))
        out = self.ok("check", self.d)
        self.assertIn("test.db", out["next_action"])
        self.assertIn("info/exclude", out["next_action"])
        self.assertIn("`/test.db`", out["next_action"])
        self.assertIn("info/exclude", self.ok("next", self.d)["next_action"])
        self.refused("dispatch", self.d, contains="info/exclude")

    def test_the_advice_works(self):
        self.ready(self.script("t.py", self.DB + SUM))
        self.ok("check", self.d)
        with (self.repo / ".git/info/exclude").open("a", encoding="utf-8") as f:
            f.write("/test.db\n")
        self.ok("check", self.d)
        self.ok("dispatch", self.d)
        self.assertEqual(self.cf("check", self.d)[0], 0)  # the Verifier reruns the test, then its verdict still counts
        self.ok("dispatch", self.d)
        self.assertEqual(self.save_verdict(self.verdict_obj(criteria=self.crit))[0], 0)
        self.assertEqual(self.ok("end", self.d, "--outcome", "verified")["status"], "VERIFIED")

    def test_an_output_file_that_is_the_same_every_time_gets_the_same_advice(self):
        self.ready(self.script("t.py", "open('junit.xml', 'w').write('<ok/>')\n" + SUM))
        out = self.ok("check", self.d)
        self.assertIn("junit.xml", out["scope_problems"][0])
        self.assertIn("`/junit.xml`", out["next_action"])

    def test_special_characters_in_the_name_are_escaped(self):
        self.ready(self.script("t.py", "open('out [1].xml', 'w').write('<ok/>')\n" + SUM))
        out = self.ok("check", self.d)
        self.assertIn("`/out \\[1\\].xml`", out["next_action"])
        with (self.repo / ".git/info/exclude").open("a", encoding="utf-8") as f:
            f.write("/out \\[1\\].xml\n")
        self.assertEqual(self.ok("check", self.d)["scope_problems"], [])

    def test_a_tracked_file_is_never_sent_to_the_exclude_list(self):
        self.write("report.txt", "old\n")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "report")
        self.ready(self.script("t.py", "import time\nopen('report.txt', 'w').write(str(time.time_ns()))\n" + SUM))
        text = self.ok("check", self.d)["next_action"]
        self.assertIn("report.txt", text)
        self.assertNotIn("info/exclude", text)

    def test_a_file_the_packet_lists_is_never_sent_to_the_exclude_list(self):
        self.ready(self.script("t.py", "import time\nopen('gen.py', 'w').write(str(time.time_ns()))\n" + SUM),
                   writes=("calc.py", "gen.py"))
        self.assertNotIn("info/exclude", self.ok("check", self.d)["next_action"])


class VerifiersAreNotPaidForever(CheckCase):
    def test_a_verdict_cancelled_by_changed_files_counts(self):
        """Only the Verifier's own runs write the file here, so the check can't see it coming."""
        self.ready(self.script("t.py", SUM))
        self.ok("check", self.d)
        for i in range(3):
            self.ok("dispatch", self.d)
            self.write("coverage.xml", f"{i}")
            code, out = self.save_verdict(self.verdict_obj(criteria=self.crit))
            self.assertEqual(code, 1)
            self.assertIn("coverage.xml", out["error"])
            self.ok("check", self.d)
        self.assertIn("Owner", self.refused("dispatch", self.d, contains="3 Verifiers")["error"])
        self.assertIn("Owner", self.ok("next", self.d)["next_action"])

    def test_the_owner_can_allow_one_more(self):
        self.test_a_verdict_cancelled_by_changed_files_counts()
        (self.repo / "coverage.xml").unlink()
        self.ok("check", self.d)
        self.ok("pause", self.d, "--reason", "files kept changing under the Verifier")
        self.ok("resume", self.d, "--decision", "retry", "--extra-attempt")
        self.ok("dispatch", self.d)
        self.assertEqual(self.save_verdict(self.verdict_obj(criteria=self.crit))[0], 0)
        self.assertEqual(self.ok("end", self.d, "--outcome", "verified")["status"], "VERIFIED")


class CheckSaysWhy(CheckCase):
    def test_a_failure_comes_with_its_reason(self):
        self.ready(self.script("t.py", "print('no such table: stock')\nsys.exit(3)\n"))
        f = self.ok("check", self.d)["failures"][0]
        self.assertEqual((f["id"], f["exit_code"]), ("AC1", 3))
        self.assertIn("no such table", f["output_tail"])

    def test_it_names_the_shell_and_the_folder(self):
        self.ready(self.script("t.py", "sys.exit(1)\n"))
        ran = self.ok("check", self.d)["ran_with"]
        self.assertIn("repository root", ran)
        self.assertRegex(ran, "cmd.exe|/bin/sh")


class ProtectionsThatHadNoTest(CheckCase):
    def test_a_file_changed_after_the_pass_blocks_verified(self):
        self.verified_run()
        self.write("calc.py", FIXED + "# one more line\n")
        self.refused("end", self.d, "--outcome", "verified", contains="files changed since the Verifier was dispatched")
        self.write("calc.py", FIXED)
        self.assertEqual(self.ok("end", self.d, "--outcome", "verified")["status"], "VERIFIED")

    def test_a_command_that_times_out_is_a_failure(self):
        self.ready(self.script("t.py", "import time\ntime.sleep(60)\n"))
        crit = json.loads((self.d / "baseline.json").read_text(encoding="utf-8"))["criteria"]
        self.assertEqual(len(crit), 1)
        self.ok("end", self.d, "--outcome", "abandoned")
        self.crit = [dict(ADD, command=self.crit[0]["command"], timeout=1)]
        self.start(self.crit)
        self.packet()
        self.report()
        out = self.ok("check", self.d)
        self.assertEqual(out["failed"], ["AC1"])
        self.assertTrue(out["failures"][0]["timed_out"])
        self.ok("dispatch", self.d)
        self.assertEqual(self.save_verdict(self.verdict_obj(criteria=self.crit))[0], 1)


if __name__ == "__main__":
    unittest.main()
