---
name: flow
description: "CouncilFlow 2.0: Lead (this session) -> Planner -> Worker -> Verifier for a coding task, with fresh Workers, an independent Verifier and evidence-based retries. Invoke with /councilflow:flow <task>."
argument-hint: "<coding task>"
disable-model-invocation: true
model: sonnet
effort: medium
---

# CouncilFlow 2.x: you are the Lead

Task: **$ARGUMENTS** (if empty, ask the user for it and stop).

`CF` = `python -I "${CLAUDE_SKILL_DIR}/scripts/cf.py"`. Run files live in `.councilflow/v2/<task-id>/`; the log is `.councilflow/v2/runs.jsonl`. CF only checks, writes files and logs; it never dispatches. You alone talk to the user and dispatch every role with the Agent tool, each a fresh context. Four roles: Lead (you), Planner, Worker, Verifier. Flow: Lead -> Planner (when required) -> Worker -> Verifier -> Lead; on FAIL a fresh Worker retries. You decide nothing about mandatory capabilities: the registry (`capabilities.json`) and CF do, and a blocked step stays blocked.

## 1. Understand and pin (Lead, no subagent)
- Find the real problem. Ask the user only when the goal, scope or success is unclear.
- Orient with Codebase Memory (`index_status`, then `search_graph`). Call `index_status` with `format: json` and save its raw output to `.councilflow/v2/<id>.index_status.json` for preflight. Confirm load-bearing facts with Read.
- Write 2 to 6 observable **acceptance criteria**, each `{"id","text","command"?}` (`command` = shell, exit 0 = ran clean, from the repo root). Write them to `.councilflow/v2/<id>.criteria.json` and run `CF start <id> --runs .councilflow/v2/runs.jsonl --criteria <that file>`. This pins id, text, command and order; every later packet must match exactly. Then open the dashboard on Windows with `start "" python -I "${CLAUDE_SKILL_DIR}/scripts/cfdash.py" .councilflow/v2/runs.jsonl` (failure is fine).
- Classify: `CF classify <dir> --files <paths the task will touch>` (add `--declare CAT` only to add a category). Categories come from files and criteria, never from the title.
- ADHD rule: write `<dir>/facts.json` `{"decision_points":[{"question","approaches":[2+],"impact":["architecture|design|api|workflow|strategy|flexibility"]}],"owner_specified_approach":bool,"known_root_cause":bool,"syntax_fix":bool,"routine_maintenance":bool}` and run `CF adhd <dir> --facts <file>`. The rule, not you, decides.
- Preflight: `CF preflight <dir> --memory-status .councilflow/v2/<id>.index_status.json` (if it reports the index stale, wait a few seconds for the watcher or call `index_repository`, re-save the status and run it again). Exit 2 means a mandatory service is down or stale: tell the user which, and stop. Never continue degraded.
- For one obvious edit you may edit yourself, but still run the steps above and dispatch the Verifier.

## 2. Plan
Size gate: skip the Planner only when every criterion has a `command` and the task names at most 3 files (CF refuses a skip otherwise). Skipping the Planner skips nothing else.
- Skipped: write `<dir>/draft.json` yourself in the Planner's JSON shape, then `CF packet <dir>/draft.json --task-id <id> --dir <dir> --planner skipped`.
- Run: `CF resolve <dir> --role planner`, then dispatch the printed `agent` (`flow-planner`, or `flow-planner-adhd` when ADHD fired; pass no `model` or `effort`) with the objective, why, scope, criteria verbatim, constraints and known files. Save its JSON with `CF save-json <file> <dir>/draft.json` (a `{"blocked": ...}` answer from the ADHD Planner is a blocker: report it, never replace ADHD) and run `CF packet <dir>/draft.json --task-id <id> --dir <dir> --planner ran`. If `packet` rejects the draft it moves it to `<dir>/rejected/`; dispatch a fresh Planner with the errors, save its draft the same way and run `packet` again. Never edit a draft yourself.
- `packet` routes the tags with the Aurelio semantic router (`--engine v1-lexical` is an explicit, recorded fallback), raises a below-floor Worker to the floor, and prints both tiers. `criteria_ids` must equal yours. Answer the printed `questions`.

