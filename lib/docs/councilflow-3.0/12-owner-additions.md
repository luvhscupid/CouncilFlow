# 12 — Owner Additions (2026-12-13)

Two additions from the Owner after the plan froze. They are Owner decisions, so they enter the plan directly (the freeze stopped further *review rounds*, not the Owner). Where an addition collides with an existing rule or a host constraint, the collision and its resolution are stated here rather than smoothed over.

---

## OD-1 — The Lead always gets skills, and re-indexes the project at the end

**Owner's words (paraphrased):** always give the Lead skills; by the time the council reaches its final stage the Lead should index the project, and use Matt Pocock's skills (`improve-codebase-architecture`, `codebase-design`) so the codebase and environment stay cleaner.

### What changes

1. **The Lead gets a skill slot like every other role.** `roles.lead.skills` already exists in the profile schema (`03 §2a`); it is now part of the **recommended default profile** `cf init` offers, pre-filled with:
   - `codebase-memory` (MCP) — indexing and structural queries;
   - `codebase-design` (Matt Pocock) — shared design vocabulary (module, interface, depth, seam);
   - `improve-codebase-architecture` (Matt Pocock) — architecture improvement scan.
   These stay **user-owned profile entries**, not hardcoded core capabilities: the "zero bundled skills" rule (`03 §1`) stands, and someone without these skills can still run CouncilFlow. For the Owner's own profile they are marked `required`.
2. **New final stage: `FINALIZE`**, after `VERIFIED` and before the run closes.

```text
… ─► VERIFIED ─► FINALIZE ─► CLOSED
                   │
                   ├─ 1. re-index the project (codebase-memory)       → index is fresh for the next run
                   ├─ 2. architecture review (improve-codebase-architecture,
                   │     using codebase-design vocabulary)            → lead/ARCH-REVIEW-n.md
                   └─ 3. append proposals to the project backlog       → lib/backlog.md (proposals only)
```

### Two collisions, resolved

