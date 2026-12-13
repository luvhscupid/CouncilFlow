# 07 — Risks and Decisions

## 1. Risks

| Risk | Likelihood | Impact | Mitigation |
| :--- | :--- | :--- | :--- |
| Simplification drops a gate that was catching real false PASSes | Medium | High | Keep pin, nonce, locked FAIL, scope, check, independent Verifier, attempt limit. Mandatory, cf-validated meaningfulness assessment by the Verifier. Opt-in `mutation_probe` restores the full probe. Start snapshot kept. Port 2.x red-team cases as v3 tests. |
| Development stalls again on integrity polish | High (history) | High | Acceptance = product capability. New gate needs a named failure (`02 §5`). No "corrective pass" without a milestone. |
| Skills model becomes the new complexity sink | Medium | Medium | Sidecar optional and tiny; interview ≤ 5 questions; no skill may add a role or a core gate. |
| Host formats drift | High | Medium | Adapters isolated, generated, re-checked at each spike; core has zero host code. |
| Skill "enforcement" overpromised on non-Claude hosts | High | Medium | Say exactly what is checked (delivery, acknowledgement, tools, evidence keys) and what is advisory (actual application). |
| Pause/resume works in tests but not live (host session state lost) | Medium | Medium | Resume depends only on the run dir + checkpoint, never on in-memory host state; interrupted roles are never continued, always replaced by a fresh one. Live test in M3. |
| Repeated external side effects after an interrupted attempt | Low–Medium | High | Packets mark `side_effect` steps; resume refused until the Owner declares what ran; `unknown` escalates. |
| Role implementations re-bloat the core (2.x pattern) | Medium | Medium | Thin extension model only; implementations change method, never schemas or authority; no signing/sandbox layer in 3.0. |
| Long-run context rot still happens | Medium (unproven) | High | Pointer-only Lead, fresh roles, checkpoint, model choice per role; no "2 h" claim until M7 records one. |
| Windows vs POSIX shell differences in criterion commands | High | Medium | Platform-shell runner, tree kill per OS, CI on 3 OSes, examples use test runners. |
| Tamper by an agent with filesystem access | Inherent | Low (accepted, D-10) | Tamper-evident hashes in ledger, not a sandbox. |
| 2.x users stranded | Medium | Medium | `v2-final` tag, side-by-side install, `.councilflow/lib/` separate from `v2/`, migration guide. |
| Live-run spend blocks acceptance (as D-14 did) | Medium | Medium | D10: approve a small fixed live budget up front. |

## 2. Undecided items — evaluation

**Multiple Workers / cheap vs strong models.** No repo evidence yet that splitting lowers CPAT; cheap-model failures add retries and Verifier runs. Per-role model choice (Lead Opus, Planner/Worker Sonnet, Verifier strong) already gives most of the cost control with zero coordination risk. → Single Worker through M5, sequential slices M7, parallel fleet as an M8 experiment.

**Lead context compression (Headroom).** The Owner wants it for the Lead because everyone relies on the Lead and built-in compaction alone won't help. Both reviews found no live proof, and 2.x's mandatory gate is exactly the "missing capability blocks the run" problem. → First-class optional `context` slot (M3/M4). The Owner may mark it `required` in his own profile today; it becomes a recommended default only after the M8 ≥ 90 min benchmark.

**Mutation probe.** Grok kept it in core; Gemini demoted it. → Opt-in `mutation_probe` (M5), independent of `strict_pins`. The default defence is the Verifier's mandatory, `cf`-validated meaningfulness assessment for every command criterion (`05-spec.md §3`). See `10-merge-notes.md`.

**ADR-001 adaptive execution.** Research only. Only its slice-readiness idea is reused (M7).

**Python 3.11+ on user machines.** Already the 2.x baseline, zero dependencies. → Keep; reconsider a single binary only if a real user is blocked.

## 3. Existing direction carried into 3.0

Reported by GPT (review round 2) as Owner decisions from earlier CouncilFlow 3.0 discussions held in GPT sessions; they are not yet written anywhere in this repo. Recorded here as **existing direction**, not reopened as new questions. Status: *carried forward — Owner confirmation pending* (a one-line "unchanged" closes it).

| ID | Existing direction | Where 3.0 implements it |
| :--- | :--- | :--- |
| ED1 | Shared orchestration ownership | Core owns integrity (Layer 1); users/community own role implementations and skills (Layer 2) — `02` principle 11 |
| ED2 | Hybrid role replacement | Canonical role contracts + replaceable implementations; methodology replaceable, authority not — `03 §4b` |
| ED3 | Hybrid compatibility boundaries | Versioned canonical schemas + `contract` ranges on implementations — `03 §4b`, `05` invariant 13 |
| ED4 | Open core control | Core contract, schemas and gate table are public and documented; gates are fixed by core, not by extensions — `02 §5`, `05` |
| ED5 | Multi-host ecosystem | Portable core + thin adapters; host claimed only with live evidence — `04` |

### Owner decisions added 2026-12-13 (stated by the Owner, `12-owner-additions.md`)

| ID | Decision | Status |
| :--- | :--- | :--- |
| OD-1 | Lead always has skills; `FINALIZE` stage re-indexes the project and runs `improve-codebase-architecture` + `codebase-design` (report-only) | Decided by Owner |
| OD-2 | Clean layout: root = `tools/ lib/ src/ bin/ README.md LICENSE`; council writes to dated, numbered, per-role folders under `lib/`; junk goes to `bin/` | Decided by Owner |

## 4. Owner decision log

| ID | Question | Options | Recommendation | Owner decision | Date |
| :--- | :--- | :--- | :--- | :--- | :--- |
| D1 | Cross-platform | Windows only / + Linux + macOS offline | + Linux + macOS offline in M0; live per OS when recorded | | |
| D2 | Mutation probe | Core default / opt-in / drop | Opt-in `mutation_probe` (independent of D4) | | |
| D3 | Skill model | Profile only / sidecar only / both | Both (sidecar optional) | | |
| D4 | Skill hash-pinning | Default / opt-in | Opt-in `strict_pins` | | |
| D5 | Lead compression | Mandatory / optional slot / none | Optional slot; Owner profile may require | | |
| D6 | Multiple Workers | Now / slices later / never | Slices M7, parallel experiment M8 | | |
| D7 | Second host | Codex / Cursor / Gemini | Codex | | |
| D8 | Code location | In-place / new `councilflow/` package | New package, `v2-final` tag first | | |
| D9 | Dashboard | In core / optional viewer / drop | Optional read-only viewer (M8) | | |
| D10 | Live budget | None / small fixed / open | Small fixed (≈5–8 runs through M5) | | |
| D12 | Where the release package lives | GitHub Release asset / `src/dist/` in repo | Release asset (no committed zip; fixes the zip-bytes test failure class) | | |
| D11 | Extension model form for ED1–ED5: replaceable role implementations, compatibility contract, trust labels (`03 §4b`) | Thin model in `03 §4b` / heavier trust model / none in 3.0 | Thin model; no signing/sandboxing in 3.0 | | |
