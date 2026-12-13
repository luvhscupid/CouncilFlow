# Implementation Evidence Log: Single-Lane Trust Upgrade

- Date: 2026-12-12
- Branch: `single-lane-trust-upgrade` (local, not pushed), from `9bb8944`
- Step 1 commit: `601fd1e`. Steps 2-5 and the audit fixes: the commit that adds this file.
- Baseline before any change: `python -m pytest -q tests`, 477 passed, 6 skipped, 0 failed.
- Final: `python -m pytest -q -p no:cacheprovider tests`, **529 passed, 7 skipped, 0 failed**, 187 subtests (486 s).
- User changes preserved: the untracked `.councilflow/` run data was not touched. Nothing was reset, stashed or reverted.

## Step 0: Reconciliation
Outcome: PASS. See `STEP-0-RECONCILIATION.md`.

## Step 1: Fixed opus/high Verifier, model evidence, telemetry
Outcome: PASS (commit `601fd1e`). The Verifier tier is fixed at opus/high. Model evidence is read from host subagent transcripts.

## Step 2: MCP freshness and fallback
Outcome: PASS (offline).
- `repo_state` / `state_id` / start snapshot `cf-start-snapshot-2`.
- `cf.py index RUNDIR begin|end --point P` with `INDEX_TRIES = 2`, plus a Grep/Read fallback recorded in `retrieval.json`.
- `cfcaps` `index_state` probe.
- UNKNOWN: the live codebase-memory server's own freshness semantics. Only the recorded protocol is tested.

## Step 3: Declared `writes` and actual-diff scope gate
Outcome: PASS.
- Packets carry `writes`. `scope_changes` compares git and disk against the start snapshot and never uses the Worker's report.
- `evaluate_attempt` returns `scope_violation`.
- It fails closed when there is no snapshot, the snapshot belongs to another root, or git fails.

## Step 4: Deterministic raise-only risk floor
Outcome: PASS.
- `routes.json` `cf2-tiers-v2` defines tag routes and `risk_rules` (paths plus word-bounded keywords).
- The owner's `<repo root>/.councilflow/risk.json` can only add rules.
- No packet field lowers a floor; the `override_reason` bypass is removed.
- The semantic router and its fastembed CI step are removed. Old-vs-new equivalence is checked against `router-equivalence-before.json` (R-05).
- Ponytail and skill pins are hashed with CRLF normalized to LF (`cfcaps.skill_sha`). 10 registry pins were re-pinned, only where the raw sha equaled the old pin.

## Step 5: Cause-aware retry and escalation
Outcome: PASS.
- Causes: implementation, missing_context, bad_packet, wrong_criteria, environment, out_of_scope, unknown.
- Only implementation and out_of_scope consume Worker attempts (max 3). Each other cause is capped at 2 retries, after which the owner decides.
- wrong_criteria and unknown go straight to `ask_owner`.
- The tier rises one step on a regression, a repeat failure or a newly failing criterion. At the top tier the run escalates.
- out_of_scope needs `--writes-add` plus `--owner-authorized`.
- Tests: `tests/test_flow_retry_causes.py` (E-01..E-10).

## Step 6: Controlled measurement
Outcome: PARTIAL by design.
- The Experiment B harness `experiments/verifier-tier/` exists. Its offline self-tests pass: 21 passed, 40 subtests.
- `experiment-a-preregistration.md` and `experiment-c-parallelism.md` are written.
- **Experiments A and B are NOT RUN.** They need paid model calls and explicit owner authorization to spend.

## Audit fixes (ponytail audit, 10 findings)
| # | Finding | Fix | Test |
|---|---|---|---|
| 1 | Owner risk.json read from cwd | Resolved from `git rev-parse --show-toplevel` | `AuditFixes` |
| 2 | Stale dist zip | Rebuilt: sha256 `87abd683…c206e`, 34 entries | `test_claude_plugin` |
| 3 | Git-ignored edits bypassed the scope gate | New sensitive ignored paths count; cache dirs are excluded | `AuditFixes` |
| 4 | Unbounded Verifier re-dispatch | After 2 rejected verdicts → `ask_owner` | `test_flow_verdict_integrity` |
| 5 | Environment/blocked retries consumed Worker attempts | Step 5 cause accounting | `test_flow_retry_causes` |
| 6 | In-flight packets without `route.tags` broke | Floor falls back to the named route's tags | `AuditFixes` |
| 7 | `doctor` accepted unrankable tiers | Tier must be in `WORKER_TIERS` | `AuditFixes` |
| 8 | `scope_errors` ran `repo_state` twice | `scope_changes` returns the root | full suite |
| 9 | Dead `env_equals` probe kind | Removed | `AuditFixes` |
| 10 | toollog hook read all of runs.jsonl per call | Reads the last 256 KiB only | `AuditFixes` |

## Verification
| Command | Result |
|---|---|
| `python -m pytest -q -p no:cacheprovider tests` | PASS: 529 passed, 7 skipped |
| `python -m pytest -q experiments/verifier-tier/test_verifier_tier.py` | PASS: 21 passed |
| `cf.py doctor` | PASS: 0 failures |
| `cf.py gen-agents --check` | PASS: 20 agents, 0 drifted |
| `git diff --check` | PASS |
| Site build (`site/web`) | NOT RUN: no node_modules installed |
| W-09 symlink test | SKIPPED on Windows |

## Remaining risks
- Site edits (`site/web/src`) are not type-checked or built.
- A new non-sensitive ignored path, or an edit inside an ignored path that existed at start, is not seen by the scope gate. This limit is documented in `scope_changes`.
- `cf.py` commands must run from the repository root. The scope gate reads the repository from cwd, not from `mutate --repo`.

## Handoff
- Owner decision required: whether to authorize spending for Experiments A/B.
- Not pushed; no PR opened.

## Integration with the red-team refactor (2026-12-12)
Merged with `claude/project-thread-4o9jnl` (red-team hardening, `cf.py` split into `cfcore`/`cfexec`/`cfevidence`/`cfgates`/`cflessons`).
- Each upgrade function was ported into the module that now owns it; `cf.py` keeps the argparse layer.
- Semantics reconciled: the attempt limit is the one pinned at `cf.py start --max-attempts`; only `implementation` and `out_of_scope` retries count against it. Pins live in the machine lock and are CRLF-normalized (`skill_sha`). The sticky model-mismatch check is kept.
- Scope gate fix: files that criterion commands rewrote (`check-aN.json` `outputs`) and `.councilflow/` run data no longer count as out-of-scope writes.
- Tests adapted to the merged contract: red-team fixtures declare `writes` and use host Verifier evidence; retry-cause tests record Worker dispatches and set results through the verdict ledger.
- Full suite: 588 passed, 3 skipped, 1 failed. The failure is `RealEnvironmentTests::test_antislop_plugin_matches_what_is_installed`. It also fails on the refactor alone, because the suite points the capability lock at a missing file, so the installed plugin reads as `unpinned`.