**(a) Finalize must not touch code.** `verified` means "this exact tree passed independent verification". If the architecture skill edited code after that, the verification would no longer describe what's on disk. So in `FINALIZE`:
- the review produces **proposals only** (report + backlog items), never edits;
- `cf` checks the tree against the verified `dispatch` hashes before and after finalize; any code change → finalize is rejected and the run stays `VERIFIED` with a warning;
- a proposal the Owner wants done becomes a **new run** with its own criteria and verification.
The index update is not a code change (it writes to the MCP's own store), so it is allowed.

**(b) `improve-codebase-architecture` interviews the user ("grilling").** Only the Lead talks to the Owner, and finalize should not stall a finished run waiting for answers. Resolution: the Lead runs it **non-interactively** — its questions are written into the report as open questions for the Owner, not asked live. (In the earlier Cupid.js design this skill was kept out of the core flow for exactly this reason; running it at finalize, in report mode, keeps its value without the interruption.)

### Cost and failure
- Finalize is skipped for runs that end `ESCALATED` or `ABANDONED` (nothing verified to review).
- If a finalize skill or the MCP is unavailable, finalize records the gap and closes the run — it never pauses or un-verifies a verified run. `cf finalize --skip` exists for quick runs; the default runs it.
- Index refresh uses codebase-memory's incremental re-index where available.

---

## OD-2 — Clean folder layout

**Owner's words (paraphrased):** in 3.0 make everything clean; the main folder should only have `tools/`, `lib/`, `src/`, `bin/` plus `README.md` and `LICENSE`. `tools` = CouncilFlow tools; `lib` = logs, plans, everything the council writes, in dated + numbered folders, separated per role ("planner > PLAN 1"), done automatically; `src` = everything needed for the core, including `dist`, which should be somewhere easy and foolproof; `bin` = junk, unused, failed and wrong files that should be considered for deletion rather than kept.

This applies in **two places**, which the plan keeps separate:
- **A. the CouncilFlow repo itself** (where CouncilFlow is developed);
- **B. the council folder inside each user project** (`.councilflow/`, where runs are recorded).

### B. Council folder in a user project (replaces the flat run dir)

```text
<project>/.councilflow/
  lib/
    runs/
      001_2026-12-13_1305_fix-login-redirect/
        run.json · baseline.json · ledger.jsonl · checkpoint.md       ← run-level, written by cf
        cf/        START-SNAPSHOT.json · HOST.json · SKILLS-SNAPSHOT.json · CHECK-1.json · DISPATCH-1.json · MUTATION-1.json
        lead/      PACKET-1.json · ARCH-REVIEW-1.md · OWNER-ANSWERS.md
        planner/   PLAN-1.json · SLICES-1.json
        worker/    REPORT-1.json · REPORT-2.json
        verifier/  VERDICT-1.json · VERDICT-2.json
        rejected/  (invalid artifacts of this run — kept, they are audit evidence)
      002_2026-12-13_1520_add-csv-export/
    index.md        ← one line per run: number, date-time, slug, outcome; written by cf
    backlog.md      ← finalize proposals (OD-1)
  bin/              ← trash: closed runs the Owner discards, stray files; safe to delete
  skills-profile.json  (repo override, optional)
```

- **Naming:** `NNN_YYYY-MM-DD_HHMM_<slug>` — zero-padded sequence, local time, no colons (Windows-safe), slug from the task (≤ 40 chars, `a-z0-9-`). Files inside: `ROLE-ARTIFACT-<attempt>.json`, upper-case, so "whose file is this?" is answered by its folder and name.
- **Automatic:** roles never choose paths. `cf` chooses the outbox path (`<run>/outbox/<kind>-<attempt>.json`). They hand their JSON to `cf save-json --kind …`, and `cf` files it under the right role folder and number. The spec's logical names map 1:1 (`packet-aN` → `lead/PACKET-N.json`, `report-aN` → `worker/REPORT-N.json`, `verdict-aN` → `verifier/VERDICT-N.json`, `check-aN` → `cf/CHECK-N.json`, etc.); integrity rules in `05 §5` apply to the new paths unchanged.
- **`bin/` and integrity — the collision:** failed attempts and rejected files inside an **active or verified** run are *evidence* (the ledger hashes them, and `locked_outcome: FAIL` depends on them), so they stay in the run folder. What goes to `bin/`:
  - whole **closed** runs the Owner discards (`cf trash <run>` moves the folder to `bin/`; `cf empty-bin` deletes);
  - stray files `cf` finds in the council folder that aren't in the artifact inventory;
  - abandoned runs older than N days, on `cf tidy` (asks first).
  `bin/` is never read by any gate.

### A. The CouncilFlow repo

Target root (3.0):

```text
CouncilFlow/
  src/      councilflow/ (core package) · adapters · templates · builtin_skills · schemas
  tools/    build/release scripts, dev utilities, test runner helpers
  lib/      everything written about CouncilFlow: docs/, plans/, reports/, research/, decisions/,
            experiments/, archive/ (v1, 2.x, gate3 — moved byte-identical)
  bin/      local trash — git-ignored, never committed
  README.md
  LICENSE
  (+ hidden: .github/, .gitignore, .gitattributes, .claude/)
```

**Collisions with hosts and tooling, and how they're resolved:**

| Item | Problem | Resolution |
| :--- | :--- | :--- |
| `CLAUDE.md` | Claude Code loads project instructions from `./CLAUDE.md` **or** `./.claude/CLAUDE.md` | Move to `.claude/CLAUDE.md` — hidden, still loaded [verify at M5 with a live session] |
| `AGENTS.md` | Codex reads `AGENTS.md` from the repo root (and directories toward the working dir); no hidden alternative known [INFERRED] | Drop it from root until the Codex adapter (M6); at M6, either accept it as the one extra root file or find a Codex config alternative |
| `tests/` | Not in the four folders | `src/tests/` (core) — test discovery path updated in CI |
| `site/`, `wrangler.jsonc` | Website + Cloudflare config | `tools/site/` with `wrangler.jsonc` inside it; deploy runs with `--config tools/site/wrangler.jsonc` |
| `GLOSSARY.md`, `PRODUCT.md`, `RELEASE.md` | Extra root docs | `lib/docs/` (release notes in `lib/docs/releases/`) |
| `plugins/councilflow/` (2.x) | Active 2.x product | Stays where it is **until 3.0 ships** (2.x zip build and tests depend on its paths); moved to `lib/archive/v2/` at the M5 cutover, after the `v2-final` tag preserves the old layout |
| `docs/gate3/`, `CHARTER-AMENDMENT-001.md` | Must not be edited | Moved **byte-identical** with `git mv` (content unchanged, history kept); the new path is recorded in the contract |
| `bin/` name | Almost every tool and developer reads `bin/` as "executables" (the plan's own `cf` shim lives in `~/.councilflow/bin/`) | Owner's name kept; the shim folder is renamed to `~/.councilflow/cmd/` so `bin` means only trash in CouncilFlow. `bin/` is git-ignored in the repo so junk never ships |
| `lib/` name | Usually means code libraries | Owner's name kept; README states "lib = records, not code" in its first lines |

### `dist/` — easy and foolproof

The Owner wants the release package somewhere easy and foolproof. Recommendation: **stop committing the zip at all and publish it as a GitHub Release asset** — a permanent download link per version (`…/releases/latest`), checksum attached, nothing in the tree to go stale. This also removes the class of failure seen in M0 (`test_committed_release_artifacts_match_isolated_rebuilds` fails on Linux because a committed zip's bytes differ from a rebuild). If the Owner prefers an in-repo copy anyway, it lives at `src/dist/` and the CI check compares zip **contents**, not compressed bytes. (Decision D12.)

### When the move happens
- **M1:** the new 3.0 code is born directly in `src/councilflow/` + `src/tests/`; the council folder layout B is built into `cf` from the first verb.
- **M5 (release cutover):** repo root reorganized to layout A in one dedicated commit (moves only, no content edits), after `v2-final` is tagged; CI paths, build script and `CLAUDE.md` path references updated in the next commit.
- Until then the 2.x layout keeps working; nothing breaks for the live product.
