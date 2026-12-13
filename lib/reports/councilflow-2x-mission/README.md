# CouncilFlow 2.x mission report: contracts, verification integrity, capability enforcement, live run

Date: 2026-12-01. Branch `site-luxe-honesty-ledger`. Mission start commit given as `003a855`; actual HEAD at start was `dbdd086` (one later commit, `site/` explainer page only, kept). Working tree was clean at start. Nothing was committed, pushed or merged.

## A. Status: PARTIALLY COMPLETE

Done and evidenced: the four-role contract in all active docs; all four reproduced verification bypasses closed with regression tests that fail on the old `cf.py`; command-only tasks need both the command check and an independent nonce-bound Verifier PASS; a single capability registry with deterministic classification, bundles, preflight and blocking; host-observed skill preloading and effective model; a real `/councilflow:flow` failure → fresh Worker → `verified` run.

Not complete:
- **BLOCKED, three unresolved mandatory sources.** Tailwind skill set (no owner-named source), `antislop-pixel` (missing from installed plugin 3.2.32), accessibility/UX review method (no exact source). The third blocks every frontend and full-stack Verifier.
- **UNVERIFIED in a live run.** ADHD's parallel branches (rule and static capability check are tested; no live ADHD run), the Planner path (the live task correctly took the size-gate skip), Headroom compression inside a CouncilFlow run (MCP connectivity was checked by preflight and a compress/retrieve canary ran separately), and the Verifier's assessment of skill *application*.

## B. Architecture delivered

Owner → Lead → Planner (only when the size gate does not hold) → Worker (fresh per attempt) → Verifier → Lead → completion. The Lead pins criteria (`start --criteria`), classifies (`classify`), applies ADHD's trigger rule (`adhd`), probes infrastructure (`preflight`), resolves each role's bundle (`resolve`), dispatches the agent `resolve` names (bundles are fixed preloads per role and category agent), records evidence (`host-evidence`, `model-evidence`) and ends with `end verified`, which re-derives every condition from the run directory. Full contract: `docs/councilflow-2.0.md`, "Current contract".

## C. Stages

| Stage | Changes | Gate |
|---|---|---|
| 1 Contracts | AGENTS.md/CLAUDE.md, PRODUCT.md, README.md, host-packages.md, claude-code-plugin.md, plugin.json, docs/councilflow-2.0.md, site/index.html, site/explainer.{html,js}: v1 = frozen Codex five-role, 2.x = Claude Code four-role, Codex for 2.x = future; stale claims (Verifier skipped by check, integrations optional, "subagents cannot spawn subagents") corrected or marked superseded | PASS (`test_skill_files`, plugin validate, manual grep) |
| 2 Integrity | `cf.py`: criteria pinning, baseline checks everywhere, contiguous attempt chain, `check-aN.json` separate from verdicts, nonce-bound Verifier dispatch, `end verified` derived from state, `log` cannot forge start/end, `save-json` | PASS |
| 3 Enforcement | `capabilities.json`, `cfcaps.py`, templates, 12 generated agents, `classify/adhd/preflight/resolve/host-evidence/model-evidence/gen-agents/capabilities`, Aurelio router, owner decisions recorded | PARTIAL (sources above) |
| 4 Live | two real child sessions (`claude -p "/councilflow:flow ..." --plugin-dir`), disposable repos | PASS for the failure/retry path |

## D. Files

Contracts/docs/site as in Stage 1. Verification and enforcement logic: `plugins/councilflow/skills/flow/scripts/cf.py`, `cfcaps.py`, `capabilities.json`, `templates/`, `SKILL.md`. Agents: `plugins/councilflow/agents/flow-*.md` (generated). Tests: `tests/test_flow_integrity.py` (new), `tests/test_flow_capabilities.py` (new), `tests/test_flow_v2.py` (updated to the new contract; no assertion removed without a stronger replacement), `tests/test_routing_encoders.py` (the fastembed-not-imported check now runs in a fresh interpreter, because 2.x tests legitimately load fastembed in-process), `tests/fixtures/claude-debug-subagent-excerpt.log`. Release zips rebuilt with the repo's own builders.

## E. Infrastructure

| | Identity | Readiness enforced by | Live evidence |
|---|---|---|---|
| Headroom | headroomlabs-ai/headroom, pip headroom-ai 0.45.0, MCP `headroom` | package version + `claude mcp list` Connected (mandatory); proxy 127.0.0.1:8787 optional probe (owner decision: MCP only) | preflight PASS in both live runs; proxy not running; canary: compress kept criteria/paths verbatim, retrieve returned the exact original; found that Headroom's `<<ccr:...>>` marker was not caught by `check-packet` (fixed, tested) |
| Semantic router | aurelio-labs/semantic-router 1.3.1, IndexedRouter + FastEmbed bge-small (cached, offline) | canary route in preflight; packet records engine; completion rejects an unflagged non-Aurelio route | live packets routed `simple_change` by `aurelio-labs/semantic-router`; before this work the repo did not use Aurelio at all |
| Codebase Memory | DeusData codebase-memory-mcp 0.12.1 (plugin) | Connected + saved `index_status` judged against git (ready, root, latest commit, modified files) | live Lead indexed the repo, saved status, preflight PASS; stale detection observed for real on this repo |

