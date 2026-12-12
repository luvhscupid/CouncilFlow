# Operations, Failure Handling, and Rollback

## General execution safety

- Never reset, clean, stash, checkout over, or auto-revert owner changes.
- Never delete a user's untracked files.
- Capture `git status` before and after each implementation step.
- Keep each step as a reviewable change. Avoid combining unrelated refactors.
- If a baseline is missing or ambiguous, stop.
- If tests cannot run, report `NOT RUN` and the exact blocker.
- Do not mark a step complete based only on agent self-report.

## Failure handling

| Failure | Required response |
|---|---|
| Local branch differs from reviewed main | Reconcile and adapt; do not blindly apply |
| Verifier model unavailable | Block verification |
| Model evidence missing/unverified | Block PASS |
| MCP indexing fails once | Retry once |
| MCP indexing fails twice | Recorded Grep/Read fallback |
| Repository state cannot be identified | Stop |
| Out-of-scope write | Reject attempt; do not auto-revert |
| Start snapshot missing/unreadable | Block acceptance |
| Sensitive file discovered outside write set | Reject; amend only with authorization; recompute floor |
| Ponytail missing | Block coding Worker |
| Environment failure | Pause; do not consume Worker attempt |
| Unknown retry cause | Stop and ask owner |
| Criteria are wrong/ambiguous | Ask owner/user; do not let model rewrite them |
| Required test unavailable | Report not verified; do not claim PASS |

## Rollback strategy

Each step should be independently revertible where possible.

Before each step:
- Record starting commit and dirty state.
- Identify migrations/config changes/dependency removals.
- Preserve user-owned changes.
- Do not use destructive rollback commands without explicit authorization.

If a step introduces a regression:
1. Stop dependent steps.
2. Preserve logs and failing test output.
3. Identify the smallest responsible change.
4. Revert only the implementation change if safe and authorized.
5. Keep regression tests that accurately capture the required contract.
6. Re-run baseline and targeted tests.
7. Record the failure and revised plan.

## Completion report format

For each step report:
1. Outcome: PASS / BLOCKED / PARTIAL.
2. Scope: exact files changed.
3. Behavior preserved and changed.
4. Verification: exact commands and results.
5. Findings: exact file/line and impact.
6. Test modifications and rationale.
7. Risks and limitations.
8. Commit or handoff recommendation.

Do not merge, deploy, or modify protected settings unless explicitly authorized.
