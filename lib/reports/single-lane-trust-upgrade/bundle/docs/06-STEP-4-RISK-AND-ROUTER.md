# Step 4 — Deterministic Risk Floor and Semantic Router Replacement

**Dependency:** Step 3  
**Owner authority:** Risk-floor downgrades remain owner-controlled.

## Objective

Remove the redundant current route lookup as an execution dependency and replace its safety responsibility with deterministic, raise-only tier rules.

## Current-review finding to reconcile

At `835932b`, the review reported:
- `cf.py` calls `cfcaps.route_aurelio`.
- The router uses `IndexedRouter` with `FastEmbedEncoder` and `BAAI/bge-small-en-v1.5`.
- It receives Planner-selected `route_tags` drawn from the same 19 phrases used as route examples.
- Router output sets Worker floor and Verifier tier.
- Runtime threshold was reported as 0.70 while `routes.json` threshold/margin were not read by the router function.
- A non-empty `override_reason` could bypass the floor.

These are findings to confirm locally, not assumed local truth.

## Required behavior

### Before Worker dispatch

Compute the minimum safe Worker tier using:
- Exact declared write paths.
- Pinned criteria text and task category where relevant.
- Owner-maintained sensitive-module rules.
- Existing deterministic constraints.

Planner recommendation may raise the tier. It cannot lower the computed floor.

### After Worker execution

Inspect the actual diff:
- Any changed sensitive path is classified.
- Any out-of-scope change fails the attempt.
- Any newly discovered sensitive file requires write-set amendment, floor recomputation, and a new attempt at the resulting tier.
- Do not accept low-tier work merely because the sensitive file was not declared.

The Verifier remains fixed high-tier during this project, so post-diff risk does not lower or needlessly re-select the Verifier tier.

### Override semantics

- `override_reason` text alone cannot lower a floor.
- Only an authenticated/explicit owner action may authorize a downgrade.
- Record the previous floor, requested floor, owner authorization, reason, timestamp, and resulting floor.
- If owner authorization cannot be established by the existing interaction contract, block and ask the owner. Do not invent an identity mechanism.

## Router replacement

Replace the current 19-tag semantic lookup with deterministic mapping only after proving behavioral equivalence for all existing tags.

Acceptance:
- All 19 existing tags preserve their intended Worker-tier mapping.
- Risk floors remain correct without embedding model download.
- No network/model download is needed for the mapping.
- No hidden Semantic Router dependency remains in the execution path.
- Remove dead configuration and dependencies only when no remaining call site uses them.
- Update CI, tests, docs, and generated agent artifacts consistently.
- Removing a mandatory service requires explicit owner approval; this plan records approval to replace the redundant mapping, but the implementer must still identify the exact service/CI/config changes and report them before removal.

Do not replace Semantic Router with a second classifier. No additional classifier is authorized.

## Ponytail pin correction

If the current pin is line-ending-sensitive:
- Normalize line endings for comparison.
- Preserve meaningful content and the pinned version/source.
- Do not weaken the content integrity check.
- Ponytail Ultra remains mandatory for all coding Workers.
- It may challenge implementation approach but cannot alter pinned criteria. A genuine conflict returns `blocked`.

## Failure cases

- Planner tag lowers risk floor.
- Override string bypasses floor.
- Sensitive path added after initial packet.
- New mapping changes any of the 19 legacy tag outcomes.
- Runtime still downloads embedding model.
- Dead config remains active or a required call site is accidentally removed.
- Ponytail LF/CRLF mismatch causes false drift.
- Ponytail content genuinely changes but normalization incorrectly hides it.

## Acceptance tests

- Migration path tagged as typo/rename remains at high floor.
- Every sensitive path raises or preserves floor.
- Planner recommendation cannot lower floor.
- `override_reason` alone cannot lower floor.
- Owner-authorized downgrade is auditable and tested, if supported.
- Adding a sensitive write recomputes floor before the next Worker attempt.
- All 19 old tags preserve intended Worker tier.
- No model download occurs in deterministic mapping path.
- Ponytail LF and CRLF copies with identical normalized content compare equal.
- Actual Ponytail content drift still blocks.
- Every coding Worker receives the mandatory Ponytail skill and missing skill blocks dispatch.
