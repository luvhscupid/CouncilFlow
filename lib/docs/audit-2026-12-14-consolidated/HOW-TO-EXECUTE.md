# How to execute this remediation

Two ways: hand it to a coding agent (recommended), or do it yourself stage by stage.

## Option 1 — Give a coding agent this prompt

Paste this into Claude Code (or any coding agent) opened at the CouncilFlow repo root:

```text
You are implementing the CouncilFlow audit remediation.

Read, in this order:
1. lib/docs/audit-2026-12-14-consolidated/12-IMPLEMENTATION-EXECUTION-GUIDE.md  (process, stop conditions)
2. lib/docs/audit-2026-12-14-consolidated/07-REMEDIATION-ROADMAP.md               (order)
3. lib/docs/audit-2026-12-14-consolidated/08-DETAILED-IMPLEMENTATION-SPECIFICATIONS.md (what to change)
4. lib/docs/audit-2026-12-14-consolidated/03-VALIDATED-FINDINGS.md               (why; read per task)

Do Stage 1 only: TASK-02, TASK-03, TASK-01, TASK-04, in that order.
For each task: write the regression test, show it failing, implement, run
`python -m unittest discover -s src/tests`, commit with the message format in guide step 3.
Work on a branch named fix/audit-stage-1. Do not push or merge.
Stop and ask me if anything in "Stop conditions" (guide section 5) happens.
When done, report: tasks completed, failing→passing test output per task, any deviation from the spec.
```

Then review, merge, and repeat with "Do Stage 2 only: TASK-05, TASK-12, TASK-06, TASK-07, TASK-10", and so on
through Stage 5. Answer D1 (`lead_answer`: implement or retract) before Stage 5.

## Option 2 — Do it yourself

```sh
# 1. confirm baseline and that the defects still reproduce
python -m unittest discover -s src/tests
rm -rf /tmp/cf-repro && cp -r . /tmp/cf-repro && (cd /tmp/cf-repro && \
  PYTHONPATH=src/tests:src:lib/docs/audit-2026-12-14-consolidated/evidence python -m unittest test_repro)

# 2. per task (example TASK-02)
git switch -c fix/audit-stage-1
#   add test to src/tests/test_invariants.py  -> run it, see it fail
#   edit src/councilflow/artifacts.py rel_path -> run full suite, see it pass
git commit -am "fix(artifacts): rel_path refuses paths that name no file (CF-C06, TASK-02)"
```

## Checkpoints

| After | You should see |
|---|---|
| Stage 1 | `R_G001`, `R_G002`, `R_G007`, `R_DS001`, `R_IND001` in the repro suite now fail (defects gone); 118 + new tests pass |
| Stage 2 | `R_G003`, `R_G004`, `R_G006`, `R_G009`, `R_G011` fail |
| Stage 3 | `R_G005`, `R_G010` fail |
| Stage 4 | `R_G008`, `R_G012`, `R_G014` fail |
| Stage 5 | `lib/docs/AGENTS.md` describes 3.0; README commands all run |
