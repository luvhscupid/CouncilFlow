# 08 — Handoff (executable by a coding agent)

**Authority:** This document is the execution guide for the milestones in 05-roadmap.md.  
**Rules for the executing agent:**
- Work one milestone at a time. Do not start M(n+1) until M(n) acceptance criteria are met and recorded.
- Do not edit 2.x production paths (`plugins/councilflow/` as shipped) except to add a clear "2.x vs 3.0" pointer when the Owner requests it.
- Every new gate or check must include a one-line comment or doc note: "Prevents: <failure mode>."
- Prefer small commits. Run the relevant offline tests before marking a milestone done.
- Do not claim live multi-host or multi-hour evidence that has not been recorded under `reports/`.
- If a decision in 00-README.md is still open and blocks progress, stop and ask the Owner; do not assume.

**Baseline commit for planning:** `e0c142f`. Confirm current main tip at start of work and note it.

---

## M0 — Planning freeze

1. Confirm Owner has answered D1–D7 (even with "defer").
2. Record the answers in `docs/decisions/` or a short ADR if the Owner wants a durable record.
3. Optionally commit this plan package into the repo under `docs/plans/3.0/` or a location the Owner chooses.
4. Verify 2.x still passes: `python -m unittest discover -s tests`.
5. Stop.

**Done when:** Decisions recorded; 2.x green.

---

## M1 — 3.0 core skeleton (offline)

1. Create a new tree for 3.0 core (suggested: `core/` or `councilflow/v3/`). Do not overwrite 2.x scripts.
2. Implement minimal artifacts and CLI verbs (start, packet, next, check, dispatch, retry, end) with pin and nonce.
3. Implement Planner skip rule (default max files = 3, configurable).
4. Simple command check only (real tree). No mutation probe required for green.
5. Write unit tests that fail on: pin mismatch, nonce mismatch, missing check when commands exist, completion without green verdict, attempt limit exceeded.
6. Document each gate with "Prevents: …".
7. Run tests until green.
8. Record acceptance in a short `reports/3.0/m1-acceptance.md` (commands run, test count, known limits).

**Done when:** Offline tests green; acceptance note exists; no host dependency in the suite.

---

## M2 — Claude Code adapter + one live path

1. Define the adapter interface (preflight, dispatch_role, await_result, available) in code and a short doc.
2. Implement `claude_code` adapter using patterns observed in 2.x (plugin entry, subagent dispatch). Prefer reusing host mechanisms that already worked in live-run-1/2/3 rather than inventing new ones.
3. Wire a Lead entry (skill or slash command) that drives the M1 CLI and dispatches roles.
4. Ship one minimal reference skill so a trivial task can complete.
5. On a disposable repo, run a trivial task to `verified`. Sanitize and store under `reports/3.0/`.
6. Optionally run FAIL → retry → verified once.
7. Confirm offline M1 tests still pass.
8. Write `reports/3.0/m2-acceptance.md`.

**Done when:** One live verified run recorded; Lead-only user communication observed; offline tests green.

---

## M3 — Skills model + installer

1. Specify and implement `skill.json` + `SKILL.md` loader.
2. Implement installer: scan, overlap detection, short interview (can be CLI prompts or structured questions), write `skill-set.json`.
3. Run-start preflight: resolve skill-set against adapter; pause on missing mandatory with actionable message.
4. Inject skill instructions into role contexts at dispatch.
5. Gates check only evidence keys declared by active skills.
6. Move or re-express at least one methodology as an external example skill pack (outside the core package).
7. Tests: installer, loader, preflight pause, gate behaviour with mock skill-sets.
8. Live: one run using an external skill; one deliberate missing-mandatory pause.
9. Write `reports/3.0/m3-acceptance.md`.

**Done when:** Acceptance criteria in 05-M3 met; core no longer contains 2.x category agent files as the primary mechanism.

---

## M4 — Hardening & first 3.0 release

1. Implement and test pause/resume (including simulated adapter failure). Resume must work from the run directory.
2. Optional strict profile hook (mutation-style checks) — implement only if D1 left room for it; otherwise document as future.
3. Update README, support matrix, 3.0 contract page, migration notes (align with 07).
4. Build release artifact(s); checksums; version 3.0.0.
5. Final offline suite + live smoke.
6. Write `reports/3.0/m4-release.md` and release notes.
7. Stop. Do not start M5+ without new Owner prioritization.

**Done when:** 05-M4 acceptance criteria met; release package reproducible; no unsupported host claims.

---

## General execution notes

- Prefer standard library and minimal dependencies in core.
- When in doubt about a gate: omit it from the default path and note it under open questions rather than adding "just in case" complexity.
- If live host behaviour differs from 2.x assumptions (hooks, subagent identity, model names), record the measurement and adapt the adapter; do not paper over it in the core.
- After each milestone, re-read 02 and 03 to ensure the implementation has not drifted from the target architecture.

**End of handoff.**