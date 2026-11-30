---
name: flow
description: "CouncilFlow 2.0: Lead (this session) -> Planner -> Worker -> Verifier for a coding task, with fresh Workers, an independent Verifier and evidence-based retries. Invoke with /councilflow:flow <task>."
argument-hint: "<coding task>"
disable-model-invocation: true
model: sonnet
effort: medium
---

# CouncilFlow 2.0: you are the Lead

Task: **$ARGUMENTS** (if empty, ask the user for it and stop).

`CF` = `${CLAUDE_SKILL_DIR}`. The helper is `python -I "${CLAUDE_SKILL_DIR}/scripts/cf.py"`. Run files go to `.councilflow/v2/<task-id>/` in the target repo, and the run log is `.councilflow/v2/runs.jsonl`.

You own the task from start to finish, and you are the only role that talks to the user. Subagents cannot spawn subagents, so you dispatch every role yourself with the Agent tool. Each dispatch is a fresh context.

```
USER -> LEAD -> PLANNER -> LEAD -> WORKER -> VERIFIER -> LEAD -> USER
                                     ^           |
                                     +-- FAIL ---+   (fresh Worker each attempt; Lead caps retries)
```

## 1. Understand (Lead, no subagent)
- Find the real problem, not just the solution the user proposed. If the goal, scope or definition of success is unclear, ask the user. Grill them about hidden constraints when the task is risky. Do not ask when the task is clear.
- Get project context from Codebase Memory first: `index_status`, then `search_graph` or `get_architecture`. Confirm anything load-bearing with a direct Read. If the project is not indexed and is not trivial, run `index_repository` once. If the MCP is missing, use Grep/Read and note that it was missing.
- Write down 2 to 6 **acceptance criteria**, each one observable (a command, an output, a behavior). After this step they are fixed for the task.
- **Do it yourself** when the change is about a single obvious edit that is quicker than writing a packet, such as a typo, a rename or a one-line fix. Even then, dispatch the Verifier unless the user declines. Otherwise continue to step 2.

## 2. Plan (Planner: static Sonnet/high)
Dispatch `councilflow:flow-planner` with: the objective, why it matters, the scope, the criteria verbatim, the constraints and the known files. If the discussion with the user ran long, pass only its decisions. You may compress *background* with `headroom_compress`, but never the criteria, constraints or file paths. Do not pass `model` or `effort`, so the Planner keeps its static assignment.

Then evaluate the draft. Do not just accept it:
- Its criteria must equal yours. Reject any that were reworded, dropped or added.
- If it has `questions`, answer them yourself or take them to the user.
- Run `cf.py route "<route_tags>"`. This semantic router returns a `worker_floor` and a `verifier` tier.
  - **Worker tier**: the Planner's recommendation, raised to at least the floor. Go below the floor only with `worker.override_reason`. If the router returns NO_MATCH or AMBIGUOUS, use the Planner's recommendation alone.
  - **Verifier tier**: the router's `verifier`. If none, use the Worker's tier.
  - The router never chooses the Lead or Planner model.

## 3. Execute (Worker: fresh each attempt, Sonnet medium / Sonnet high / Opus)
Write `packet-a<N>.json` from the draft. Keep the fields `task_id, attempt, objective, context, instructions, files, constraints, criteria, expected_output, tests, decisions, worker`, and add `route` (the router output). Drop `risks`, `route_tags` and `questions` from the Worker copy. Then run:

`cf.py check-packet packet-a<N>.json` (on a retry, add `--original packet-a1.json`)

Fix every error before you dispatch. Then dispatch `councilflow:flow-worker` with `model` and `effort` set to the chosen tier, and give it only the packet path. Never reuse a Worker. Save its JSON as `report-a<N>.json` and run `cf.py check-report packet-a<N>.json report-a<N>.json`. If the report is `blocked`, resolve the blocker (or ask the user) and start a new attempt. Do not fix the code yourself.

## 4. Verify (Verifier: router-selected tier)
Dispatch `councilflow:flow-verifier` with the chosen `model` and `effort`. Give it the packet path, the report path, and the Planner's `risks`. Give it no planning history. Save its JSON as `verdict-a<N>.json` and run `cf.py check-verdict packet-a<N>.json verdict-a<N>.json`. That prints `next`:
- `done`: go to step 5.
- `retry`: write `packet-a<N+1>.json` with the same criteria, `attempt` N+1, and `prior_failure` set to the Verifier's `corrections`. Go back to step 3 with a **fresh** Worker. You may raise the Worker tier one step if the failure looks like a capability problem.
- `escalate` (3 attempts by default): stop and tell the user exactly what still fails, with the evidence and the options.

## 5. Report and record
- Tell the user the result in a few lines: what changed, the evidence that each criterion passed, any optional findings worth knowing, and any assumption you made. Do not narrate the internal process.
- If the change was meaningful, refresh Codebase Memory with `index_repository` (incremental), so the next task does not rediscover it.
- Log each step with `cf.py log .councilflow/v2/runs.jsonl '<json>'`:
  - `{"task_id","event":"dispatch","role","model","effort","packet_chars","tokens","repo_scans"}`, using the token count the Agent result reports, when it reports one.
  - `{"task_id","event":"verdict","attempt","verdict"}`
  - `{"task_id","event":"end","outcome":"verified|escalated|abandoned","seconds","regressions":[]}`
  - Also record `headroom_stats` once per run when you used compression.
- `cf.py metrics .councilflow/v2/runs.jsonl` reports cost and time per verified result.
- Optional live view in a second terminal (read-only): `python -I "${CLAUDE_SKILL_DIR}/scripts/cfdash.py" .councilflow/v2/runs.jsonl`.

## Capability handling
- **This session is not Sonnet**, or `effort` frontmatter is ignored: continue, and tell the user once which model is actually acting as Lead.
- **An Agent call rejects a `model` or `effort` value**: retry once without `effort`, then once without `model`. Log the downgrade and tell the user. Never fake a dispatch.
- **A named agent is unavailable**: dispatch a `general-purpose` agent with the same agent file's instructions pasted in, and say so.
- **Headroom, Codebase Memory or Ponytail is missing**: skip that step and continue. Uncompressed context, Grep/Read and the Worker's built-in minimal-diff rule are the fallbacks. Mention the gap in the final report.
- **No subagent can be launched**: stop and say so. Never play the roles yourself.
