# CouncilFlow Single-Lane Trust Upgrade — Execution Contract

You are implementing the approved CouncilFlow 2.x Single-Lane Trust Upgrade.

## Authority and source boundaries

- Follow the docs in this bundle, especially `docs/00-DECISIONS.md` and `docs/01-EXECUTION-PLAN.md`.
- The prior review findings refer to public `main` at `835932b`; they are not assumed to match the current local branch.
- Execute Step 0 reconciliation first.
- Inspect the actual local repository, instructions, tests, and current branch before changing anything.
- Do not invent file paths, model identifiers, test results, MCP behavior, or existing functionality.
- If a required fact is unavailable, report it as UNKNOWN and stop only the affected work.

## Hard constraints

- Keep Lead, Planner, Worker, Verifier.
- Keep execution sequential with one Worker per attempt.
- Do not implement a fleet, scheduler, dispatcher role, task graph, batch manifest, dependency field, or worktree manager.
- Keep Ponytail Ultra mandatory for every coding Worker.
- Fixed high-tier Opus Verifier; enforce model at dispatch, no model-less fallback.
- Missing/unverified model evidence blocks PASS.
- Required command checks and independent Verifier PASS are separate gates.
- Codebase MCP fallback is approved: retry indexing once, then recorded Grep/Read fallback. Never degrade verification.
- Filesystem and Git state are authoritative.
- Add separate `writes` and enforce actual diff against the existing start snapshot.
- Risk floors are raise-only; only owner authorization may lower.
- Retry by cause, with bounded counters and three Worker implementation attempts maximum.
- Never auto-revert owner changes.
- Do not weaken tests or alter criteria without owner authorization.

## Execution sequence

1. Step 0: local branch reconciliation.
2. Step 1: fixed high-tier Verifier and telemetry.
3. Step 2: MCP freshness and fallback.
4. Step 3: write-scope enforcement.
5. Step 4: risk floor, deterministic mapping, Ponytail pin line-ending normalization.
6. Step 5: cause-aware escalation.
7. Step 6: controlled measurement.

Respect the dependencies in the plan. Steps 1 and 2 may proceed independently after Step 0. Do not skip acceptance gates.

## Engineering method

For each step:
1. Read scoped repository instructions and relevant code/tests.
2. Capture working tree status and preserve all user changes.
3. Establish exact behavior contract and target files from the local branch.
4. Inspect existing helpers before adding new abstractions.
5. Add focused tests for the contract and negative paths.
6. Implement the smallest coherent change.
7. Run targeted tests and relevant broader checks.
8. Inspect the complete diff, changed tests, untracked files, and `git diff --check`.
9. Record exact evidence in `execution/CHANGE-LOG-TEMPLATE.md`.
10. Stop on failed hard gates. Do not hide failures with skips, weakened assertions, or fallbacks that bypass policy.

## Required reporting

After each step, report:
- Outcome.
- Files changed.
- Behavior changed/preserved.
- Exact commands and results.
- Acceptance tests passed/failed/not run.
- Unverified assumptions.
- Remaining risks.
- Whether the next step is unblocked.

At the end, provide a complete implementation report and experiment results. Do not claim completion if any required acceptance test is missing or failing.
