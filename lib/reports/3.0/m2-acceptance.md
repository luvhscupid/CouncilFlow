# M2 acceptance — Claude Code adapter + first live runs

**Date:** 2026-12-13. **Branch:** `m2-claude-code` (on top of `m1-core`). **Host:** Claude Code 2.1.346, Windows 11.

## What exists

| File | Role |
| :--- | :--- |
| `src/councilflow/adapters/base.py` | `Adapter` (`detect, capabilities, install, uninstall, doctor`), per-role footer contract, `cf` / `cf.cmd` shim (sets `CF_HOST`, `PYTHONPATH`) |
| `src/councilflow/adapters/claude_code.py` | Lead skill + `cf-planner/worker/verifier` agents with per-role `model:` (defaults planner sonnet, worker sonnet, verifier opus), `tools:`, `skills:`. Layouts: `user` (`~/.claude`, manifest in `~/.councilflow`) and `plugin` (namespaced `councilflow:`) |
| `src/councilflow/cli.py` | `cf adapter install|uninstall|doctor`, `--from -` (role JSON on stdin), host descriptor from `CF_HOST` written to `cf/HOST.json` |
| `src/tests/test_adapters.py` | 6 tests, fake home dir |

Install only writes files it lists in a manifest with their hashes; uninstall removes only files still matching that hash.

## Live runs

Both ran `claude -p --plugin-dir <generated plugin> --permission-mode auto` in a throwaway git repo (`calc.py` with `add` returning `a - b`). The plugin was produced by `cf adapter install --layout plugin`; nothing was installed into the real `~/.claude`. Sanitized records (run folder, prompt, tool-call trace, final Lead message) are in `m2-live/run1` and `m2-live/run2`.

| Run | Task | Path | Outcome | Cost / time |
| :--- | :--- | :--- | :--- | :--- |
| 1 | fix `add` (AC1) | Planner skipped by size rule → Worker (sonnet) → `cf check` → Verifier (opus) | `VERIFIED`, attempt 1 | $0.77 / 133 s |
| 2 | fix `add` + add `subtract` (AC1, AC2); attempt 1 deliberately AC1-only by Owner staging | attempt 1: `cf check` fails AC2, Verifier FAIL → `cf retry` → fresh Worker → Verifier PASS | `VERIFIED`, attempt 2 | $0.80 / 152 s |

Gate refusals seen live (run 1), both recovered by the Lead following `cf next` with no hand-editing:
- `cf packet` refused `instructions` given as a list (`instructions must be a string`).
- First verdict refused: `evidence_refs point at nothing: git show HEAD:calc.py`; the bad verdict went to `rejected/VERDICT-1-*.json`, a fresh Verifier was dispatched.

Both template wordings were tightened afterwards (`lead.SKILL.md`: instructions is one string; `verifier.md`: refs are repo paths or artifact refs, commands go in `basis`). Run 2 used the updated templates and had no refusals.

## Acceptance criteria

| Criterion | Evidence |
| :--- | :--- |
| A real `claude` session ends `verified` on the new core | runs 1 and 2: `run.json` state `VERIFIED`; `state.verify()` on both original run folders passes (ledger chain + artifact hashes) [VERIFIED] |
| Only the Lead addressed the Owner | `trace.md`: every Worker/Verifier tool call has a parent tool-use id (subagent); their output returned to the Lead as a handback; the only `result` message is the Lead's [VERIFIED] |
| Role agents dispatched with per-role model | traces: `councilflow:cf-worker model=sonnet`, `councilflow:cf-verifier model=opus`; model usage shows both sonnet and opus [VERIFIED] |
| Code was changed only by the Worker | traces: the only edit to `calc.py` (`sed -i` / append) is in `[sub]` Worker calls [VERIFIED] |
| Artifacts match spec | OD-2 folders `cf/ lead/ worker/ verifier/ rejected/`, `checkpoint.md`, `ledger.jsonl`; every role JSON accepted by `cf save-json` schema validation [VERIFIED] |
| FAIL → retry → verified | run 2: `VERDICT-1` FAIL (AC2 `AttributeError`), `PACKET-2` with `prior_failure`, `VERDICT-2` PASS [VERIFIED] |
| M1 tests still green | see below |

## Test results

| Where | Command | Result |
| :--- | :--- | :--- |
| Windows 11, Python 3.12.3 | `python -m unittest discover -s src/tests` | OK, includes adapters (count not captured; same discovery as WSL) [VERIFIED] |
| WSL Ubuntu, Python 3.14.4 | `python3 -m unittest discover -s src/tests` | 41 tests OK [VERIFIED] |
| CI matrix | `verify-portable-release.yml` on `m2-claude-code`, run 49095582572 | offline-tests windows, ubuntu, macos, release-archive, experiments all success [VERIFIED] |

## Not verified

- **Planner path live:** both tasks qualified for the size-rule skip, so `cf-planner` was never dispatched live. Covered offline only (open issue #5).
- **`user` layout live:** the live runs used `--plugin-dir`; the `user` layout is covered by unit tests with a fake home only.
- **Escalation live:** neither run exhausted attempts.
- **Sanitized copies are not ledger-verifiable:** replacing local paths changed `START-SNAPSHOT.json`, `checkpoint.md` (both runs) and run 2 `CHECK-1.json`, so `state.verify()` on the copies reports tampering. The originals verified before sanitizing (open issue #6).
- **macOS / Linux live runs:** not run.
