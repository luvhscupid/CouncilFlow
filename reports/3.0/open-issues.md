# 3.0 open issues

2.x issues found during the 3.0 work and deliberately not fixed (M0 is a timebox, `09-handoff.md` rule 7).

| # | Found | Issue | Evidence | Blocks CI? |
| :--- | :--- | :--- | :--- | :--- |
| 1 | M0 | `test_flow_capabilities.RealEnvironmentTests.test_antislop_plugin_matches_what_is_installed` fails on any machine with antislop installed: the suite points `CF_CAPABILITIES_LOCK` at an empty file, so an installed skill reads `unpinned`, never `resolved`. Only a missing plugin skips. | Windows baseline 2026-12-13: 571 tests, 1 failure (this), 3 skipped [VERIFIED] | No (CI has no antislop, so it skips) |
| 2 | M0 | `SKILL.md` and `hooks.json` assume a `python` launcher (`python -I`), absent on Linux machines with only `python3`. Product files, not tests, so outside M0 task 2. | `01-current-state.md` (Grok) [VERIFIED per Grok, not re-checked] | No |
| 3 | M0 | The plan's cause for the Linux `AdhdTests` failures ("ADHD capability not installed") was wrong: the failing tests failed on bare `python` in criterion commands, same as task 2. Fixed by task 2. | WSL Ubuntu, Python 3.14.4, before/after the `PY` change [VERIFIED] | Fixed |
| 4 | M0 | The 2.x classifier (`cfcaps.classify`) keyword-matches criterion **commands** as well as text, so words in an interpreter path classify the task: on macOS `/Library/Frameworks/Python.framework/…` matched `library` → backend, turning a frontend task into fullstack. Tests now use the bare interpreter name with its folder on PATH; the product behaviour is unchanged. | PR #47 CI, macos-latest, `BundleTests.test_frontend_bundle_activates_frontend_skills_and_agent` [VERIFIED] | Fixed in tests |
| 5 | M2 | The live runs never dispatched `cf-planner`: both tasks qualified for the Planner-skip rule. The Planner path is tested offline only. | `m2-live/run*/trace.md` [VERIFIED] | No; add a live task above the size rule in a later milestone |
| 6 | M2 | Sanitizing run records (replacing local paths) changes hashed artifacts, so published copies fail `state.verify()`. A redaction-aware export (re-hash plus a note) would keep them verifiable. | `m2-acceptance.md` Not verified [VERIFIED] | No |
