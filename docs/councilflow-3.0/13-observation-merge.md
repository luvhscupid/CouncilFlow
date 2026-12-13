# 13 — Merging the observation-supervisor spec into the 3.0 plan

Status: **proposal, not yet Owner-approved.** Nothing in this file overrides
files 01–12, `sources/`, frozen Gate 3 records or `CLAUDE.md`. Where the two
plans disagree, the approved plan (M0–M8, D1–D12, OD-1, OD-2) stays in force
until the Owner decides otherwise; each such point is listed in §5.

Two plans are merged here:

- **Plan A**: the approved 3.0 plan (files 01–12; M0–M2 done, PRs #47–#49 open).
- **Plan B**: the "Complete Architecture and Implementation Specification" for a
  private execution-observation supervisor (Capture → Monitor → Diagnose,
  tasks 001–100, Stage 0 mandatory first).

## 1. Merge principle

Plan B is a separate **private add-on track (O-track)** that reads what Plan A
produces. It is not a redefinition of 3.0.

- `cf` state (run.json, ledger, gates) stays the single authority on run outcome.
  Observer statuses are **derived views**. They never feed a `cf` gate, and a
  gate never waits on the observer.
- The observer depends only on public, documented `cf` contracts (run layout,
  ledger format, HOST.json) and on host hook/transcript data. `cf` gets no
  import of observer code. (This preserves the M1 "zero imports from
  `plugins/`" style boundary in the other direction too.)
- Observer code and records live outside the public repo
  (`CouncilFlow-Workspace/{supervisor,run,temp}`), as Plan B requires. No global
  hooks: capture is wired per launch with `--settings`, as Stage 0 did.

## 2. Where each Plan B part lands

| Plan B part | Lands in | How it fits without conflict |
| :--- | :--- | :--- |
| Stage 0 (tasks 001–010), capture feasibility | **Done** (`CouncilFlow-Workspace/stage-0/report.md`) | 11 CONFIRMED, 8 PARTIAL, 1 UNKNOWN; GO with constraints (a)–(e). Awaits Owner go/no-go (§5 item 1) |
| Event envelope, `event_id` per occurrence, no content dedupe, `run/unbound/` | **O1** (private) | Pure capture; touches nothing in `cf` |
| Launcher-assigned execution ids and epochs | **O1 + M3** | Stage 0 showed resume keeps the same `session_id`, so the launcher must mint ids. M3 `cf resume` already starts a new attempt; the observer keys epochs on `cf`'s attempt/resume ledger entries, and only falls back to its own ids for non-`cf` sessions |
| Stale-writer rejection | **O1** | Matches `cf`'s run lock and one-RUNNING-run check (`cli.py:131`, `:290`); the observer applies the same idea to its own records only |
| Three status dimensions (execution / verification / applicability) | **O2** as observer vocabulary; **M3** mapping table | `cf` keeps `RUNNING/PAUSED/...` + gate verdicts. A documented mapping, e.g. `cf PAUSED → execution WAITING`, `CHECK PASS → verification PASS`, `stale START-SNAPSHOT → applicability STALE`. Making the three dimensions normative inside `05-spec` is a frozen-spec change (§5 item 6) |
| Coverage `NO_GAPS_DETECTED / GAPS / UNKNOWN`, "honest UNKNOWN over unsupported PASS" | **O2** | Same spirit as Plan A's evidence rules; it applies to observer reports only |
| Constraint: background Bash "completed" is not command completion | **O2** rule | Stage 0 E09 (`backgroundTaskId` after 120 s) |
| Constraint: subagent failure is text-only, parent link only in undocumented `meta.json` | **O2**, flagged fragile | Pin to the host version in HOST.json; report UNKNOWN when `meta.json` is missing |
| Secret allowlist redaction | **O1** | Same rule as Plan A's sanitizer; open issue #6 (sanitized copies break `state.verify()`) applies here too, so keep raw hashes and redact only in derived copies |
| Lead architecture context note, hard invariants, mandatory skills | **M4** (skills profile + OD-1) | Becomes profile entries / Lead template text, delivered by the M4 installer. No new role is added; the four roles stay |
| Final architecture review | **M4 FINALIZE** (OD-1) | Runs as a FINALIZE step. The `improve-codebase-architecture` skill is unverified and has no noninteractive mode, so it stays optional until checked (§5 item 5) |
| Packaging boundary checks (no private files in the release) | **M5** | Added to the M5 release check: the zip and repo must contain no `CouncilFlow-Workspace` paths or observer records |
| §12 repo migration | **M5 task 1b** (OD-2) | Same single moves-only commit. Plan B's extra moves (see §3) need Owner approval first |
| Monitor rules M01–M04 | **O3** (private), then optional **M8** | Reads runs read-only, like the M8 "optional dashboard reading runs read-only" |
| Diagnose layer (manual, read-only) | **O4** (private), optional **M8** | Same read-only boundary |
| Hostile acceptance | **Before the 3.0.0 release decision (end of M5)** | Runs against `cf` + observer together; failures block release, not M3/M4 work |
| Task 100, owner release approval | **Owner action** | Unchanged; §5 item 9 |

### O-track order (private, each step gated on the previous)

| Step | Content | Depends on |
| :--- | :--- | :--- |
| O0 | Stage 0 | done |
| O1 | Capture: envelope, ids/epochs, unbound bucket, redaction, atomic writes | Owner GO on Stage 0 |
| O2 | Status derivation + coverage, Stage 0 constraints as rules | O1, M3 ledger entries for pause/resume |
| O3 | Monitor M01–M04 | O2 |
| O4 | Diagnose (manual, read-only) | O3 |
| O5 | Hostile acceptance | O4, M5 release candidate |

Plan A's milestone order (M3 → M4 → M5 → M6 → M7 → M8) does not change. O1 can
run in parallel with M3 because it only reads.

## 3. The one real conflict: repo layout (§12.2 vs OD-2)

| Item | OD-2 (approved) | Plan B §12.2 |
| :--- | :--- | :--- |
| `reports/` | `lib/reports/` in the public repo | moved out to private records |
| `anti-slop/` | not named (stays or goes to `lib/`) | moved out to private |
| `archive/` (v1, 2.x, gate3) | `lib/archive/`, byte-identical | removed |

`CLAUDE.md` says to preserve frozen Gate 3 records and the v1 archive pointer.
Removing `archive/` would break that. Proposed merge: **keep OD-2 as approved**.
Only *new* observer records go private. Existing `reports/` stays public. Any
removal is a separate Owner decision (§5 item 3).

## 4. What does not change

- Four roles, `cf` as authority, write-ahead ledger, gate `# Prevents:` comments.
- D1–D12, OD-1, OD-2, and the M3–M8 tasks and acceptance criteria.
- Frozen files: `docs/gate3/`, `CHARTER-AMENDMENT-001.md`, `archive/v1/`, `sources/`.
- PRs #47–#49 stay stacked and unmerged until the Owner merges them.

## 5. Items that need Owner approval

1. **Stage 0 go/no-go.** Recommendation: GO with constraints (a)–(e).
2. **Plan B is a private add-on track (O0–O5)**, not a redefinition of 3.0.
3. **§12.2 extra moves.** Moving `reports/` and `anti-slop/` private and removing
   `archive/` conflicts with OD-2 and `CLAUDE.md`. Recommendation: reject the
   removal and keep OD-2.
4. **Private location** for observer code and records (`CouncilFlow-Workspace/`
   local only, or a private git remote).
5. **`improve-codebase-architecture` skill**: source, license and a
   noninteractive adapter must be checked before it becomes mandatory.
6. **Frozen-spec edits.** Make the three-dimension status and the epoch rules
   normative in `05-spec`? Recommendation: no; keep them as a documented
   mapping in the observer.
7. **Live-run budget** beyond D10 for O1–O5 and hostile acceptance.
8. **Merge PRs #47 → #48 → #49** to main.
9. **Task 100 / 3.0.0 release.**
