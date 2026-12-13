# 01 — Current State Review

**Commit reviewed:** `e0c142f` on main.  
All claims below are labeled: **verified** (read source or ran offline checks), **inferred** (strong evidence from multiple files), or **speculation** (reasonable but not directly observed).

## 1. What works today

### Core 2.x workflow (verified)
- Four roles exist and are documented: Lead (main session), Planner (optional), Worker (fresh per attempt), Verifier (independent). Contract: `docs/councilflow-2.0.md`. Plugin entry: `plugins/councilflow/skills/flow/SKILL.md`.
- Invocation `/councilflow:flow <task>` is the supported path. Brief skill `/councilflow:brief` exists as instructions-only.
- Live evidence of full enforced loops that ended `verified` on Claude Code 2.1.332 (Sonnet Lead): attempt-2 recovery after genuine failure, frontend + rendered_evidence, Tailwind, ADHD planner with parallel branches, and escalated cases that correctly refused. Records: `reports/councilflow-2x-mission/` (live-run-1/2/3). **Verified** by reading the status section of the contract and the report READMEs.
- Offline test suite is large: 571 test cases discovered under `tests/` (mostly `test_flow_*.py`). **Verified** by counting via unittest loader. Tests cover gates, integrity, mutation isolation, red-team, single-lane, etc.
- `cf.py` and supporting modules (`cfcore`, `cfgates`, `cfmutation`, `cfcaps`, `cfevidence`, `cfexec`, …) implement a real state machine driven by the run directory under `.councilflow/v2/`. **Verified** by reading script headers and the contract.
- Plugin packaging works: `tools/build_claude_plugin.py` produces `dist/councilflow-claude-plugin.zip` + sha256. Version source of truth is `plugins/councilflow/.claude-plugin/plugin.json` (currently 2.2.0). **Verified**.
- Capability registry (`capabilities.json`) + resolve/pin/lock mechanism exists and blocks unresolved mandatory capabilities. **Verified**.

### Identity and boundaries (verified)
- Clear product identity: workflow skill, not a standalone agent/runtime/SaaS. Stated in README, PRODUCT.md, AGENTS.md, CLAUDE.md.
- Trust boundaries are explicit: gates catch mistakes and stale records; they do not stop a malicious Lead. Nonce binds a verdict to a dispatch record, not to an identity.
- v1 is archived at tag `v1-final`; active product is 2.x only.

## 2. What is broken or sharply limited

### Host and platform lock-in (verified)
- Official support claim is Windows + Claude Code only (`docs/technical/support.md`). Linux/macOS are explicitly "not supported or tested." POSIX paths exist in the code but no claim is made.
- Codex support for 2.x is "possible future extension, not implemented or tested" (README, PRODUCT.md, AGENTS.md).
- Install is session-scoped (`claude --plugin-dir` or extracted zip); no marketplace root file.

### Evidence gaps for advertised capabilities (verified)
From the contract status section and mission reports:
- Full-stack and pixel bundles: resolved and configured, **not yet run live**.
- Headroom compression inside a live run: only an MCP round-trip canary; not proven in a full workflow.
- Skill application (that a methodology was actually used): `cf.py` checks presence of fields, not provenance of the evidence.
- Cost savings: unproven.
- Long-running sessions (~2 h): no evidence.

### Development friction (inferred + Owner statement)
- Owner states heavy auditing has stalled development and burned usage limits. RELEASE.md records multiple successive "corrective pass" / "second review" / "third review" rounds that tightened fail-closed rules (mutation copies, regression_guard, changed_files exactness, start-snapshot, case-only renames, submodule refusal, redaction expansions). This matches the stall diagnosis. **Inferred** from the volume of integrity machinery and the corrective history; Owner statement treated as primary.

### Complexity surface (verified)
- Specialized agent files proliferate: `flow-worker-frontend`, `-tailwind`, `-pixel`, `-fullstack-*`, `-infrastructure`, `-documentation`, matching verifier variants, plus ADHD planner. Generated from registry + templates.
- Mutation probe is sophisticated: multiple fresh copies, control vs reverted, discrimination analysis, code-only probe for test-only changes, unreported_changes, regression_guard requirements. Prevents several classes of false PASS, but the cost is high.

## 3. What is unproven

