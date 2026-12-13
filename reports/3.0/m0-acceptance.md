# M0 acceptance — Baseline & decisions

**Date:** 2026-12-13. **Branch:** `m0-baseline` (from `docs/councilflow-3.0-plan`). **`main` tip at start:** `e0c142f` (= plan baseline).

## Tasks

| # | Task | Result |
| :--- | :--- | :--- |
| 1 | Owner decisions recorded | `docs/decisions/ADR-002-councilflow-3.0.md` |
| 2 | Bare `python` → running interpreter in tests | `PY` defined once in `tests/test_flow_integrity.py`, used by every executed criterion command (6 files). Remaining `python` strings are non-executed fixtures (`tests` field, advisory `check`). |
| 3 | Release-zip test tolerant of zlib differences | Entry list and entry bytes compared everywhere; compressed bytes + sidecar compared on Windows only (the release platform). Removed at M5 by D12. |
| 4 | ADHD tests skip/fixture when capability absent | Not needed: the Linux `AdhdTests` failures were the bare-`python` bug, fixed by task 2 (`open-issues.md` #3). |
| 5 | Linux + macOS in the offline test job | `offline-tests` job matrix `windows-latest, ubuntu-latest, macos-latest`; archive job stays Windows. |
| 6 | Tag `v2-final` | Local tag on `e0c142f`; push pending Owner approval. |

## Evidence

| Check | Before | After |
| :--- | :--- | :--- |
| Windows 11, Python 3.12.3, `python -m unittest discover -s tests` | 571 run, 1 failure, 3 skipped | changed files: 237 run, 1 failure, 1 skipped; release contract + zip test: 16 OK |
| WSL Ubuntu, Python 3.14.4 (no `python` on PATH), `python3 -m unittest discover -s tests` | `AdhdTests`: 2 failures (bare `python`) | 571 run, 0 failures, 1 skipped |
| WSL: the six other CI suites (demos, report verifications, experiments) | — | all OK (13, 15, 5, 9, 5, 6, 40 tests) |

The one Windows failure is environment-only (`open-issues.md` #1) and skips on CI, which has no antislop installed.

## CI and remaining gaps

- **CI run 1 (PR #47, a0a4490):** ubuntu pass, windows pass, macos **fail** (1 test, `open-issues.md` #4) → test fix committed.
- **CI run 2 (PR #47, bfabdd3, run 49091962280):** offline-tests windows / ubuntu / macos **pass**, release-archive pass, experiments pass [VERIFIED]. **M0 accepted.**
- The plan's reported Linux/Python 3.13 zip-byte failure did not reproduce on Python 3.14.4 [VERIFIED]; the fix is preventive.
