# Execution Plan

## Objective

Strengthen CouncilFlow's existing single-lane execution so that model tier, repository context, mutation scope, retry behavior, and final verification are trustworthy and measurable.

## Scope

Included:
- Local-branch reconciliation
- Fixed high-tier Verifier enforcement
- Execution telemetry
- Codebase MCP freshness contract and approved fallback
- Read/write set separation
- Actual-diff scope enforcement
- Deterministic risk floor
- Replacement of the redundant Semantic Router mapping
- Cause-aware retry/escalation
- Controlled experiments

Excluded:
- Parallel Workers
- New orchestration roles
- General-purpose scheduler/task graph
- Worktree execution
- Unrequested architectural cleanup

## Sequence and dependency graph

```text
STEP 0: Reconcile local branch
   |
   +--> STEP 1: Fixed Verifier + telemetry
   |
   +--> STEP 2: MCP freshness + fallback
   |
   +--> STEP 3: Write-scope enforcement
              |
              v
       STEP 4: Risk floor + router replacement
              |
              v
       STEP 5: Cause-aware escalation
              |
              v
       STEP 6: Measurement and decision gate
```

Step 1 and Step 2 can proceed independently after Step 0. Step 3 also depends on the verified start-snapshot contract from Step 0. Step 4 depends on Step 3. Step 5 depends on Step 4. Step 6 requires telemetry from Step 1 and retry behavior from Step 5; the baseline experiment can be prepared earlier.

## Step gates

| Step | Main deliverable | Must block on |
|---|---|---|
| 0 | Local truth/evidence map | Unresolved branch divergence or destructive ambiguity |
| 1 | Enforced Opus-high Verifier + telemetry | Model not enforceable or model evidence unverified |
| 2 | State-based MCP freshness + fallback | Wrong-root index, state race, false freshness |
| 3 | Declared writes + actual-diff gate | Missing baseline or out-of-scope mutation |
| 4 | Raise-only risk floor + deterministic route mapping | Any downgrade path or behavior drift |
| 5 | Cause-aware bounded retries | Unknown cause, unbounded loop, incorrect attempt accounting |
| 6 | Reproducible experiment report | Missing raw evidence or post-hoc pass criteria |

## Required workflow for every step

1. Read current repository instructions and relevant implementation/tests.
2. Record working tree state; do not reset, stash, clean, or overwrite.
3. Confirm the step's contract and exact target files from the local branch.
4. Add or update tests before implementation where practical.
5. Implement the smallest coherent change.
6. Run targeted tests, then relevant broader tests.
7. Inspect `git diff`, `git diff --check`, changed assertions, and untracked files.
8. Report commands and results accurately. Use `NOT RUN`, `UNKNOWN`, and `NOT VERIFIED` where applicable.
9. Stop if a hard gate fails. Do not proceed by weakening tests or bypassing evidence.

## Definition of done

The plan is complete only when:
- Every step has an evidence log.
- Acceptance tests pass on the reconciled local branch.
- Existing unrelated behavior is preserved.
- Required model enforcement is observed, not inferred from prompt text.
- Freshness and scope controls pass negative tests.
- Failure causes do not consume the wrong attempt budget.
- The experiment report contains raw measurements and predeclared decision rules.
- No parallel fleet code has been introduced.
