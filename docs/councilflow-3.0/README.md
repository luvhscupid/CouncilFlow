# CouncilFlow 3.0 — Combined Spec and Implementation Plan

**Status:** Plan. Not an implementation authorization by itself (see `CLAUDE.md`). Each milestone starts only when the Owner says go.
**Baseline:** `main` @ `e0c142f` (2.2.0), reviewed 2026-12-13.
**Sources merged:** two independent plans, one from Grok and one from Gemini, kept verbatim in `sources/grok/` and `sources/gemini/`. Where they disagreed, the ruling and reasoning are in `10-merge-notes.md`.
**Revision 2 (2026-12-13):** corrections from GPT's independent review (verbatim in `sources/gpt-review/`), mapped finding-by-finding in `11-review-response.md`.
**Revision 3 (2026-12-13):** GPT's second-round findings on revision 2 (index/HEAD scope boundary, full artifact integrity inventory, override semantics, README wording, D11 recording) — `11-review-response.md` §Round 2.
**Revision 4 (2026-12-13):** GPT round 3 — index restore on reset, refs boundary, write-ahead ledger commit protocol, role-implementation loading, separate `skill_verification`, category timing. **Plan frozen** pending Owner decisions; next review is against implementation and tests (`11-review-response.md` §Round 3).
**Revision 5 (2026-12-13):** Owner additions OD-1 (Lead skills, `FINALIZE`) and OD-2 (clean layout) — `12-owner-additions.md`.

---

## One-paragraph summary

CouncilFlow 3.0 keeps the four roles (Lead, Planner, Worker, Verifier) and the rule that only the Lead talks to the Owner, but turns the *council* into a small, boring, host-portable state machine (`cf`, Python stdlib only). Everything clever moves out of the core: the 21 hardcoded capabilities, the 20 generated category agents, the mandatory Headroom gate and the bundled dashboard all leave the default path. Users bring their own skills; a short installer interview (`cf init`) discovers them, flags overlaps, and writes a `skills-profile.json`. On every run the workflow **delivers** those skills, requires them to be **acknowledged**, and **checks** any evidence they declare, so no agent has to remember to use a skill. A missing tool pauses the run with a fix offer instead of ending it, and long runs survive through on-disk checkpoints and `cf resume`, not through a bigger Lead context. Portability is "portable core + thin generated adapters per host": Claude Code first, Codex second, other hosts only once each has a recorded live run.

The council is boring. The skills plugged into it are not — they are there for a reason, and the workflow's job is to make sure selected skills are delivered and acknowledged, and that their declared evidence requirements are checked.

CouncilFlow controls the guarantees, not the methods: integrity is core-owned, intelligence (role implementations, skills, models) is replaceable, host integration is adapter-owned (`02-architecture.md`, principle 11).

## Reading order

| File | What it is |
| :--- | :--- |
| `README.md` | This summary, decisions, versioning |
| `01-current-state.md` | Evidence-labeled review of 2.2.0 at `e0c142f` (re-checked for this merge) |
| `02-architecture.md` | Roles, lifecycle state machine, artifacts, gate table, pause/resume, long-run design |
| `03-skills-and-installer.md` | Skill model, `skills-profile.json`, optional skill sidecar, `cf init` interview, enforcement |
| `04-host-portability.md` | Host capability matrix, adapter design, rules for claiming a host |
| `05-spec.md` | The concrete spec: CLI verbs, file layout, JSON schemas, invariants |
| `06-roadmap.md` | Milestones M0–M8 with tasks, acceptance criteria and test commands |
| `07-risks-and-decisions.md` | Risks, undecided items with recommendations, Owner decision log |
| `08-migration.md` | 2.x → 3.0: what is kept, retired, moved |
| `09-handoff.md` | Milestone-by-milestone instructions for the executing coding agent |
| `10-merge-notes.md` | Where Grok and Gemini disagreed and how each conflict was resolved |
| `11-review-response.md` | GPT's review findings and the exact change made for each |
| `12-owner-additions.md` | Owner additions: Lead skills + `FINALIZE` stage (OD-1), clean folder layout (OD-2) |
| `13-observation-merge.md` | Proposal: how the private observation-supervisor spec fits onto M3–M8 without conflict, and what needs Owner approval |
| `sources/` | The two original plans, unedited |

## Decisions the Owner makes before M1

Full table with options in `07-risks-and-decisions.md`. Short form:

| ID | Decision | Recommendation |
| :--- | :--- | :--- |
| D1 | Officially support Linux + macOS (offline tests + CI) as well as Windows | Yes, in M0 |
| D2 | Mutation probe: core default or opt-in | Opt-in `mutation_probe`; every PASS must carry a `cf`-validated meaningfulness assessment for each command criterion |
| D3 | Skill model: `skills-profile.json` + optional per-skill sidecar, delivered and checked by the workflow | Yes |
| D4 | Hash-pinning of skills: default or opt-in | Opt-in (`strict_pins`) |
| D5 | Headroom / Lead context compression | Optional `context` plugin slot, never a core blocker; the Owner's own profile may mark it required |
| D6 | Multiple Workers / cheap-vs-strong split | Single Worker per attempt until M7; sequential slices M7; parallel only as a benchmarked experiment (M8) |
| D7 | Second host after Claude Code | Codex CLI |
| D8 | Where 3.0 code lives | New `councilflow/` package on a `v3` line; tag `v2-final` first; 2.x untouched |
| D9 | Dashboard | Out of core; optional read-only viewer later |
| D10 | Live-run budget for M2/M5/M6 acceptance | Approve a small fixed budget up front (≈5–8 real runs total) |
| D12 | Release package location | GitHub Release asset instead of a committed zip |
| D11 | Extension model for replaceable role implementations (needed before M4) | Thin model in `03 §4b`, implementing existing direction ED1–ED5 (`07`); Owner confirms in one line |

## Versioning

The Owner's stated line: 2.2 is current, 2.3–2.5 are skipped, 2.6–2.9 are testing stages, then 3.0. The roadmap maps onto that:

| Release | Milestone(s) | What it proves |
| :--- | :--- | :--- |
| 2.2.x | M0 | Cross-platform green baseline, `v2-final` tag |
| 2.6 (test) | M1 | Boring core skeleton works offline with zero skills |
| 2.7 (test) | M2 | One real Claude Code run ends `verified` on the new core |
| 2.8 (test) | M3 | Pause/resume + checkpoints, killed-Lead recovery |
| 2.9 (test) | M4 | External skills, `cf init`, workflow-enforced delivery |
| **3.0.0** | M5 | Hardened release: opt-in mutation probe and pinning, docs, packaging, support matrix |
| 3.1+ | M6–M8 | Codex adapter, sequential slices, benchmarked extensions |
