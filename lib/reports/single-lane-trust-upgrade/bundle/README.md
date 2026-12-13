# CouncilFlow 2.x: Single-Lane Trust Upgrade

**Status:** Approved implementation direction  
**Decision date:** 2026-12-12  
**Target:** Existing CouncilFlow 2.x branch, after local-branch reconciliation  
**Execution model:** Sequential, one Worker per attempt  
**Parallel Worker Fleet:** Explicitly deferred

## Purpose

This bundle is an execution plan for strengthening CouncilFlow's existing single-lane workflow before considering parallel Workers. It prioritizes trustworthy verification, codebase-context freshness, write-scope enforcement, deterministic risk floors, cause-aware retries, and measurement.

This is not a redesign of CouncilFlow. Preserve the four existing roles:

- Lead
- Planner
- Worker
- Verifier

Do not add a dispatcher role, scheduler, general task graph, batch manifest, dependency field, worktree manager, or parallel execution machinery in this project.

## Start here

1. Read `docs/00-DECISIONS.md`.
2. Read `docs/01-EXECUTION-PLAN.md`.
3. Execute `docs/02-STEP-0-RECONCILIATION.md` first.
4. Continue through the numbered step documents in order.
5. Use `execution/IMPLEMENTATION-PROMPT.md` as the agent's task contract.
6. Record each step's evidence in `execution/CHANGE-LOG-TEMPLATE.md`.

## Important source boundary

The review findings in this plan were reported against public repository `main` at commit `835932b` on 2026-12-12. They are **not automatically facts about the owner's current local branch**.

The review author reported:
- The `cf.py` freshness check was exercised against real Git changes using a hand-made index status file.
- The Codebase MCP server itself was **not tested**.
- The local branch was **not inspected**.

Step 0 must reconcile every relevant finding against the actual working branch before code changes. Do not blindly apply a finding that is already fixed, has moved, or is contradicted by local implementation.

## Non-negotiable invariants

- No PASS without independent Verifier PASS and required command checks.
- No degraded verification.
- Degraded Codebase MCP retrieval is allowed only under the approved fallback procedure.
- The filesystem and Git state are authoritative; Codebase MCP is advisory navigation/structural context.
- Workers cannot expand their own write scope.
- Risk floors can be raised by rules; only the owner may authorize lowering them.
- Model selection must be enforced by execution, not merely requested in a prompt.
- No user changes may be overwritten, reset, stashed, or silently reverted.
- Do not claim tests, MCP behavior, model identity, or benchmark results that were not observed.

## Bundle map

| File | Purpose |
|---|---|
| `docs/00-DECISIONS.md` | Binding decisions and deferred scope |
| `docs/01-EXECUTION-PLAN.md` | Overall sequence, dependencies, completion criteria |
| `docs/02-STEP-0-RECONCILIATION.md` | Local branch and evidence reconciliation |
| `docs/03-STEP-1-VERIFIER.md` | Fixed high-tier Verifier and telemetry |
| `docs/04-STEP-2-MCP-FRESHNESS.md` | Repository-state/index freshness |
| `docs/05-STEP-3-WRITE-SCOPE.md` | Declared writes and actual-diff enforcement |
| `docs/06-STEP-4-RISK-AND-ROUTER.md` | Raise-only risk floor and router replacement |
| `docs/07-STEP-5-ESCALATION.md` | Cause-aware retry and escalation |
| `docs/08-STEP-6-MEASUREMENT.md` | Controlled experiments and decision gates |
| `docs/09-TEST-MATRIX.md` | Cross-step acceptance test inventory |
| `docs/10-OPERATIONS-AND-ROLLBACK.md` | Failure handling, rollback, safety |
| `execution/IMPLEMENTATION-PROMPT.md` | Ready-to-use coding-agent instruction |
| `execution/CHANGE-LOG-TEMPLATE.md` | Per-step evidence log |
| `execution/DECISION-LOG-TEMPLATE.md` | Record future decisions without reopening settled ones |
