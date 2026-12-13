# 11 — Response to GPT's Plan Review (Revision 2)

GPT reviewed this plan at `94e0e87` (verbatim: `sources/gpt-review/GPT-review-2026-12-13.md`). Verdict: direction approved, specification not ready until corrected. Every finding below was checked against the plan text and, where relevant, the 2.x source. Status: **Fixed** (plan changed) · **Partly** (changed, with a stated limit) · **Pending** (needs an Owner decision).

## Principal findings

| # | Finding | Assessment | Status | Change |
| :- | :--- | :--- | :--- | :--- |
| P1 | Scope gate lost 2.x's start-snapshot guarantee; pre-existing dirty/staged/untracked work can't be told apart from the Worker's | **Correct — a real hole introduced by the merge.** The plan said "git diff + untracked" without defining the comparison base | Fixed | `start-snapshot.json` + `start-files/` (02 §3, 05 §3), "changes since start" definition, scope gate compares against the snapshot (02 §5), invariants 4 and 6, M1 tasks/tests. Ported from 2.x `cfexec.start_snapshot` in trimmed form |
| P2 | Command meaningfulness not enforced at completion | **Correct.** The field existed in the verdict schema but no invariant required it | Partly | One entry per command criterion, no missing/duplicate/unknown ids, non-empty basis + resolvable evidence refs, PASS refused on any meaningless command (05 §3, invariant 4). **Limit:** `cf` can check presence, consistency and references; it cannot grade whether reasoning is "substantiated" — that stays the Verifier's judgement, and the docs say so |
| P3 | Skill delivery ≠ enforcement; `skills_read` is self-reported | **Mostly already stated** (03 §4 called it structural, not proof), but product wording needed to be explicit | Fixed | Three-guarantee table + product language rule ("delivered/acknowledged", never "applied" without checked evidence) in 03 §4 |
| P4 | Replaceable role implementations underspecified; needs compatibility contract and trust modes | **Direction correct** and consistent with the Owner's "swappable per-role skins" idea. Partly overstated: the gates already validate artifacts regardless of who wrote them, so a custom Worker cannot self-approve. What was missing is small | Pending (D11) | Thin model drafted in 03 §4b: `implements`, one implementation per role, canonical schemas unchanged, Verifier independence rules, `contract` version range, `trust` labels with no authority. Three-layer principle added (02 principle 11). The five "previous decisions" GPT cites are not recorded in the repo or this plan's sources — the Owner confirms or corrects them in D11 before M4 |
| P5 | Pause/resume lacks a recovery contract for interrupted roles, partial changes, attempt numbering, side effects; `--override` missing from the CLI | **Correct** on all points, including the CLI inconsistency | Fixed | Recovery contract (02 §4): not-started / completed / interrupted; interrupted Worker → fresh Worker with `partial_state`, optional `--reset` to start content; interrupted attempts count, `--extra-attempt` to raise the limit; interrupted Verifier voids the nonce; `side_effect` steps require an Owner declaration on resume. CLI flags added (05 §2); invariants 7–9 |

## Smaller findings

| Finding | Status | Change |
| :--- | :--- | :--- |
| Who determines task categories for conditional skills | Fixed | `cf` assigns from task text + `writes` paths via `routes.json`; Planner/Lead may add with a reason, never remove (03 §2a); `categories` in packet schema |
| Start snapshot absent from run artifacts | Fixed | See P1 |
| Strict profile couples mutation probing and skill pinning although D2 and D4 are separate | Fixed | Two independent switches `mutation_probe` and `strict_pins`; `strict` is only a preset (03 §2a, 05 §2, D2) |
| Lead answering on the Owner's behalf needs a boundary | Fixed | Lead answers only from recorded sources, logs each `lead_answer` with its source, escalates otherwise (02 §1) |
| Global/repo profile merge ambiguous | Fixed | Per-role merge: scalars replace, lists union by id, `exclude` to drop a global item (03 §2a) |
| Atomic transitions and concurrent access unspecified | Fixed | Temp-file + fsync + `os.replace`; run lock with stale-lock reporting and `--break-lock` (02 §3, invariant 12) |
| Ledger tamper detection needs a concrete mechanism and limits | Fixed | Hash-chained ledger + per-file hashes, checked on every verb; explicit limits under D-10 (05 §5) |
| Optional skill could become a mandatory completion gate through evidence keys | Fixed | Evidence keys gate only `required` skills; optional skills produce recorded gaps; undelivered skills contribute nothing (03 §4 step 5, invariant 4) |
| M0 must not become another corrective-audit phase | Fixed | M0 timebox and scope rule (06 M0, 09 rule 7) |

## Agreed and unchanged
Boring-core principle, four canonical roles, no nested subagents, portable core + thin adapters, optional Headroom, sequential before parallel, roadmap shape M0–M8.

## Net effect on the plan
Two guarantees restored that the merge had weakened (start snapshot, meaningfulness), one recovery contract written, one extension model drafted for Owner decision, several ambiguities removed. No new roles, no new mandatory dependencies, no host or long-run claims added.
