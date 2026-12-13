# M4 acceptance: skills profile, installer, enforcement

**Date:** 2026-12-13. **Branch:** `m3-m4-core`. **Host:** Claude Code 2.1.346, Windows 11. **Live code:** frozen copy of commit `348a982`, installed with `cf adapter install --layout plugin`.

## What exists

| File | Role |
| :--- | :--- |
| `src/councilflow/skills.py` | Profile (`cf-skills-profile-1`) load, validation and global + repo merge; sidecar `councilflow.json`; discovery from `installed_plugins.json` and `~/.claude/skills`; categories; overlap and conflict detection; conditional resolution at `cf packet`; role implementations (03 §4b) |
| `src/councilflow/installer.py` | `cf init` (interview or `--non-interactive`), `cf doctor`, `cf skills list\|explain`, recommended and 2.x-like presets |
| `src/councilflow/gates.py` | `skills_read` acknowledgement, evidence keys, `skill_assessments` (`skill_verification: verifier`), `strict_pins` |
| `src/councilflow/cli.py` | `cf finalize` (OD-1): report-only stage after `VERIFIED`, ends `CLOSED` |
| `src/councilflow/adapters/claude_code.py` | profile skills preloaded through the agent `skills:` frontmatter; implementation templates replace the role body, the cf footer is kept |
| `src/examples/tdd-worker/` | example alternative Worker pack outside core, with an evidence key |

## Acceptance criteria

| Criterion | Evidence |
| :--- | :--- |
| Fresh install → interview → profile → run delivers skills with no manual naming | `test_fresh_install_then_run_delivers_skills_with_no_manual_naming`, `test_interactive_interview`; live run A: the Worker packet carried `karpathy-guidelines` and `ponytail` as required skills from the profile, and the Worker acknowledged both in `skills_read` [VERIFIED] |
| Overlap and conflict reported | `test_overlap_and_conflict`, `test_conflicting_skills_pause_the_start`, `test_conflict_refused_unless_allowed` [VERIFIED] |
| A missing required tool pauses (does not end) the run | `test_missing_required_skill_pauses_at_start`, `test_missing_conditional_skill_pauses_at_packet`, `test_doctor_is_fast_and_reports_missing_required`; live run B [VERIFIED] |
| Core contains no category agent files | `test_core_ships_no_category_agents_or_third_party_skills` [VERIFIED] |
| An alternative Worker implementation runs through the same gates and cannot produce an accepted verdict | `test_alternative_worker_cannot_produce_an_accepted_verdict`, `test_same_package_cannot_be_worker_and_verifier`, `test_tdd_worker_example_is_a_valid_implementation_with_evidence_key` [VERIFIED] |
| Product text says delivered/acknowledged, never "applied" | `test_product_text_never_claims_skills_applied` [VERIFIED] |
| FINALIZE: a code change during finalize is rejected and the run stays `VERIFIED` | `test_code_change_during_finalize_is_rejected_and_run_stays_verified`, `test_unavailable_tools_are_gaps_never_unverify`; live run A finalized [VERIFIED] |
| Planner actually dispatched in a live run (open issue #5) | live run A: `planner/PLAN-1.json` accepted, Planner subagent on sonnet [VERIFIED] |

## Live runs

| Run | Task and setup | What happened | Outcome | Cost / time |
| :--- | :--- | :--- | :--- | :--- |
| `m4-live/run-a-skills-planner-finalize` | Add discount codes across 4 files. Repo profile: Lead skills `codebase-design` and `improve-codebase-architecture` plus the codebase-memory MCP; Worker skills `karpathy-guidelines` and `ponytail`, both required | The Lead read both Lead skills from the paths `cf start` returned, indexed the repo with codebase-memory, dispatched Planner (sonnet) → Worker (sonnet) → `cf check` 5/5 → Verifier (opus) PASS → `cf end verified` → FINALIZE: a report-only architecture review and a backlog, re-index `done`, 0 gaps | `VERIFIED`, `CLOSED`; `state.verify()` passes | $1.07 / 185 s |
| `m4-live/run-b-missing-tool` | Profile requires the CLI tool `acme-lint`, which is not installed | `cf start` paused: `preflight: CLI not on PATH: acme-lint`. The Lead told the Owner once what was missing, offered retry/skip (needs override)/abort, and stopped | `PAUSED`, attempt not started; `state.verify()` passes | $0.19 / 10 s |

Harness note: run B's plugin folder was a copy of run A's, so its install manifest names run A's paths. Both shims point at the same frozen source. The Lead in run B noticed and mentioned the path difference. This is a test-harness artifact, not product behaviour.

## Not checked

- The Verifier skill path (`skill_verification: verifier`) ran only in unit tests, not live.
- Run A's Verifier built its own copy of the base code outside the repo, in the scratch folder. That is allowed, but cf does not record it.
- CI on the commit after `348a982`: the ubuntu job failed one test (`test_non_interactive_recommended_profile_and_brief`) because the runner has no `claude` on PATH. The test now stubs host detection; see the M5 commit.
