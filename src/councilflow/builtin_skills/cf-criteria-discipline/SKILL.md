---
name: cf-criteria-discipline
description: How to write CouncilFlow acceptance criteria that a command can check, and how to report honestly against them.
---

# Criteria discipline

**Write criteria a command can fail.** Each criterion is one observable outcome (`"add returns the sum"`), with a command that exits non-zero when the outcome is missing: a focused test (`pytest -q tests/test_calc.py::test_add`, `npm test -- calc`), not `true`, `echo ok` or a bare import.

**Check the command fails first.** Before the Worker starts, the command should fail on the current code (or the criterion is already met). A command that passes before and after the change proves nothing; the Verifier will mark it meaningless and the run cannot verify.

**Prefer the project's test runner** over interpreter one-liners: it is portable across Windows, Linux and macOS and does not depend on which `python` is on PATH.

**Keep prose criteria for what no command can judge** (wording, design). Prose criteria mean the Planner cannot be skipped.

**Report honestly.** List every file you changed, every skill you read, and any blocker. Never claim a check passed that you did not run.