| Item | Status | Source |
|------|--------|--------|
| Multi-hour run without context rot | Unproven | No report; Owner goal for 3.0 |
| Non-Claude host (Codex, others) | Unimplemented | README, support.md |
| Linux/macOS live behaviour | Untested | support.md |
| Full-stack / pixel live | Configured only | contract status |
| Headroom inside live workflow | Canary only | contract status |
| Real cost or token savings | Unproven | contract status |
| Skill-application provenance | Presence only | contract status |
| Adaptive execution (ADR-001) | Accepted, not authorized | docs/decisions/ADR-001-*.md |

## 4. What is over-built relative to a "boring reliable skeleton"

These pieces solve real problems but sit above the minimum needed for a reliable four-role loop:

1. **Mutation discrimination machinery** (`cfmutation.py`, extensive rules in contract). Prevents "command only fails because of Worker's own test" and similar. Valuable, but can be an optional strict profile rather than the default path for every run.
2. **Category-specialized agent files** (frontend, fullstack, pixel, tailwind, infrastructure, documentation). Increases maintenance and generation surface. A smaller set of role templates + skill injection would be simpler.
3. **capability_application list in verdicts** and the matching checks. Nice for audit; not required for "did the change meet the criteria?"
4. **ADHD parallel nested branches**. Demonstrated in live-run-3; powerful but orthogonal to the boring skeleton.
5. **Heavy start-snapshot / untracked / case-alias / submodule refusal surface**. Correctness hardening that has already produced multiple review cycles.
6. **Dashboard (`cfdash.py`)** and many observability scripts. Useful, but secondary to the core loop.

**Label:** Items 1–5 are **verified** present in source and contract; the "over-built for 3.0 goals" judgement is **inferred** from the Owner's "boring skeleton" direction and the observed development cost.

## 5. Existing plans — status

| Plan / doc | Location | Status vs 3.0 |
|------------|----------|---------------|
| CouncilFlow-Full-Plan (Nov 2026) | `docs/CouncilFlow-Full-Plan/` | **Historical / superseded.** Explicitly non-normative for current product; targets v1/Codex era. |
| Adaptive Execution ADR-001 | `docs/decisions/ADR-001-*.md`, `docs/adaptive/` | **Accepted but not authorized.** Parallel research track. Do not implement in 3.0 core; keep as research. |
| Smarter-Extensions PLAN (2026-12-05) | `docs/research/CouncilFlow-Smarter-Extensions-PLAN-2026-12-05.md` | **Draft, non-normative.** Some phases (tool-log, slash commands, dry-run) are compatible with 3.0; others assume the current heavy core. Treat as input, not binding. |
| tabsplit / lifegrid plans | `docs/plans/` | **Superseded / local.** Bug-fix plans for prior contract issues; many fixes already landed in 2.2 corrective passes. |
| Gate 3 materials | `docs/gate3/` | **Frozen historical.** Preserve; do not edit. |
| Research on efficiency, model selection, dashboard | `docs/research/` | **Non-normative.** Useful ideas; none authorize work by themselves (per CLAUDE.md / AGENTS.md). |

No existing plan fully matches the Owner's 3.0 goals (boring skeleton, skills out of core, multi-host, graceful mid-task failure, long-run resilience). The closest useful inputs are the 2.x contract itself and the Smarter-Extensions draft.

## 6. Disagreements with the Owner's stated direction (where evidence supports)

1. **"Boring" is correct for the council skeleton; the current product is not boring.** The integrity machinery is impressive and has real live evidence of catching failures, but the cost of maintaining it has become the dominant development activity. Recommendation: demote it. Keep the *ideas* (fresh Worker, independent Verifier, pin, evidence before `verified`) and drop or optionalize the heaviest implementations.

2. **Multiple Workers is not required for the first reliable version.** Single Worker + explicit model/effort selection per role already gives cheap-vs-strong control. Parallel Workers add coordination and evidence problems that the current single-lane design deliberately avoided. Defer.

3. **Headroom (or any compression) should stay optional and external until a live multi-hour run demonstrates it.** Making it mandatory infrastructure (as 2.x does for some roles) re-introduces the "unresolved mandatory capability blocks the run" failure mode that the 3.0 graceful-degradation goal is trying to escape.

4. **The installer-interview + external skills model is the right direction** and is the largest structural improvement over 2.x. The current baked-in category agents and mandatory capability list fight the "users plug in their own" goal.

These disagreements are grounded in the live-evidence gaps, the corrective-pass history, and the explicit support matrix; they are not aesthetic preferences.