# Step 5 — Cause-Aware Retry and Escalation

**Dependency:** Step 4

## Objective

Stop treating every blocked or failed attempt as the same kind of Worker failure. Retry according to cause, preserve contiguous packet numbering, and bound every loop.

## Cause taxonomy

| Cause | Action | Worker attempt consumed? | Tier |
|---|---|---:|---|
| Known complexity | Start at computed safe tier | Yes, when dispatched | High enough to meet floor |
| Unknown complexity | Start at minimum safe tier | Yes | Minimum safe |
| Implementation failure | Retry once at same tier with concrete reproduction; escalate if same criterion fails again or previously passing criterion breaks | Yes | Raise one tier on trigger |
| Missing context | Retrieve/supply missing context | No Worker attempt until ready | Same tier |
| Bad task packet | Re-plan packet | No Worker attempt until ready | Same tier |
| Wrong/ambiguous criteria | Ask owner/user | No | No automatic change |
| Environmental failure | Pause and repair environment | No | Same tier |
| Invalid Verifier verdict | Redispatch Verifier under fixed high-tier policy | No Worker attempt | Worker tier unchanged |
| Out-of-scope write | Reject attempt; amend packet only with explicit authorization, recompute floor, new attempt | Yes if Worker ran | Recompute |
| Unknown cause | Fail closed and ask owner/user | No automatic retry | Never lower |

## Attempt accounting

- Preserve contiguous packet numbering required by current run-directory assumptions.
- Track separate counters by cause category.
- Worker implementation attempts have a maximum of three.
- Non-implementation recovery loops have a small independent cap (initial proposal: two retries per cause class), then ask the owner/user.
- Do not let environment or missing-context loops consume Worker implementation attempts.
- A model may suggest a cause. That suggestion can pause or escalate but cannot lower a tier.
- If the cause cannot be established reliably, treat it as unknown and stop rather than guessing.

## Escalation trigger

For implementation failures:
- First failure: retry once at same tier with a concrete reproduction and corrected evidence/context.
- Same criterion fails again, or a previously passing criterion regresses: raise one tier for the next attempt.
- Never exceed the computed risk floor or configured top tier.
- If the next tier is unavailable or the three-attempt cap is reached, stop and report the evidence.

Do not escalate for:
- Missing context.
- Incorrect packet.
- Environmental failure.
- Invalid Verifier verdict.
Those require correcting the corresponding failure source.

## Retry packet integrity

- Retry must not silently copy a stale packet and append a vague note.
- Record what changed: reproduction, context, packet correction, criteria clarification, environment repair, or tier.
- Criteria are immutable unless the owner/user explicitly changes them.
- A wrong criterion is not repaired by a stronger model.
- Recompute risk floor whenever declared writes or task scope changes.

## Failure cases

- Environment failure consumes Worker attempt.
- Missing context creates infinite retry loop.
- Bad packet escalates model instead of replanning.
- Unknown cause is treated as implementation failure without evidence.
- Retry silently omits fixed Verifier model.
- Attempt count becomes non-contiguous.
- Tier drops after retry.
- Same criterion fails twice but no escalation occurs.
- Model-provided cause lowers tier.

## Acceptance tests

- Environment failure does not consume Worker attempt.
- Missing context does not consume Worker attempt.
- Bad packet causes re-plan at same tier.
- Wrong criteria asks owner/user.
- Invalid Verifier verdict redispatches Verifier without changing Worker tier.
- Same criterion fails twice due to implementation failure and next attempt raises one tier.
- Previously passing criterion breaks and next attempt raises one tier.
- Unknown cause stops and asks owner/user.
- Cause-specific retry cap is enforced.
- Worker attempt cap is three.
- Packet numbering remains contiguous.
- Retry records the concrete corrective action.