## F. Methodology skills

Registry (`capabilities.json`) holds source, version/commit, pinned SKILL.md hash, roles, categories, triggers and limitations for each. Runtime loading is evidenced from Claude Code's debug log (`[Agent: ...] Preloaded skill '...'`), observed in the live runs for: `ponytail:ponytail`, `andrej-karpathy-skills:karpathy-guidelines` (installed 2026-12-01 at upstream commit 2c60614 with owner approval), `antislop:antislop` (owner-designated Anti-Slop Engineering), `antislop:antislop-code` (Worker); `antislop:antislop` (Verifier). Frontend/full-stack/documentation bundles are resolved and configured but were not run live. Ponytail "ultra" is a level of one skill, selected by the agent's instruction text; whether the level took effect is not host-verifiable. Unresolved: see A.

## G. Verification integrity

| Bypass (old cf.py) | Reproduction (`baseline: repro-old.txt`) | Now |
|---|---|---|
| Hand-written PASS verdict accepted | `next` said `done` | needs a recorded dispatch + matching nonce + unchanged packet/report/check hashes |
| Exit-0 command → PASS | `check` wrote a PASS verdict, `next` said `done` | `check` writes `check-aN.json` (`independent:false`); Verifier must assess every command; a command judged meaningless cannot support a pass |
| `end verified` with no packet/verdict | exit 0 | refused unless the run directory proves completion; `log` cannot write start/end |
| Retry dropping a criterion | `next` said `dispatch_worker` | every packet must equal the pinned baseline (missing/modified/reordered/added/duplicate/malformed rejected) |

All 5 reproduction tests fail on the old `cf.py` and pass now (`CF_UNDER_TEST=<old cf.py>`); 49 of 50 integrity tests fail on the old file. Seven mutations of the new enforcement (stage-3 evidence ignored, nonce unchecked, baseline compare skipped, end unchecked, meaningless command allowed, unresolved not blocking, check completing alone) were each caught by the suite. Trust limits: `docs/councilflow-2.0.md`, "Trust boundaries".

## H. Live run (`live-run-2/`)

Task: add `slugify` to a fixture repo; three command criteria from an owner file; owner-staged incomplete first attempt (AC3 deliberately left out). Trace: criteria pinned (sha256 `2e0d7d60…`) → classify `backend` → ADHD not triggered → preflight PASS (3/3) → Planner skipped by size gate → packet routed by Aurelio → worker bundle resolved → Worker a1 (agent `aff08a50…`, 4 skills preloaded, claude-sonnet-5-5) → check FAIL on AC3 → Verifier a1 FAIL (nonce matched) → retry packet with identical criteria + prior_failure → fresh Worker a2 (agent `aeaef404…`) → check PASS → Verifier a2 PASS → `end verified` with evidence hashes. Re-checked independently afterwards: criteria identical in both packets, nonces match, `verify_completion` OK, AC commands and the unittest suite exit 0. `live-run-1/` is the earlier run that reached a Verifier PASS but stopped on a Lead JSON transcription error (it fixed nothing by hand, as instructed); that led to `cf.py save-json` and to the host-log parser and check-FAIL→Verifier fixes. Raw debug logs are not stored; `host-debug-excerpt.log` keeps only preload, model, request-source and completion lines, with paths redacted.

## I. Tests

Commands: `python -m pytest -q tests` (full), `python -m pytest -q tests/test_flow_v2.py tests/test_flow_integrity.py tests/test_flow_capabilities.py`, `CF_UNDER_TEST=<old cf.py> python -m pytest -q tests/test_flow_integrity.py`, `cf.py doctor`, `cf.py gen-agents --check`, `claude plugin validate plugins/councilflow`. Baseline before changes: `baseline-tests.txt` (5 failures, all Windows symlink privilege, `WinError 1314`); the same 5 remain and are environmental.

## J. Residual risks

| Risk | Rank | Note |
|---|---|---|
| Frontend/full-stack Verifier blocked (unresolved accessibility/UX source) | High | blocks UI tasks until the owner names a source |
| Any role with Bash can run `cf.py` and read the nonce | High | documented; needs owner-level `permissions.deny` or an external signer |
| Pinned SKILL.md hashes are machine-specific | Medium | re-pin deliberately per install |
| Aurelio threshold from 12 measured phrases, not a fitted calibration | Medium | off-vocabulary tags return NO_MATCH |
| ADHD and Planner paths not run live | Medium | covered offline only |
| Host evidence needs `--debug-file`; without it loading/model stay `unverified` | Low | recorded honestly, not blocking |
| Headroom proxy not routed | Low | owner chose MCP-only |

