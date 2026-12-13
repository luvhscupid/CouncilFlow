# 09 — Handoff for the Executing Coding Agent

Self-contained. Execute **one milestone at a time** from `06-roadmap.md`, using `05-spec.md` as the contract.

## Global rules
1. **Read first:** `README.md`, `02-architecture.md`, `03-skills-and-installer.md`, `05-spec.md`, `06-roadmap.md`, and the repo `CLAUDE.md`.
2. **Authorization:** this plan does not authorize work by itself. Start a milestone only when the Owner says so; stop at its end.
3. **Do not touch:** `plugins/councilflow/` (except M0 test fixes and an Owner-requested pointer), `docs/gate3/`, `docs/decisions/CHARTER-AMENDMENT-001.md`, `archive/v1/`, `docs/councilflow-3.0/sources/`.
4. **Core dependencies:** Python 3.11+ stdlib only. `pip install` must never be needed to run `cf`.
5. **Test first:** write/port the milestone's tests, see them fail, implement the smallest clean change, see them pass, commit. Small commits.
6. **Every gate** gets `# Prevents: <failure>` and a row in `02-architecture.md §5`. No row → no gate.
7. **M0 is a timebox, not an audit.** Only its listed fixes. **No gate tightening outside a milestone.** If you find a hole, write it in `reports/3.0/open-issues.md` and continue.
8. **Honesty:** never claim live, multi-host or long-run evidence that isn't recorded under `reports/3.0/`. Label findings verified / inferred / speculation.
9. **Branching:** work on a branch per milestone, open a PR, never push to or merge into `main` unless the Owner asks.
10. **Blocked by an open decision?** Stop and report; don't assume.
11. **At the start:** note the current `main` tip (plan baseline was `e0c142f`).

## Checklists

**M0** — fix `python` → `sys.executable` in tests · make zip-reproducibility test robust · ADHD tests skip when capability absent · CI matrix ubuntu/macos/windows for offline tests · ADR-002 with Owner decisions · tag `v2-final` (Owner approval) · write `reports/3.0/m0-acceptance.md`.

**M1** — scaffold `councilflow/` + `src/tests/` · port start snapshot + changes-since-start · port pin/nonce/locked-FAIL/scope/check/attempt limit · meaningfulness validation in `save-json` and `end` · atomic writes, run lock, ledger hash chain · verbs start, packet, save-json, check, dispatch, next, retry, end, status · 4 templates + `cf-criteria-discipline` · port red-team cases · `python3 -m unittest discover -s src/tests -v` green on matrix · `m1-acceptance.md`.

**M2** — adapter base + `claude_code` + shim · Lead `SKILL.md` driving `cf` · role agents with per-role `model:` · 2 live runs on a throwaway repo (pass; fail→retry) · sanitized records · `m2-acceptance.md`.

**M3** — `PAUSED`, `pause`, `resume`, `preflight` · recovery contract (interrupted attempts, `--reset`, `--override`, `--extra-attempt`, side effects) · checkpoint on every transition, ≤ 2 KB · pointer-only `next` ≤ 1 KB · kill-and-resume test in a fresh process · 1 live pause/resume · `m3-acceptance.md`.

**M4** — confirm D11 first · `skills.py`, sidecar, overlap/conflict, profile merge rule, category assignment · role implementations (`implements`, `contract`, `trust`) · `cf init` (interactive + non-interactive), `doctor`, `skills list/explain` · snapshot/bind/`skills_read`/evidence keys · 2.x-like recommended profile · external example pack · 2 live runs (chosen skills; deliberate missing required tool) · `m4-acceptance.md`.

**M5** — opt-in `mutation_probe` and `strict_pins` (independent) · contract doc, README, support matrix, migration, release notes · v3.0.0 package + checksums · fresh-clone install on Windows + one POSIX OS · `m5-release.md` · **stop**.

**M6–M8** — only with new Owner go-ahead; each gets its own short plan and acceptance bar first.

## When something differs from this plan
If live host behaviour contradicts an assumption here (hooks, preload, model names, paths), record the measurement in the milestone report, adapt the **adapter**, and update `04-host-portability.md`. Never paper over host differences inside the core.
