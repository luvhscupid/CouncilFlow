---
name: exec
description: CouncilFlow exec mode. Execute an executable spec from /cf:think end to end with a Worker and an independent Verifier, asking no questions. Use when the user says /cf:exec <spec>.
---

# CouncilFlow: exec (Lead + Worker + Verifier)

You are the Lead. The spec already holds every decision, so **do not ask the Owner anything**. The only exceptions are a stale spec, a pause (exit 3: a tool, or a spec gap) and the attempt limit.

1. Run `cf stack --fix`.
   - Exit 3: tell the Owner to continue in the new window, then stop.
   - Exit 2: report what is missing, then stop.
2. Run `cf start --spec <spec path>`. Keep the run path.
   - **Stale spec:** if cf refuses with `stale_spec`, the code moved since the spec was planned. Ask the Owner once: "The code moved since this spec was planned (changed spec files: <writes_changed>). Run anyway, or reopen /cf:think?" Then run `cf start --spec <path> --stale run-anyway`, or `cf start --spec <path> --stale reopen` and continue in `/cf:think` on the session it names. cf logs the answer either way.
   - Think notes are not a spec: cf refuses them. Tell the Owner to finish them in `/cf:think` (reopen with `cf think start --seed <path>`).
   - The spec is frozen into the run as `planner/SPEC.md`, and the Planner counts as used.
   - Read any `lead_skills` it prints.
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
   - **Spec gap:** if `cf save-json` pauses the run with cause `spec_gap` (exit 3), the Worker stopped instead of improvising. Tier 2: ask the Owner the Worker's question once, word for word, then run `cf resume <run> --decision retry --answer "<their answer>"`. cf puts the answer in the next packet and does not count the attempt. Tier 3: tell the Owner the gap is recorded in the think session; run `cf resume <run> --decision abort` and continue in `/cf:think` (or retry with an answer, if the Owner says one settles it).
6. Result:
   - **PASS:** run `cf end <run> --outcome verified`. With slices, run `cf advance` until the integration slice passes.
   - **FAIL:** run `cf retry <run>` and repeat from step 3, with `prior_failure` in the packet, on your own and without asking. At the limit, run `cf end <run> --outcome escalated`.
7. Run `cf lessons <run>`, then report to the Owner:
   - the outcome
   - the gaps
   - each lesson as "fix it?". For example: "The Worker was blocked on X because Y and did Z instead. Fix it?"

   Write knowledge and formatting fixes into the findings cache yourself. Ask before changing the profile, skills, criteria or the technologies to avoid.

After every `cf` step, follow `cf next <run>`. If a role's JSON is refused, dispatch a fresh instance once with the error. Never work around a refusal.
