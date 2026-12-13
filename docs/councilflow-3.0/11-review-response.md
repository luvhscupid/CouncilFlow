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

---

# Round 2 — GPT's review of revision 2 (`94765b4`)

GPT confirmed P1–P5 addressed and found four new issues in the revised text (verbatim: `sources/gpt-review/GPT-review-round2-2026-12-13.md`). Its status: direction, four roles, portable core approved; M0 may proceed; M1 needs the P0s closed.

| # | Finding | Assessment | Status | Change |
| :- | :--- | :--- | :--- | :--- |
| R2-P0a | Snapshot stores content hashes, not Git index state; a Worker could change the index (or ignored paths) without changing tracked content | **Correct.** Also found a related gap while fixing it: "HEAD content if unlisted" didn't say *which* HEAD, so a Worker commit could have moved the baseline | Fixed | Explicit scope-boundary table (05 §3): working tree, **index** (`index_sha256` + differing entries → `index_changed`) and **HEAD/branch** (`head_moved`) are in scope; stash/config/hooks and ignored paths (except new sensitive-pattern paths) are documented as out of scope; comparisons use the *start* HEAD; wording rule against claiming complete attribution; invariant 11b |
| R2-P0b | Ledger doesn't cover packet, check, mutation, skills-snapshot, host, checkpoint | **Correct** | Fixed | Complete artifact inventory with one integrity class per file (05 §5): immutable-after-start, immutable-once-written, immutable-once-accepted, `cf`-mutable, append-only. Files not in the inventory can't influence a transition. `checkpoint.md` deliberately classed as **derived and untrusted** — regenerated from `run.json` + ledger, never used as evidence — rather than hashed, because it is rewritten on every transition and must not carry authority. Invariant 11c |
| R2-P1 | Override semantics ambiguous; an overridden required skill could still block completion | **Correct** — invariant 4 would have made the run impossible to finish | Fixed | GPT's recommendation adopted as written (02 §4): profile and snapshot immutable, `skipped_with_owner_override` record, waiver limited to that item, explicit never-waivable list, "Degraded guarantees" first in summary; invariant 7b |
| R2-P1 | README overpromises ("make sure they actually get used") | **Correct** | Fixed | README now says delivered, acknowledged, declared evidence checked |
| D11 | Record the five earlier decisions as existing direction rather than reopening them | Agreed in form. They are still not written in the repo, so they are recorded as **existing direction ED1–ED5**, mapped to where 3.0 implements each, with a one-line Owner confirmation pending — not as new questions | Fixed | `07 §3`; `03 §4b` now references ED1–ED5 and states that a Worker implementation can never be the Verifier |

GPT's closing recommendation — freeze the M1 contract and make the next review against implementation and tests, not another architecture round — is adopted: after the Owner closes D1–D11, no further plan revisions before M1 except to fix a contradiction found while implementing.

---

# Round 3 — GPT's review of revision 3 (`b8d1051`)

GPT: architecture approved; M0 may proceed; M1 not to be authorized until the first three items (integrity and recovery) are settled; the other three close as contract details. Verbatim: `sources/gpt-review/GPT-review-round3-2026-12-13.md`.

| # | Finding | Assessment | Status | Change |
| :- | :--- | :--- | :--- | :--- |
| R3-P0 | `retry --reset` restored files but not the index, so a stage-only change survives the reset; `index_sha256` overstated coverage | **Correct** on both | Fixed | Snapshot now stores the full index-entry list (`mode, blob, stage, path`) so it can be restored: `read-tree --reset <start head>` + `update-index --index-info`, hash re-checked, reverted from a backup if the check fails, refused with manual steps if a blob is missing. HEAD changes are never auto-rewritten (commands printed instead). Renamed to `index_entries_sha256`; covered vs not-covered index state listed explicitly (02 §4, 05 §3; invariant 11d; stage-only test in M1) |
| R3-P1 | Refs boundary contradicted itself | **Correct** | Fixed | GPT's recommended option: only HEAD and the current branch are enforced; all other refs, tags, stash, reflog explicitly out of scope and stated as "not detected" (05 §3) |
| R3-P1 | `run.json` rename and ledger append are two writes; a crash between them leaves unauthorized state | **Correct** — atomic rename only covered single files | Fixed | Write-ahead commit protocol with the ledger as commit point: `.pending` files → `prepare` entry → renames → `commit` entry; deterministic roll-forward / roll-back recovery at the start of every verb; torn-final-line rule; `CF_CRASH_AT` test hook covering every boundary; invariant 12b (05 §5a, 02 §3, M1) |
| R3-P1 | Role implementation has no loading mechanism | **Correct** | Fixed | Minimal package layout, resolution rule via profile + recorded path, `cf`-appended canonical contract footer the implementation can't remove, delivery into host agent files with hash check at `cf start`, enumerated preflight failures (03 §4b) |
| R3-P1 | "Advisory unless strict" mixed skill verification into the strictness preset | **Correct** | Fixed | Separate `skill_verification: evidence (default) \| verifier`; `verifier` adds required `skill_assessments` in the verdict; documented guarantees follow the setting (03 §4 step 6, 05 §3–4) |
| R3-P2 | Categories assigned at `start` but depend on `writes` from the later packet | **Correct** | Fixed | Provisional categories at `start` (task text, drives Planner skills); final categories and Worker/Verifier conditional skills resolved and frozen at `cf packet`, with a packet-scoped preflight (03 §2a, 05 §2) |

**Plan freeze.** With these closed, GPT's three M1 blockers are resolved in the text. Per both reviewers' recommendation, the plan is now frozen pending the Owner's decisions (D1–D11, ED1–ED5). The next review targets the M0/M1 implementation and its tests — especially snapshot/reset, the commit protocol under crash injection, and the adversarial cases — not the architecture.
