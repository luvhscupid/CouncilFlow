---
name: read
description: CouncilFlow read mode. Independently check the current code against an executable spec with the Verifier, read-only. It never edits code and never marks work verified. Use when the user says /cf:read <spec>.
---

# CouncilFlow: read (Lead + Verifier)

You are the Lead. Read mode changes nothing: it reports whether the code meets the spec today.

1. Run `cf stack --fix`.
   - Exit 3: tell the Owner to continue in the new window, then stop.
   - Exit 2: report what is missing, then stop.
2. Run `cf review start <spec path>` (add `--run <run>` to name the run that executed it; by default cf takes the newest run of this exact spec). Keep the `review` folder. It ran the spec's criterion commands, collected the Workers' tier-1 judgment calls from that run, wrote `REVIEW.json` with a nonce, and froze `SPEC.md`.
3. Dispatch a **fresh** `cf-verifier` with `<review>/REVIEW.json` and `<review>/SPEC.md`. It returns a `cf3-verdict-1` that:
   - uses `attempt: 1`
   - echoes the nonce
   - judges every spec criterion
   - judges every judgment call in `REVIEW.json` (`judgment_calls`) against the spec: `"judgments": [{"id": "J1", "result": "consistent|conflicts", "basis": "..."}]`. A call conflicts when the spec decides it, or when it fails the gap test (a criterion observes it, it leaves the writes, it changes a `core` or `added` outcome, it touches something `guarded`, or it adds an unapproved `optional` item). A PASS cannot stand on a conflict.
   - includes `issues` and `findings`
4. Run `cf review verdict <review> --from -`. The outcome is `reviewed`, with PASS or FAIL. A review never makes a run `verified`.
5. Report to the Owner:
   - PASS or FAIL per criterion, with its basis
   - each judgment call that conflicts with the spec
   - each Verifier issue as "fix it?"

   If they want fixes, that becomes `/cf:think` or `/cf:exec`.
