# ADR-002 — CouncilFlow 3.0 Owner decisions

**Status:** Accepted, 2026-12-13.
**Plan:** `docs/councilflow-3.0/` (revision 5). Baseline `main` @ `e0c142f` (2.2.0).
**Owner's words:** "GO ahead green on all 1 - 12." Recorded as: every decision D1–D12 accepted at the plan's recommendation.

## Decisions

| ID | Decision | Accepted option |
| :--- | :--- | :--- |
| D1 | Cross-platform | Linux + macOS offline tests in CI from M0, beside Windows; live runs per OS only when recorded |
| D2 | Mutation probe | Opt-in `mutation_probe`, independent of D4; every PASS carries a `cf`-validated meaningfulness assessment per command criterion |
| D3 | Skill model | `skills-profile.json` + optional per-skill sidecar, delivered and checked by the workflow |
| D4 | Skill hash-pinning | Opt-in `strict_pins` |
| D5 | Lead context compression | Optional `context` plugin slot, never a core blocker; the Owner's profile may mark it required |
| D6 | Multiple Workers | Single Worker per attempt until M7; sequential slices M7; parallel only as a benchmarked M8 experiment |
| D7 | Second host | Codex CLI |
| D8 | Code location | New `councilflow/` package (under `src/` per OD-2) on a `v3` line; tag `v2-final` first; 2.x untouched |
| D9 | Dashboard | Out of core; optional read-only viewer later (M8) |
| D10 | Live-run budget | Small fixed budget, about 5–8 real runs through M5 |
| D11 | Extension model | Thin model in `03-skills-and-installer.md §4b` (`implements`, `contract`, `trust`); no signing or sandboxing in 3.0 |
| D12 | Release package | GitHub Release asset; no committed zip (from M5) |

## Existing direction

ED1–ED5 (`07-risks-and-decisions.md §3`) are confirmed through D11, whose accepted option is defined as implementing them. OD-1 (Lead skills, `FINALIZE`) and OD-2 (clean layout) were decided by the Owner earlier (`12-owner-additions.md`).

## Scope of the authorization

Each milestone still ends at its acceptance record (`reports/3.0/mN-acceptance.md`). Pushing, tagging on the remote, merging into `main` and live runs that spend budget (D10) remain separate Owner actions.
