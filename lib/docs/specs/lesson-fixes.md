# Spec: four lesson fixes from run 004 to 006 (re-dispatch from VERIFYING, regression criteria in integration, Verifier Write scope, Codex stdin example)

Owner-approved 2026-12-15, each fix to run through `/cf:exec`; this spec covers all four as one run. Binding principle: cheap models must run reliably. Cut ceremony and dead ends, never weaken a guardrail. Every gate stays as strict as it is.

Do not commit, push, install, reinstall the plugin or release. Do not edit `lib/docs/gate3/**` or `lib/docs/decisions/CHARTER-AMENDMENT-001.md`. Work from the repo root. Paths are repo-relative. Python is 3.12 here; code stays 3.11-compatible and stdlib-only. Read `lib/docs/councilflow-3.0.md` first, then the code you touch.

## F1 (lesson a): re-take a check and re-dispatch from VERIFYING

Problem: after `cf dispatch` the run is in `VERIFYING`. If a file outside the packet changes (an indexer made `.codannaignore`), the Verifier's evidence no longer matches, and no `cf` verb can recover: `cf check` needs `CHECK` or `DISPATCH_VERIFIER`.

Change `cmd_check` in `src/councilflow/cli.py`:
- `running(run, "CHECK", "DISPATCH_VERIFIER", "VERIFYING")`.
- When the state is `VERIFYING`, the existing dispatch is void: copy `DISPATCH-<n>.json` to `rejected/DISPATCH-<n>-voided-<8 hex>.json` in the same commit (the `cmd_resume` voiding at the Verifier-interrupted branch is the pattern; mirror it) and delete nothing else. The new state is `DISPATCH_VERIFIER` as today, so the next `cf dispatch` draws a new nonce and re-takes the tree hashes. A verdict carrying the old nonce is then refused (`gates.nonce_ok` compares against the new dispatch hash).
- A `cf save-json --kind verdict` still works only in `VERIFYING`; nothing else changes. The attempt number and the attempt count do not change.
- Do not allow `cf check` in any other state. Update `next_action`'s `VERIFYING` text to mention `cf check <run>` to re-measure if files changed.
- The transaction must leave `state.verify` passing: the voided copy lives under `rejected/`, which the orphan check already allows (check how it treats `rejected/`).

## F2 (lesson b): regression criteria that span slices belong to integration

Problem: the slice plan put a regression suite in a slice that could not write the file needing the fix.

Text only (no schema change):
- `src/councilflow/templates/planner.md`, in the slices paragraph, add the sentence: `A regression criterion that spans several slices (a suite that exercises files from more than one slice) must not be listed in any one slice's criteria; leave it to the integration slice, which checks every criterion.`
- `src/councilflow/templates/lead.SKILL.md`, in the slices paragraph, add: `If the Planner lists a criterion that spans several slices inside one slice, move it out of that slice's criteria before saving the slices; the integration slice still checks it.`
- `src/councilflow/templates/think.SKILL.md`: where the spec's slices are described, add the same rule in one sentence if a slices description exists there; if none exists, leave the file alone and list it in `issues`.

## F3 (lesson c): Verifier Write is for the outbox file only

- `src/councilflow/templates/verifier.md`: add the sentence: `Your Write tool is for the outbox file only. Never create any other file inside the repository; put scratch work (a test script, notes) outside the repository, under the system temp folder.`
- Keep the existing words `the only file you may write` unchanged. Do not change which tools any agent has.

## F4 (lesson e): drop the Codex Lead `--from -` stdin example

- `src/councilflow/adapters/codex.py`, in the generated Lead text: delete the sentence that tells the Lead to pass role JSON on stdin with `--from -` and the PowerShell here-string example. Keep the rule that no helper files go inside the repository, and keep the alternative: write the file under the system temp folder (`$env:TEMP`, `$TMPDIR`) and pass that path. The outbox bullet stays. Generated Codex Lead text must no longer contain the characters `--from -` anywhere. The Claude Code adapter's Planner `--from -` here-document is a different, still-needed flow; do not touch it.

## Tests: `src/tests/test_lessons.py` (new)

