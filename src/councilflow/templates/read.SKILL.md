---
name: read
description: CouncilFlow read mode. Independently check the current code against an executable spec with the Verifier, read-only. It never edits code and never marks work verified. Use when the user says /cf:read <spec>.
---

# CouncilFlow: read (Lead + Verifier)

You are the Lead. Read mode never edits code itself: it reports whether the code meets the spec today. If a spec command changes the repository, `cf review start` reports it, a PASS is refused, and nothing is reverted.

1. Run `cf stack --fix`.
   - Exit 3: tell the Owner to continue in the new window, then stop.
   - Exit 2: report what is missing, then stop.
2. Run `cf review start <spec path>`. Keep the `review` folder. It ran the spec's criterion commands, wrote `REVIEW.json` with a nonce, and froze `SPEC.md`.
3. Dispatch a **fresh** `cf-verifier` with `<review>/REVIEW.json` and `<review>/SPEC.md`. Read mode has no outbox: tell it to write no file and return the JSON as its final message. It returns a `cf3-verdict-1` that:
   - uses `attempt: 1`
   - echoes the nonce
   - judges every spec criterion
   - includes `issues` and `findings`
4. Run `cf review verdict <review> --from -`. The outcome is `reviewed`, with PASS or FAIL. A review never makes a run `verified`.
5. Report to the Owner:
   - PASS or FAIL per criterion, with its basis
   - each Verifier issue as "fix it?"

   If they want fixes, that becomes `/cf:think` or `/cf:exec`.