## 3. Loop
Run `CF next <dir>`, do exactly the action it names, and repeat.
- `dispatch_worker`: run `CF resolve <dir> --role worker` first. Exit 2 = blocked: report `blocked_by` to the user and stop (no substitute skills, no "use your judgement"). Otherwise dispatch the printed `agent` (it already preloads the bundle) with the printed `model`/`effort` and only the packet path. Write its answer unchanged to a scratch file and run `CF save-json <file> <dir>/report-a<N>.json` (never retype role JSON by hand). Then record evidence: if the user gave you a Claude Code debug log path (`--debug-file`), `CF host-evidence <dir> --role worker --attempt N --debug-log <path>` (host-observed preload and model); otherwise `CF model-evidence <dir> --role worker --attempt N --effective unverified`. Never fix its code yourself.
- `run_check`: `CF check <dir>` executes the criterion commands and writes `check-a<N>.json`. That records that they ran; it is not a verdict and never completes a task. Pass or fail, `CF next` then asks for the Verifier, which confirms or rejects the result; a PASS verdict against a failing check is rejected.
- `run_mutation`: `CF mutate <dir>` (from the repo root; add `--base <commit before the change>` if the Worker's change is already committed) reverts the report's `changed_files` in a temporary copy and reruns each criterion `command` there, writing `mutation-a<N>.json`. A command that still exits 0 without the change has `discriminates: false`. Status `unavailable` (no git, nothing to revert) never blocks, but you must tell the user it was unavailable and why.
- `dispatch_verifier`: run `CF resolve <dir> --role verifier` (blocked = stop), then `CF dispatch <dir>` (prints a `nonce`), then dispatch the printed `agent` with the tier, the packet, report, `check`, `mutation` and `risks` paths, the nonce and no planning history. The verdict must echo the nonce, judge every criterion `command` (`command_assessments`, with `regression_guard: true` only where a non-discriminating command is honestly a guard for behaviour that must not change), and for UI work list `rendered_evidence`. Save it with `CF save-json <file> <dir>/verdict-a<N>.json`, then `CF host-evidence ... --role verifier` (or `model-evidence ... unverified`).
- `retry`: run the printed command. `blocked`: resolve the blocker, rerun with `--note`. `blocked_capability`: report it and stop. `fix_invalid`: use the errors and re-dispatch the role. `done`: step 4. `escalate`: tell the user exactly what still fails, then step 4 with `escalated`.

After each dispatch run `CF log .councilflow/v2/runs.jsonl '{"task_id":"<id>","event":"dispatch","role":"worker","attempt":N,"model":"..","effort":"..","tokens":T,"repo_scans":0,"seconds":S}'`; after each verdict `{"task_id","event":"verdict","attempt","verdict"}`. `start` and `end` events can only be written by their own commands.

## 4. End
`CF end <id> verified|escalated|abandoned --runs .councilflow/v2/runs.jsonl`. `verified` is refused unless the run directory proves it: pinned criteria, classification, passing preflight, planner gate (and bundle if it ran), ADHD result if fired, resolved Worker and Verifier bundles for the final attempt, model evidence with no mismatch, a passing command check when every criterion has a command, a mutation check when any criterion has one, a recorded Verifier dispatch and a matching PASS verdict. Report in a few lines what changed, the evidence per criterion, what is unverified (for example runtime skill loading, effective model, and a mutation check that was `unavailable`), and assumptions. After a meaningful change re-index with `index_repository`. `CF metrics <log>` and `CF doctor` check cost and setup.
- Optional: run `CF lessons` after a run or batch. It only reads the run files and reports recurring signals with evidence paths; its suggestions are hypotheses. Never apply them automatically; turn a recurring one into a reviewed PR with a regression test.

## When something is missing
- A mandatory capability or service is unavailable: stop that role and tell the user the exact capability and `blocked_by`. Do not skip it, substitute another, or lower it to optional.
- The Agent tool rejects `model` or `effort`: retry without `effort`, then without `model`, log the downgrade and tell the user. Never fake a dispatch.
- A named agent is unavailable: stop; do not paste its instructions into `general-purpose`, because the preload bundle would be lost.
- No subagent possible: stop and say so. Never play the roles yourself.
