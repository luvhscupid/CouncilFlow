---
name: cf-criteria-discipline
description: How to write CouncilFlow acceptance criteria that a command can check, and how to report honestly against them.
---

# Criteria discipline

**Write criteria a command can fail.** Each criterion is one observable outcome (`"add returns the sum"`), with a command that exits non-zero when the outcome is missing: a focused test (`pytest -q tests/test_calc.py::test_add`, `npm test -- calc`), not `true`, `echo ok` or a bare import.

**Check the command fails first.** Before the Worker starts, the command should fail on the current code (or the criterion is already met). A command that passes before and after the change proves nothing; the Verifier will mark it meaningless and the run cannot verify. A guard ("X stays unchanged") always passes before the change: make it a prose criterion the Verifier inspects, not a command. `cf think save` warns about commands that already pass.

**Check content, not just presence.** On new files, a "contains this word" check fails before the change only because the file is missing. Pin the exact strings that matter (a quoted install line, a config value), so the Verifier does not have to back the PASS by inspection alone.

**Prefer the project's test runner** over interpreter one-liners: it is portable across Windows, Linux and macOS and does not depend on which `python` is on PATH.

**Keep prose criteria for what no command can judge** (wording, design). Prose criteria mean the Planner cannot be skipped.

**Use a script for multi-step checks.** When a check needs more than one statement, give the criterion `"script": "AC1.py"` and a fenced `python cf-check AC1` block instead of `command`. It runs from the repo root, but its own folder is the one on `sys.path`: use `sys.path.insert(0, ".")` or a subprocess. It exits non-zero to fail, is Python only, and counts as a command for "fails before the change".

**Report honestly.** List every file you changed, every skill you read, and any blocker. Never claim a check passed that you did not run.
