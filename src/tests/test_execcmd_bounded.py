"""CF31-004: run_shell keeps a fixed byte-bounded output tail, never deadlocks on a full pipe, keeps exit code/timeout."""
import os
import sys
import time
import tracemalloc
import unittest
from unittest import mock

import helpers  # noqa: F401  (puts src/ on sys.path)
from councilflow import execcmd  # noqa: E402

PYX = f'"{sys.executable}"'


def py(code: str) -> str:
    return PYX + ' -c "' + code + '"'


class BoundedOutputTests(unittest.TestCase):
    def run_cmd(self, code, cap, timeout=60):
        with mock.patch.object(execcmd, "OUTPUT_CAP", cap):
            return execcmd.run_shell(py(code), timeout=timeout)

    def test_stdout_flood_is_bounded(self):
        code, text, timed_out = self.run_cmd("import sys; sys.stdout.write('a' * 3000000 + 'END')", 1000)
        self.assertEqual((code, timed_out), (0, False))
        self.assertTrue(text.startswith("[output truncated: showing last 1000 bytes]\n"))
        self.assertTrue(text.endswith("aaEND"))
        self.assertLess(len(text), 1100)

    def test_stderr_flood_is_bounded(self):
        code, text, _ = self.run_cmd("import sys; sys.stderr.write('e' * 3000000 + 'END')", 1000)
        self.assertEqual(code, 0)
        self.assertTrue(text.endswith("eeEND"))
        self.assertLess(len(text), 1100)

    def test_both_streams_do_not_deadlock(self):
        code, text, timed_out = self.run_cmd(
            "import sys; [(sys.stdout.write('o'*100+'X'), sys.stderr.write('e'*100+'Y')) for i in range(20000)]", 8, timeout=20)
        self.assertEqual((code, timed_out), (0, False))
        self.assertIn("showing last 8 bytes", text)

    def test_nonzero_exit_keeps_code_and_tail(self):
        code, text, timed_out = self.run_cmd("import sys; sys.stdout.write('x' * 500000 + 'last line'); sys.exit(7)", 100)
        self.assertEqual((code, timed_out), (7, False))
        self.assertTrue(text.endswith("last line"))

    def test_timeout_while_flooding_returns_promptly(self):
        t0 = time.monotonic()
        code, text, timed_out = self.run_cmd("import sys; [sys.stdout.write('z'*1000) for _ in iter(int, 1)]", 1000, timeout=2)
        self.assertLess(time.monotonic() - t0, 12)
        self.assertEqual((code, timed_out), (None, True))
        self.assertIn("z", text)
        self.assertLessEqual(len(text), 1100)

    def test_timeout_with_detached_child_returns_promptly(self):
        if os.name == "nt":
            self.skipTest("setsid is POSIX only")
        child = py("import os, time; os.setsid(); time.sleep(30)")  # macOS has no setsid command
        t0 = time.monotonic()
        code, text, timed_out = execcmd.run_shell(child + " & echo hi", timeout=2)
        self.assertLess(time.monotonic() - t0, 10)
        self.assertTrue(timed_out)

    def test_multibyte_cut_decodes_cleanly(self):
        code, text, _ = self.run_cmd("import sys; sys.stdout.buffer.write('\\u00e9'.encode() * 5000)", 1001)
        self.assertEqual(code, 0)
        self.assertNotIn("\ufffd", text)
        self.assertIn("[output truncated", text)

    def test_empty_output_unchanged(self):
        self.assertEqual(self.run_cmd("pass", 100), (0, "", False))

    def test_cap_boundaries(self):
        for n, truncated in ((99, False), (100, False), (101, True)):
            with self.subTest(n=n):
                _, text, _ = self.run_cmd(f"import sys; sys.stdout.write('b' * {n})", 100)
                self.assertEqual("[output truncated" in text, truncated)

    def test_retained_memory_is_bounded(self):
        tracemalloc.start()
        try:
            self.run_cmd("import sys; [sys.stdout.write('m' * 1000000) for _ in range(20)]", 4096)
            peak = tracemalloc.get_traced_memory()[1]
        finally:
            tracemalloc.stop()
        self.assertLess(peak, 2_000_000)
