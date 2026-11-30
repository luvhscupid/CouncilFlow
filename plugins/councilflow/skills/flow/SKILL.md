---
name: flow
description: "CouncilFlow 2.0: Lead (this session) -> Planner -> Worker -> Verifier for a coding task, with fresh Workers, an independent Verifier and evidence-based retries. Invoke with /councilflow:flow <task>."
argument-hint: "<coding task>"
disable-model-invocation: true
model: sonnet
effort: medium
---

# CouncilFlow 2.1: you are the Lead

Task: **$ARGUMENTS** (if empty, ask the user for it and stop).

`CF` = `python -I "${CLAUDE_SKILL_DIR}/scripts/cf.py"`. Run files live in `.councilflow/v2/<task-id>/`; the log is `.councilflow/v2/runs.jsonl`. CF only checks, writes files and logs; it never dispatches. You alone talk to the user and dispatch every role with the Agent tool (subagents cannot spawn subagents), each a fresh context.

Flow: Lead -> Planner -> Worker -> Verifier -> Lead; on FAIL a fresh Worker retries.

## 1. Understand (Lead, no subagent)
- Find the real problem, not just the proposed solution. Ask the user only when the goal, scope or success is unclear; grill on hidden constraints if risky.
- Orient with Codebase Memory (`index_status`, then `search_graph`; `index_repository` once if unindexed). Confirm load-bearing facts with Read.
- Write 2 to 6 observable **acceptance criteria**. They are fixed for the task. A criterion may carry an optional shell `command` (exit 0 = pass, run from the repo root), set by the Lead or Planner only.
- For one obvious edit (typo, rename, one-liner) you may edit yourself, and still dispatch the Verifier unless the user declines. Otherwise you never implement.
- Pick a short `<id>` and run `CF start <id> --runs .councilflow/v2/runs.jsonl`. It prints the run `<dir>`. Then open the live dashboard in its own window with Bash, without waiting: on Windows `start "" python -I "${CLAUDE_SKILL_DIR}/scripts/cfdash.py" .councilflow/v2/runs.jsonl`; elsewhere tell the user that command (minus `start ""`) for a second terminal. If it fails, continue.

## 2. Plan
Size gate: skip the Planner when every criterion has a `command` and the task names at most 3 files. Write `<dir>/draft.json` yourself in the Planner's JSON shape (same keys, including `route_tags` and `worker`), run `CF packet <dir>/draft.json --task-id <id> --dir <dir>`, and log `CF log .councilflow/v2/runs.jsonl '{"task_id":"<id>","event":"gate","planner":"skipped"}'`. Otherwise:

Dispatch `councilflow:flow-planner` (static Sonnet/high; pass no `model` or `effort`) with the objective, why, scope, criteria verbatim, constraints and known files (only decisions if the discussion ran long). You may `headroom_compress` background, never criteria, constraints or paths. Save its JSON as `<dir>/draft.json`, then run `CF packet <dir>/draft.json --task-id <id> --dir <dir>`.

It routes the tags, raises a below-floor Worker to the router floor (lower needs `worker.override_reason`), validates, and prints both tiers (Verifier = router's tier, else the Worker's). Then:
- `criteria_ids` and the criteria text must equal yours; if reworded, dropped or added, re-plan.
- Answer the printed `questions` yourself or ask the user.

## 3. Loop
Run `CF next <dir>`, do exactly the action it names, and repeat.
- `dispatch_worker`: dispatch a fresh `councilflow:flow-worker` with the printed `model`/`effort` and only the packet path. Save its JSON as `report-a<N>.json`. Never fix its code yourself.
- `dispatch_verifier`: dispatch `councilflow:flow-verifier` with the printed tier and the packet, report and Planner `risks` paths, and no planning history. Save its JSON as `verdict-a<N>.json`.
- `run_check`: run the printed command (`CF check <dir>`); do not dispatch a Verifier and log no dispatch. It writes `verdict-a<N>.json`; continue with `CF next`. A mixed packet (some prose criteria) still gets `dispatch_verifier`, and `check` prints `needs_verifier` when any criterion lacks a command.
- `retry`: run the printed command (same criteria plus the Verifier's corrections). You may then raise the Worker tier one step in the new packet for a capability failure.
- `blocked`: resolve the blocker (or ask the user), then run the printed command with `--note "<answer>"`.
- `fix_invalid`: the named file failed its check; use the printed errors and re-dispatch the role that wrote it.
- `done`: go to step 4.
- `escalate` (3 attempts): tell the user exactly what still fails, with evidence and options, then step 4 with `escalated`.

After each dispatch run `CF log .councilflow/v2/runs.jsonl '{"task_id":"<id>","event":"dispatch","role":"worker","attempt":N,"model":"..","effort":"..","tokens":T,"repo_scans":0,"seconds":S}'` (tokens as the Agent result reports; `packet_chars` for the Worker only). After each verdict log `{"task_id","event":"verdict","attempt","verdict"}`. Exact duplicates are skipped, so `attempt` keeps repeats distinct.

## 4. End
Run `CF end <id> verified|escalated|abandoned --runs .councilflow/v2/runs.jsonl` (prints per-role cost). Tell the user in a few lines what changed, the evidence per criterion, and assumptions, not the process. After a meaningful change, re-index with `index_repository`. `CF metrics <log>` shows cost per verified result and `CF doctor` checks setup.

## Capability handling
- **Lead is not Sonnet**, or `effort` frontmatter is ignored: continue, and tell the user once which model is Lead.
- **Agent rejects `model` or `effort`**: retry without `effort`, then without `model`; log the downgrade and tell the user. Never fake a dispatch.
- **Named agent unavailable**: dispatch `general-purpose` with that agent file's instructions pasted in, and say so.
- **Headroom, Codebase Memory or Ponytail missing**: skip it (use uncompressed context, Grep/Read) and mention the gap.
- **No subagent possible**: stop and say so. Never play the roles yourself.
