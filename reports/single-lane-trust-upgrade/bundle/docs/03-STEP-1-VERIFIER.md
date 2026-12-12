# Step 1 — Fixed High-Tier Verifier and Telemetry

**Dependency:** Step 0  
**Initial target:** Opus, high reasoning effort / high tier, using the exact supported model identifier discovered in the local runtime.

## Objective

Decouple verification strength from Planner route tags and enforce the selected Verifier model at dispatch time.

## Required behavior

1. Every Verifier dispatch uses the approved Opus-high configuration, including:
   - normal flow
   - `NO_MATCH`
   - simple-change path
   - retries
   - invalid-verdict redispatch
2. No fallback may omit the model argument.
3. If the Agent/tool rejects the required model configuration, stop and report a dispatch failure.
4. Model evidence must be affirmative and match the required model. `unverified`, missing, or mismatched evidence blocks PASS.
5. The Verifier inspects the actual Git diff and complete pinned criteria.
6. Required command checks remain separate from the Verifier verdict. Both must pass.
7. Do not let Planner tags or `override_reason` lower the Verifier tier.

## Implementation investigation

Inspect the local Claude Code/Agent tool contract and existing dispatch wrapper. Determine how model and effort are actually selected and how execution evidence is captured. Do not invent a model ID or assume a prompt-level model field enforces dispatch.

Likely areas, subject to Step 0:
- `cf.py`: tier selection, packet creation, retry, verifier redispatch
- `SKILL.md`: role contract and retry instructions
- `templates/verifier.md`
- generated agent files
- tests covering model selection and evidence

## Telemetry to begin now

Record per run/attempt:
- run ID and attempt/packet ID
- selected Worker tier/model
- selected Verifier tier/model
- observed model evidence and verification status
- input/output tokens where actually available
- elapsed time
- retry cause and cause confidence/source
- Worker outcome
- Verifier outcome
- command-check outcome
- final run outcome

Do not fabricate token counts or elapsed-time precision. Missing fields are `unknown` and should remain distinguishable from zero.

## Failure cases

- Required model unavailable.
- Model argument rejected.
- Retry path silently omits model.
- Model evidence missing, unverified, or mismatched.
- Verifier dispatched with Planner-derived low tier.
- Command check passes but Verifier is missing or FAIL.
- Verifier PASS but command check fails.

All must block successful completion.

## Acceptance tests

- `NO_MATCH` dispatches the fixed Verifier tier.
- Simple-change dispatches the fixed Verifier tier.
- Retry and invalid-verdict redispatch preserve the fixed tier.
- Tool/model rejection blocks; there is no model-less fallback.
- Missing/unverified model evidence blocks.
- Mismatched model evidence blocks.
- Planner tag and `override_reason` cannot lower Verifier tier.
- A command PASS without Verifier PASS cannot finish.
- Verifier PASS without command PASS cannot finish.
- Telemetry is emitted with unknown values represented honestly.

## Experiment discipline

Do not claim Opus catches more defects merely because it is more expensive. Step 6 compares tiers using the same packets, prompts, tools, repeated runs, hidden defect ground truth, and clean controls.