## K. Git

Branch `site-luxe-honesty-ledger`, HEAD `dbdd086`, no commits created, nothing pushed. All changes are in the working tree.

## L. Acceptance matrix

| Requirement | Status | Evidence | Remaining issue |
|---|---|---|---|
| Four-role, Claude Code-native contract in active docs | PASS | Stage 1 files; test_skill_files | none |
| v1 unchanged | PASS | no diff under `.agents/`, `skills/run/`, `.codex/` | none |
| Four bypasses closed, regression-tested old vs new | PASS | G | none |
| Command-only needs check + independent Verifier | PASS | CommandOnlyGateTests; live run | none |
| Criteria pinned, retry drift rejected | PASS | BaselineTests; live packets | file-level trust limit |
| Trust boundaries documented | PASS | docs "Trust boundaries" | — |
| Single capability registry | PASS | capabilities.json; GeneratedAgentTests | — |
| Infrastructure identities (Aurelio, DeusData, Headroom) | PASS | E | — |
| Infrastructure readiness enforced | PASS | InfrastructureTests, MemoryProbeTests; live preflight | — |
| Headroom used inside a live CouncilFlow run | UNVERIFIED | connectivity only; separate canary | — |
| Deterministic classification and bundles | PASS | ClassificationTests, BundleTests | — |
| Missing/disabled/malformed/drifted/unresolved skill blocks role | PASS | BundleTests | — |
| Runtime skill loading evidenced | PASS | host debug log, live runs 2 and 3 | backend, frontend, Tailwind and ADHD Planner bundles; full-stack and pixel not run live |
| Skill application independently assessed | UNVERIFIED | `applied` stays unverified | needs a Verifier rubric |
| ADHD trigger rule | PASS | AdhdTests | — |
| ADHD parallel execution live | PASS | live-run-3/planner-adhd: nested branches with the Planner as parent, overlapping in the host log, ids match `parallel_evidence` | cf.py does not itself check `parallel_evidence` against the host log |
| Planner skip cannot bypass enforcement | PASS | BundleTests; live run | — |
| Planner path live | PASS | live-run-3: base Planner (frontend, Tailwind) and ADHD Planner, each `verified`; a rejected draft is set aside and re-dispatched | — |
| Effective model recorded and mismatch blocks | PASS | ModelEvidenceTests; live host log | — |
| Fresh Worker per attempt | PASS | distinct host agent ids; completion check | — |
| Live failure → retry → verified | PASS | H | — |
| Frontend/full-stack bundles usable | PASS (frontend) / UNVERIFIED (full-stack) | live-run-3/frontend-2-verified: `flow-worker-frontend`, `flow-verifier-frontend`, `rendered_evidence` | full-stack not run live; Verifier used headless Edge/Chrome from Bash (desktop browser tools absent in CLI) |
| Tailwind / pixel tasks | PASS (Tailwind) / UNVERIFIED (pixel) | live-run-3/tailwind-2-verified: `flow-worker-frontend-tailwind`, `tailwind` + `react` preloaded | pixel not run live |

## Update, same day: remaining sources named by the owner

- Tailwind tasks: `tailwind` + `react` (local user skills, pinned by hash; upstream not named). Trigger: "tailwind" in criteria or files, frontend categories only.
- `antislop-pixel`: antislop plugin updated to 4.0.1 (commit 6437589, miqdadbadjuber/anti-slop) with owner approval; all antislop skills re-pinned.
- Accessibility/UX review: `antislop-human` (already in the frontend Verifier bundle); the separate unresolved entry was removed.
- Keyword-triggered skills now get generated agent variants (20 agents in total), because a subagent's `skills:` list is fixed at dispatch.

Effect on A and L: the three BLOCKED rows are now resolved and configured. Frontend, full-stack, Tailwind and pixel bundles have **not** been run live, so they remain UNVERIFIED at runtime, as do the live Planner and ADHD paths.

## Update: live run 3 (`live-run-3/`)

Five real `/councilflow:flow` child sessions in throwaway repos. Three ended `verified` and prove the paths that were configured but never run: frontend (`flow-worker-frontend` + `flow-verifier-frontend` with `rendered_evidence`, base Planner), Tailwind (`flow-worker-frontend-tailwind` with `tailwind` and `react` preloaded), and Planner + ADHD (`flow-planner-adhd` spawning real parallel nested branches). Two ended `escalated` and are kept: one exposed a CF defect (no recovery from a rejected Planner draft), the other was a fixture error that CF correctly refused to verify. Each run was re-checked outside the child session (criteria, nonces, `verify_completion`, host preload/model lines, distinct agent ids, command reruns). Fixes: static-page script classification, rejected-draft recovery, and the Planner template's criteria shape, with tests. Still UNVERIFIED live: full-stack and pixel bundles, Headroom compression inside a run, skill *application*. Details: [`live-run-3/README.md`](live-run-3/README.md).
