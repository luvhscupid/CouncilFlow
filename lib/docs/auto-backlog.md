# CouncilFlow auto-improvement backlog (non-normative)

This is a work queue for small, reviewable improvements to CouncilFlow 2.x. An
automated improvement run takes the first open item it is allowed to do, works on
one branch, and opens one pull request. Nothing here is merged without the Owner's
yes, and nothing here overrides `CLAUDE.md`, `docs/councilflow-2.0.md`, Owner
decisions or the frozen Gate 3 records.

Items marked **Owner auth** touch trust boundaries or add a new evidence source
(see `docs/research/CouncilFlow-Smarter-Extensions-PLAN-2026-12-05.md`). An
automated run may draft a plan for them but must not implement them until the
Owner says so in chat.

Every item is done only when its own check passes **and**
`python -m unittest discover -s tests` passes with the pinned router installed
(`semantic-router==1.3.1`, `fastembed==0.9.1`), and, if any file under
`plugins/councilflow/` changed, `dist/councilflow-claude-plugin.zip` and its
`.sha256` are rebuilt with `tools/build_claude_plugin.py` so the Windows
workflow's deterministic-rebuild step still matches.

## Open

1. **Make the test run self-explaining when the router is missing.** Today 163
   tests fail with `2 != 0` when `semantic_router` is not installed (seen in a
   clean cloud checkout, 2026-12-11), which hides real failures. Done when the
   affected tests skip with one clear reason (or a single early check reports the
   missing pinned packages), and the suite is green both with and without the
   router installed.
2. **Bump GitHub Actions to Node 24 runtimes.** `verify-portable-release.yml`
   uses `actions/checkout@v4` and `actions/setup-python@v5`, which run on
   Node 20. Done when both are on their current Node 24 majors, the workflow
   passes on `windows-latest`, and its run shows no Node 20 deprecation notice.
3. **Close the open review notes from PR #42 with tests.** Its notes list three
   untested cases: the Headroom hook not recording the Lead call in a live run,
   resuming an older run while a newer one is open, and starting the session with
   `claude --agent`. Done when each case has a test (or a documented, reproducible
   manual check) and the result is written into the PR or `RELEASE.md`.
4. **Stress-test the `runs.jsonl` lock.** PR #42 added locking with no
   parallel-process test. Done when a test appends from several processes at once
   and the file stays valid JSON Lines with no lost entries.
5. **Run-level summary for inspection (toward a self-improve loop).** `cf.py
   lessons` reports patterns across runs; there is no one-file view of a single
   run (roles dispatched, attempts, verdicts, gate results, tool-log counts).
   Done when a read-only command prints that summary from existing run files only,
   never invents missing data (unknown stays unknown), and has tests over the
   fixtures in `tests/fixtures`.
6. **Slash commands `/cf-status` and `/cf-resume` (extensions plan, phase 7).**
   Read-only wrappers over `cf.py` state. Done when both exist in the plugin,
   change no run files, are listed in the docs, and have tests.
7. **`/cf-review` and `/cf-evidence` (extensions plan, phase 8).** Builds on the
   tool log. Done when both are read-only, point to evidence paths rather than
   restating claims, and have tests.
8. **Test plan for the 2.6 to 2.9 testing stages before 3.0.** Done when
   `docs/plans/` holds a plan that names, for each stage, what is tested live
   (full-stack and pixel bundles, Headroom inside a live run, skill application,
   cost), the pass criteria, and where the evidence is stored. Plan only.
9. **Scope guard hook (phase 3). Owner auth.**
10. **Worker stop check hook (phase 4). Owner auth.**
11. **Coverage and static analysis for the Verifier (phase 6). Owner auth.**
12. **Workflow modes (phase 9). Owner auth.**
13. **Grounded Planner context and lessons feed-forward (phase 10). Owner auth.**

## Done

(Move an item here with its pull request number once the Owner has merged it.)
