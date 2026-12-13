# M1 acceptance — Boring core skeleton (offline)

**Date:** 2026-12-13. **Branch:** `m1-core` (on top of `m0-baseline`). **Release line:** 2.6 (test), `__version__ = 2.6.0.dev0`.

## What exists

| Module | Lines | Role |
| :--- | :--- | :--- |
| `src/councilflow/state.py` | 252 | run lock, hash-chained ledger, write-ahead transactions, recovery, integrity, `CF_CRASH_AT` hook |
| `src/councilflow/snapshot.py` | 138 | start snapshot (files, index entries, HEAD/branch, ignored names, kept start files), changes since start, `index_changed`/`head_moved` |
| `src/councilflow/artifacts.py` | 136 | shape + schema-major validation of criteria, packet, report, verdict, plan, slices |
| `src/councilflow/gates.py` | 168 | pin, Planner-skip, scope, tree-unchanged, verdict acceptance, meaningfulness, completion — each with `# Prevents:` |
| `src/councilflow/execcmd.py` | 85 | 2.x command runner (tree kill, redaction), ported unchanged |
| `src/councilflow/cli.py` | 360 | verbs `start packet save-json check dispatch next retry end status`, OD-2 run folders, `checkpoint.md`, `index.md` |
| `templates/` + `builtin_skills/cf-criteria-discipline` | — | Lead `SKILL.md`, planner, worker, verifier; the built-in criteria skill |

Spec adjustments made during M1 are recorded in `05-spec.md §7`.

Core total: 1,145 lines; tests 590 lines.

## Acceptance criteria

| Criterion | Evidence |
| :--- | :--- |
| Full offline lifecycle start → packet → report → check → dispatch → PASS → end verified, with an empty skill profile | `test_lifecycle.test_start_to_verified` |
| FAIL → retry → PASS | `test_lifecycle.test_fail_retry_pass` |
| Invariants 1–6 | `test_invariants` (`test_1_*` … `test_6_*`, PASS-against-failing-check, meaningfulness cases, report without verdict fields) |
| Invariant 10, 11, 11c | `test_10_*`, `test_11_*`, `test_11c_*` (hand-edited `run.json`, edited packet, removed ledger line, checkpoint ignored) |
| Invariant 11b incl. stage-only change | `test_11b_stage_only_change_is_index_changed`, `_commit_is_head_moved`, `_other_refs_and_ignored_edits_are_not_compared`, `_new_sensitive_ignored_file_detected` |
| Invariant 12, 13 | `test_12_locked_run_names_holder`, `test_13_other_schema_major_refused_naming_both` |
| Invariant 12b at every crash point | `test_crash_consistency`: 7 verbs × 10 points (`pending:1-3, before_prepare, prepare_torn, after_prepare, rename:1-2, commit_torn, after_commit`) + `start` × 10 |
| Invariant 14 (no network, host or third-party skill; 3 OSes) | suite is offline; CI matrix — see below |
| Zero imports from `plugins/` | `test_lifecycle.test_core_never_imports_the_2x_plugin` |
| Every gate carries `# Prevents:` | `test_lifecycle.test_every_gate_names_the_failure_it_prevents` |

## Test results

| Where | Command | Result |
| :--- | :--- | :--- |
| WSL Ubuntu, Python 3.14.4 | `python3 -m unittest discover -s src/tests` | 35 tests OK (13.6 s) [VERIFIED] |
| Windows 11, Python 3.12.3 | `python -m unittest discover -s src/tests` | 35 tests OK (270.6 s) [VERIFIED] |
| Gate sensitivity | each of pin, scope, nonce, meaningfulness disabled in turn | `test_invariants` fails every time (1, 3, 1, 2 failures) [VERIFIED] |
| 2.x suite | unchanged by M1 (no file under `plugins/` or `tests/` touched) | — |

## Not verified

- **CI matrix (Windows/Ubuntu/macOS) for `src/tests`:** run 49093465509 on `m1-core`: offline-tests windows, ubuntu, macos, release-archive, experiments all success [VERIFIED].
- **macOS:** not run locally.
- **Live host runs:** none; M1 is offline by definition (M2).
