# 09 — Testing and Acceptance Criteria

## Baseline (recorded 2026-12-14 on `744e8b7`, Linux, Python 3.13.18)

| Suite | Command (from repo root) | Result |
|---|---|---|
| Core | `python -m unittest discover -s src/tests` | 118 / 118 OK |
| Demos | `python -m unittest discover -s lib/demo/{receipt,csv-summary,structured-flow,gate3-demo}` | 13, 15, 5, 9 OK |
| Report verification | `python -m unittest discover -s lib/reports/{demo,csv-summary}/verification` | 5, 6 OK |
| Experiments | `python -m unittest discover -s lib/experiments/multi-agent-evolution` | 40 OK |
| **Total** | | **211 / 211** |

## Reproduction suite (proves the defects exist today)

`evidence/test_repro.py` — 21 tests. Each asserts the **current defective** behaviour; a passing test there means the
defect is present. Run against a throwaway copy:

```sh
cp -r . /tmp/cf-repro && cd /tmp/cf-repro
PYTHONPATH=src/tests:src:lib/docs/audit-2026-12-14-consolidated/evidence \
  python -m unittest -v test_repro
```

After remediation, the corresponding `R_*` tests are expected to **fail** (defect gone). They are evidence, not part of
the product suite — do not copy them into `src/tests` unchanged; write the inverted regression tests from `08`.

## Per-task acceptance

| Task | New tests (names suggested) | Must hold |
|---|---|---|
| 01 | `test_verifier_required_evidence_key_blocks_verified`, `test_verifier_skill_needs_assessment`, `test_optional_verifier_skill_only_gaps` | VERIFIED refused without Verifier evidence/assessment |
| 02 | `test_writes_refuse_dot_and_directories` | `.`, `./`, `pkg/`, existing dir refused at `cf packet` (exit 1) |
| 03 | `test_dot_or_directory_is_not_evidence` | `"."`/`"src"` as evidence refused |
| 04 | `test_symlink_retarget_after_dispatch_refused`, `..._after_check_refused` | refused; skipped where symlinks unavailable |
| 05 | `test_strict_pins_cover_conditional_skills` | conditional path pinned; drift blocks VERIFIED |
| 06 | `test_conditional_required_mcp_pauses_at_packet` | exit 3, no PACKET file |
| 07 | `test_sensitive_file_in_ignored_dir_is_scope_problem` | `build/.env` in `scope_problems`; pre-existing one not |
| 08 | `test_doctor_plugin_layout_json`, `test_init_plugin_codex_refused_before_writes` | JSON output; no profile written |
| 09 | `test_adapter_bad_model_json`, `test_finalize_missing_review_json` | exit 1, `json.loads` succeeds |
| 10 | `test_slices_refuse_escape_and_overlap` | refused at `save-json --kind slices` |
| 11 | per option | docs and code agree |
| 12 | `test_override_records_tool_and_mcp_kind` | kinds `tool`, `mcp` |
| 13 | `test_trash_recovers_crashed_end` | moved to `bin/` |
| 14 | `test_mcp_present_exact` | prefix no longer matches |
| 15 | `test_run_numbering_past_999`, `test_start_never_spins` | `1001_`; returns < 5 s |
| 16 | — | README commands run; no "2.x is the only active product" text |

## Release gate (all stages)

1. Full baseline table above passes (211 + new tests), on Linux locally and on the CI matrix (Windows/Ubuntu/macOS).
2. Every new test failed before its fix (record the failing run output in the PR description).
3. No existing test was edited to make it pass, except where a task explicitly changes the contract (TASK-02 may
   require updating a test that passed a directory in `writes` — none found at `744e8b7`).
4. `tools/build_release.py` still builds; `src/tests/test_release.py` passes.
