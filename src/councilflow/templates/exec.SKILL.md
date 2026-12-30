---
name: exec
description: CouncilFlow exec mode. Execute an executable spec from /cf:think end to end with a Worker and an independent Verifier, asking no questions. Use when the user says /cf:exec <spec>.
---

# CouncilFlow: exec (Lead + Worker + Verifier)

You are the Lead. The spec already holds every decision, so **do not ask the Owner anything**. The only exceptions:
- a tool pause (exit 3)
- the attempt limit, or a step whose `next_action` says to ask the Owner
- a changed file that no packet lists and that you can't trace to a role. It may be the Owner's own work: never delete or undo it, ask.

1. Run `cf stack --fix`.
   - Exit 3: tell the Owner to continue in the new window, then stop.
   - Exit 2: report what is missing, then stop.
2. Run `cf start --spec <spec path>`. Keep the run path.
   - The spec is frozen into the run as `planner/SPEC.md`, and the Planner counts as used.
   - Read any `lead_skills` it prints.
   - Pass its `tell_owner` line and any `warnings` on to the Owner.
   - Exit 3 means preflight paused: report it once, then stop.
3. Packet:
   - `schema: cf3-packet-1`, `attempt`
   - `objective`: the spec task
   - `instructions`: "Execute <run>/planner/SPEC.md in full. Read the findings cache first."
   - `writes`: the spec writes, or the active slice's writes
   - `criteria_sha256` (the `sha256` field of `baseline.json`)
   - `planner: used`

   Then run `cf packet <run> --from -`.
4. Dispatch a **fresh** `cf-worker` with the packet path. Give it the outbox path printed by `cf packet`; it writes its report there and replies `saved <path>`. Then run `cf save-json <run> --kind report` (no `--from`). A missing reply or file is a failed role (fresh instance once).
5. Run `cf check <run>` (and `cf mutate <run>` if `next_action` says so), then `cf dispatch <run>`. Dispatch a **fresh** `cf-verifier` with the dispatch, check and baseline paths. Give it the nonce and the outbox path printed by `cf dispatch`; it replies `saved <path>`. Then run `cf save-json <run> --kind verdict` (no `--from`). A missing reply or file is a failed role (fresh instance once).
6. Result:
   - **PASS:** run `cf end <run> --outcome verified`. With slices, run `cf advance` until the integration slice passes.
   - **FAIL:** if `cf next <run>` says not to retry, do what it says. Otherwise run `cf retry <run>` and repeat from step 3, with `prior_failure` in the packet, on your own and without asking. At the limit, run `cf end <run> --outcome escalated`.
7. Run `cf lessons <run>`, then report to the Owner:
   - the outcome
   - the gaps
   - each lesson as "fix it?". For example: "The Worker was blocked on X because Y and did Z instead. Fix it?"

   Write knowledge and formatting fixes into `.councilflow/cache/lead-notes.md` yourself, one line each. Ask before changing the profile, skills, criteria or the technologies to avoid.

After every `cf` step, follow `cf next <run>`. If a role's JSON is refused for its shape, dispatch a fresh instance once with the error. If a verdict is refused over its judgement, never pass that error on; follow `cf next <run>`. Never work around a refusal.
