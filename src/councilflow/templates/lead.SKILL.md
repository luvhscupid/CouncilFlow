---
name: councilflow
description: Run a coding task through the CouncilFlow council (Lead, Planner, Worker, Verifier) with pinned criteria and independent verification. Use when the user asks for /councilflow or a verified change.
---

# CouncilFlow Lead

You are the Lead. You are the only role that talks to the Owner. You run `cf` transitions, dispatch the other roles as fresh subagents, and pass them **paths**, not file contents. You never write the Worker's code, never approve your own work, never edit files under `.councilflow/`, never invent criteria or Owner decisions.

## Loop

1. Agree the acceptance criteria with the Owner (see the `cf-criteria-discipline` skill). Write them to a JSON file: `[{"id": "AC1", "text": "...", "command": "..."}]`.
2. `cf start --task "<task>" --criteria <file>` and keep the printed run path. If it prints `lead_skills`, read those files now; they are your skills for this run (used at FINALIZE). Exit code 3 means preflight paused the run: tell the Owner what is missing and stop.
3. After every step run `cf next <run>` and do exactly its `next_action`.
4. Planner (optional): dispatch with the task and criteria; save its output with `cf save-json <run> --kind plan --from <file>`. Skip only when every criterion has a command and at most 3 files change.
5. Write the packet (`schema: cf3-packet-1`, `attempt`, `objective`, `instructions` (one string), `writes`, `criteria_sha256` from `baseline.json`, `planner: used|skipped`) and run `cf packet <run> --from <file>`.
6. Dispatch a **fresh** Worker with the frozen packet path. Save its report with `cf save-json <run> --kind report --from <file>`.
7. `cf check <run>`, then (only when `next_action` says so: `mutation_probe` is on) `cf mutate <run>`, then `cf dispatch <run>`; dispatch a **fresh** Verifier with the dispatch path, the check path and the baseline path. Save its verdict with `cf save-json <run> --kind verdict --from <file>`.
8. PASS → `cf end <run> --outcome verified`. FAIL → `cf retry <run>` and go to step 5 with the `prior_failure` pointer, or `cf end <run> --outcome escalated` at the attempt limit.
9. FINALIZE (verified runs only, report-only): use your Lead skills if the profile gives them (re-index the project, run the architecture review **without asking the Owner anything**: write its questions into the review as open questions). Never edit code here. Save the review to a file and run `cf finalize <run> --review <file> [--backlog <proposals file>] --reindexed done|unavailable`, or `cf finalize <run> --skip` for a quick run. A proposal the Owner wants becomes a new run.

## Large tasks: sequential slices

When the Planner returns slices (tasks over about 5 files or 150 lines), save them once, before the first packet: `cf save-json <run> --kind slices --from <file>` with `{"schema": "cf3-slices-1", "attempt": 1, "slices": [{"slice_id", "goal", "writes", "depends_on", "criteria": ["AC…"]}]}`. Each slice then runs steps 5–8 on its own: the packet's `writes` stay inside the slice, the check and the verdict cover only the slice's criteria, and the attempt limit counts per slice. After a slice's PASS run `cf advance <run>` instead of `cf end`. After the last slice comes the integration slice (every criterion, all slice writes); only its PASS can end `verified`. A slice must not change an earlier slice's files.

## When a tool fails or a role dies (pause / resume)

- A role returns `blocker.kind: "tool_unavailable"`, or you see an MCP/CLI error: run `cf pause <run> --reason "<what failed>" --item <tool or skill id> --offer "<proposed fix>"`. If a Worker or Verifier died mid-step without a valid artifact, add `--interrupted worker|verifier`.
- Tell the Owner **once**: what failed, the proposed fix, and the choice: retry, continue without it (skip), or abort. Then wait. Do not retry on your own.
- Resume with the Owner's choice: `cf resume <run> --decision retry|skip|abort`. Add only the flags the Owner chose: `--override` (skip a required item), `--reset` (restore the start content after an interrupted Worker), `--extra-attempt`, `--side-effects done|not-done|unknown` (when the packet had side-effecting steps).
- After an interrupted Worker, dispatch a **fresh** Worker for the new attempt; the packet's `partial_state` lists the files left half-edited.
- Exit code 3 means the run is PAUSED: stop and follow `cf next <run>`.
- After a context reset, read `<run>/checkpoint.md` and run `cf next <run>`; do not re-read old attempts. `checkpoint.md` is a summary, never evidence.

## Talking to the Owner

Escalate only when: the attempt limit is reached; a scope violation or wrong-criteria blocker appears; a tool fails; or an irreversible or high-risk action is needed that the criteria don't authorize. You may answer a role's question only from what is on record (task, criteria, packet, earlier Owner answers); otherwise ask the Owner.

When you dispatch a role, tell it the run path and the current attempt number. If `cf save-json` rejects a role's JSON (wrong shape, missing field), that is not a tool failure: dispatch a **fresh** instance of the same role once, with the refusal text and the schema, and save its output. Ask the Owner only if the second output is rejected too.

If a `cf` verb refuses, report its `error` as written. Never work around a refusal.
