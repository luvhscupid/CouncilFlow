# 12 — Implementation Execution Guide

For a coding agent that has never seen the audits. Read this file, then `08`. Use `03` for the why, `09` for tests.

## 0. Preconditions

```sh
git fetch origin && git switch main && git pull
git log -1 --format=%H        # expect 744e8b7ad14d0bb04e92fc571d52a9ef61f04e4a or a descendant
python --version              # 3.11+
python -m unittest discover -s src/tests   # must be OK before you start
```

If `main` has moved past `744e8b7`, re-run the reproduction suite (step 1) first. Any `R_*` test that now **fails**
means that defect was already fixed — skip its task and note it.

## 1. Confirm the defects still exist

```sh
rm -rf /tmp/cf-repro && cp -r . /tmp/cf-repro && cd /tmp/cf-repro
PYTHONPATH=src/tests:src:lib/docs/audit-2026-12-14-consolidated/evidence python -m unittest -v test_repro
cd -
```

Expected on `744e8b7`: all pass (each pass = defect present). Compare with `evidence/repro-run.log`.

## 2. Get the Owner decisions (do not guess)

Ask the Owner and record the answers in the PR description:
- **D1** TASK-11: implement `cf note --kind lead_answer` (A) or retract the docs claim (B)?
- **D2** confirm "refuse directories in `writes`" (TASK-02) rather than expanding them.

Without D1, skip TASK-11. Without D2, proceed with "refuse" (it is the safe default).

## 3. Work loop (per task, in the order of `07`)

```sh
git switch -c fix/<task-id>-<short-name> main      # or one branch per stage
```

1. Read the task in `08` and the finding in `03`.
2. Add the regression test(s) to the named `src/tests/test_*.py`.
3. `python -m unittest discover -s src/tests -k <new_test_name>` → **must fail**. Save the output.
4. Implement exactly the change in `08`. No unrelated refactors, no schema changes unless the task says so.
5. `python -m unittest discover -s src/tests` → all green.
6. Commit: `fix(<area>): <what> (CF-Cxx, TASK-yy)`; body links `lib/docs/audit-2026-12-14-consolidated/08...#task-yy`.

Stage PRs (recommended): Stage 1 = TASK-02, 03, 01, 04 · Stage 2 = 05, 12, 06, 07, 10 · Stage 3 = 08, 09 ·
Stage 4 = 13, 14, 15 · Stage 5 = 16, 11.

## 4. Before opening each PR

```sh
python -m unittest discover -s src/tests
for s in lib/demo/receipt lib/demo/csv-summary lib/demo/structured-flow lib/demo/gate3-demo \
         lib/reports/demo/verification lib/reports/csv-summary/verification lib/experiments/multi-agent-evolution; do
  python -m unittest discover -s "$s" || exit 1; done
python tools/build_release.py   # if the stage touched packaged files
```

PR description must include: tasks done, the failing-then-passing test output for each, Owner decisions used, any
deviation from `08` and why.

## 5. Stop conditions — stop and ask the Owner

- A task's spec contradicts the code you find (function gone, behaviour already different).
- A fix requires changing an artifact schema, the ledger format, or a frozen spec in `lib/docs/councilflow-3.0/`
  beyond what `08` lists.
- An existing test has to be changed to pass (other than one explicitly named in `08`).
- Windows/macOS CI fails on a new test in a way not covered by a skip guard.

## 6. Done means

- Every MUST FIX and SHOULD FIX task merged (TASK-11 per D1).
- 211 baseline tests + all new tests pass on the CI matrix.
- Re-running `evidence/test_repro.py`: every `R_*` test for a fixed finding now **fails** (except the `R_G002b`,
  `R_DS005*` and control tests, which document correct behaviour and keep passing).
- `lib/docs/AGENTS.md` no longer describes 2.x as active.

## Boundaries (from the project contract `.claude/CLAUDE.md`)

Do not edit the Gate 3 charter, ADR-001, `lib/docs/research/`, or `lib/archive/`. Do not turn CouncilFlow into a
standalone platform. Keep the four roles. The tests command is `python -m unittest discover -s src/tests`.
