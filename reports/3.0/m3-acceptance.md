# M3 acceptance: pause/resume + long-run checkpoints

**Date:** 2026-12-13. **Branch:** `m3-m4-core`. **Host:** Claude Code 2.1.346, Windows 11. **Live code:** frozen copy of commit `144c776`.

## What exists

| File | Role |
| :--- | :--- |
| `src/councilflow/cli.py` | `cf pause`, `cf resume` (`--decision retry\|skip\|abort`, `--reset`, `--override`, `--extra-attempt`, `--side-effects`, `--break-lock`), `cf preflight [<run>]`, `cf retry --reset`; `PAUSED` state; exit code 3 |
| `src/councilflow/recovery.py` | `tree_state_id`; all-or-nothing `--reset` of working tree + index entries to the start snapshot; refuses a moved HEAD and prints the commands |
| `src/councilflow/templates/lead.SKILL.md` | tool failure → `cf pause` → tell the Owner once → wait → `cf resume`; fresh Lead continues from `checkpoint.md` + `cf next` |
| `src/tests/test_pause_resume.py` | 19 tests (invariants 7, 7b, 8, 9, 11, 11d; scripted kill + fresh-process resume) |
| `src/tests/test_crash_consistency.py` | `pause` and `resume` added to every crash point (invariant 12b) |

Implementation notes are in `05-spec.md` §8.

## Acceptance criteria

| Criterion | Evidence |
| :--- | :--- |
| Invariants 7, 7b, 8, 9, 11, 11d pass | `test_pause_resume.py`: `test_pause_preserves_attempt_packet_and_evidence`, `test_skip_required_needs_override_and_waives_only_that_item`, `test_interrupted_worker_*`, `test_side_effects_*`, `test_checkpoint_stays_under_2kb`, `test_stage_only_change_detected_and_retry_reset_restores_index` [VERIFIED] |
| An interrupted Worker with 3 half-edited files resumes into a fresh Worker that receives `partial_state` | `test_interrupted_worker_gets_fresh_attempt_with_partial_state` (half-written, staged, new file, and an edit to an already-dirty file) [VERIFIED] |
| `--reset` restores exactly the start content | `test_reset_restores_exactly_the_start_content`, including the Owner's own dirty file and the index-entry hash; `test_reset_refuses_on_moved_head_and_changes_nothing` [VERIFIED] |
| Resume never re-runs a finished attempt | pause after the report → resume returns to `CHECK` on the same attempt with the report unchanged [VERIFIED] |
| A fresh Lead continues from `checkpoint.md` alone | live session 2 below: a new `claude -p` process with no conversation history found the run, read `checkpoint.md`, ran `cf next` and `cf resume`, and finished [VERIFIED] |
| Scripted test (task 4) | `ScriptedCrashTests.test_pause_kill_resume_in_fresh_process`: FAIL → pause → a lock-holding process is killed → `cf resume` refuses (lock) → `--break-lock --decision retry` in a fresh process → attempt 2 → `VERIFIED` [VERIFIED] |
| Live: an MCP stops mid-run, the Owner picks retry, the run completes | `m3-live/run-verified`, see below [VERIFIED] |

## Live runs

The fixture is a throwaway repo where `calc.py` has `TAX_RATE = None`, plus a 30-line stdio MCP server `rates`. Its `get_rate` call kills the server process while a flag file exists. The Lead fetches the rate; the Worker gets no MCP tools.

| Run | What happened | Outcome | Cost / time |
| :--- | :--- | :--- | :--- |
| `run-verified` session 1 | `cf start` → `get_rate` fails (`Connection closed`) → `cf pause --item … --offer …` → the Lead tells the Owner once and stops | `PAUSED` | $0.26 / 27 s |
| Owner step | flag removed (MCP restarted), decision **retry** | | |
| `run-verified` session 2 | fresh Lead: `cf next` → `cf resume --decision retry` → `get_rate` = 0.11 → packet → fresh Worker (sonnet) → `cf check` → fresh Verifier (opus) PASS → `cf end verified` | `VERIFIED`, attempt 1; `state.verify()` on the original run folder passes | $0.65 / 116 s |
| `run-escalated-first-try` | Same pause/resume, but my criterion claimed provenance ("using the current ID rate from the rates service"), which nothing in the run can show. The Verifier returned FAIL and the Lead escalated rather than retry the same evidence. | `ESCALATED` | $0.31 + $1.14 |

The first try is kept because it found two real issues (open issues #7 and #8). The rerun changed only the criterion text to something checkable ("with_tax(100) returns 111").

## Test results

| Where | Command | Result |
| :--- | :--- | :--- |
| Windows 11, Python 3.12.3 | `python -m unittest discover -s src/tests` | 60 tests OK at the M3 point (41 earlier + 19 new); crash-consistency with pause/resume OK [VERIFIED] |

## Not verified

- **`--break-lock` liveness:** the lock holder is not checked for being alive; breaking a live lock is an explicit Owner action (`05-spec.md` §8.6).
- **Interrupted Verifier live:** covered offline only.
- **Linux/macOS:** CI run for this branch is recorded in `m4-acceptance.md`.