Use `RepoCase` from `src/tests/helpers.py` (read it first; `ok()` captures the dispatch nonce).
- **RedispatchTests**
  - Drive a run to `VERIFYING` (dispatch done). Run `cf check`; state becomes `DISPATCH_VERIFIER`, attempt unchanged, and a `rejected/DISPATCH-1-voided-*.json` exists.
  - A second `cf dispatch` gives a different `nonce_sha256`; a verdict echoing the first nonce is refused; a verdict echoing the second is accepted.
  - A file added outside the packet between dispatch and the second check no longer blocks the new dispatch after the re-check only if the scope check allows it; if it is a scope problem, assert the problem is reported by `cf check` (do not weaken scope).
  - `cf check` is still refused in `PLANNING` and in `PASSED`.
  - `state.verify` raises nothing after the re-check (run any `cf` verb afterwards).
- **TextTests**
  - `planner.md` and `lead.SKILL.md` contain `spans several slices` and `integration slice`.
  - `verifier.md` contains `outbox file only` and `outside the repository`, and still contains `the only file you may write`.
  - `Codex().files(...)` Lead text does not contain `--from -` and still contains `outbox`; the Claude Code Lead text still contains `save-json <run> --kind plan --from -`.

## Criteria discipline notes
- Command criteria AC1 to AC3 fail before the change (the test module does not exist, so `unittest` exits non-zero).
- Regression guards are prose criteria or run by the Worker and Verifier separately, never as pinned commands that pass before the change. Each regression module is run with `discover -p`.
- Suites over 120 s need a `timeout` key (up to 3600) when pinned; here they are not pinned.

```json cf-spec
{
  "schema": "cf3-spec-1",
  "task": "Four approved lesson fixes: cf check from VERIFYING voids the dispatch so a fresh dispatch can follow; planner and lead templates send cross-slice regression criteria to the integration slice; verifier.md limits Write to the outbox file; the Codex Lead text drops the --from - stdin example.",
  "workdir": ".",
  "criteria": [
    {"id": "AC1", "text": "cf check from VERIFYING voids the dispatch (kept under rejected/), returns to DISPATCH_VERIFIER, and the next dispatch issues a new nonce: the old nonce is refused and the new one accepted; cf check stays refused in other states", "command": "python -m unittest discover -s src/tests -p test_lessons.py -k RedispatchTests"},
    {"id": "AC2", "text": "planner.md and lead.SKILL.md carry the cross-slice regression rule, and verifier.md limits Write to the outbox file and sends scratch work outside the repository", "command": "python -m unittest discover -s src/tests -p test_lessons.py -k TextTests"},
    {"id": "AC3", "text": "The generated Codex Lead text has no --from - example and keeps the outbox bullet; the Claude Code Planner here-document is unchanged", "command": "python -m unittest discover -s src/tests -p test_lessons.py -k TextTests"},
    {"id": "AC4", "text": "Guard (inspected by the Verifier with git status and git diff): nothing under lib/docs/gate3/ or lib/docs/decisions/CHARTER-AMENDMENT-001.md changed; no commit, push, install or release; only files in the spec writes changed; no gate was loosened (cf check is still refused outside CHECK, DISPATCH_VERIFIER and VERIFYING; verdict save still needs VERIFYING and a matching nonce hash)"},
    {"id": "AC5", "text": "Regression, run by the Worker and independently by the Verifier, each separately with discover -p: test_lifecycle.py, test_invariants.py, test_pause_resume.py, test_slices.py, test_ceremony.py, test_ceremony_core.py, test_ceremony_text.py, test_adapters.py, test_skills.py, test_release.py, test_adapt.py. All pass. Suites above 120 s are run with a long timeout; the Verifier reports which it ran."}
  ],
  "writes": [
    "src/councilflow/cli.py",
    "src/councilflow/adapters/codex.py",
    "src/councilflow/templates/planner.md",
    "src/councilflow/templates/lead.SKILL.md",
    "src/councilflow/templates/think.SKILL.md",
    "src/councilflow/templates/verifier.md",
    "src/tests/test_lessons.py"
  ],
  "skills": []
}
```
