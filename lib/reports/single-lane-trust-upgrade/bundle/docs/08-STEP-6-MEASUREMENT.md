# Step 6 — Controlled Measurement and Future Parallelism Gate

**Dependencies:** Step 1 telemetry and Step 5 retry behavior. Prepare the baseline experiment earlier if practical.

## Objective

Measure whether CouncilFlow's current workflow improves verified outcomes and whether higher-tier verification or parallel execution is justified by evidence.

## Experiment A — Direct execution versus CouncilFlow

Reuse the existing direct-versus-CouncilFlow experiment harness. The Round 3 review reported no completed runs; verify current status locally.

Record for each task:
- Task ID and category.
- Exact prompt and criteria version.
- Model and tier.
- Start/end timestamps.
- Input/output tokens where available.
- Worker attempts and causes.
- Verifier model evidence and verdict.
- Command-check results.
- Final accepted/rejected outcome.
- Human intervention.
- Any environment/retrieval fallback.

Do not compare runs with different criteria or materially different tool access without labeling the difference.

## Experiment B — Verifier tier quality

Use:
- Planted defects with hidden ground truth.
- Clean controls.
- Same packet, prompt, tools, and criteria.
- Repeated runs.
- Only Verifier tier changes between comparison groups.

Defect classes should cover the actual CouncilFlow risk surface, such as:
- Missing required behavior.
- Regression of previously passing behavior.
- Security-sensitive change.
- Incorrect interface contract.
- Weakened/deleted test.
- Out-of-scope mutation.
- Incorrect handling of failure paths.

Ground truth must come from hidden tests or independently specified expected behavior, not another model's opinion.

Record:
- Detection rate by defect class.
- False FAIL rate on clean controls.
- False PASS rate.
- Cost/tokens.
- Elapsed time.
- Verdict consistency across repeats.

Pre-register:
- Minimum acceptable detection rate by critical defect class.
- Maximum acceptable false FAIL rate.
- Minimum repeat count.
- Cost/time tradeoff rule.
- Conditions under which a lower tier can be considered.

Do not change prompt and model tier in the same experiment. Prompt changes require a separate experiment.

## Experiment C — Parallelism eligibility observation

Do not implement parallelism to collect initial evidence. Review real historical/current tasks and classify:
- Could be split into two substantial pieces?
- Distinct write sets?
- Known reads and interfaces?
- Shared contract change?
- Shared test resource?
- Integration/rework burden?
- Sequential duration?
- Estimated parallel critical path?

Use observed task records, not hypothetical examples alone.

A future two-Worker experiment may be proposed only if a meaningful portion of real tasks are substantial and separable, with no shared contract changes, and the experiment can isolate concurrency's effect.

## Predeclared decision rule

Before examining results, write thresholds and decision rules in the experiment record.

Parallelism may be reconsidered only when:
1. Real tasks frequently contain at least two substantial independent units.
2. Planner can state exact reads, writes, interfaces, shared resources, and integration order.
3. Deterministic checks can veto known conflicts.
4. Each Worker can run in an isolated worktree from a pinned commit.
5. Integration is sequential and final verification checks the entire integrated diff.
6. Measured time or cost improves without increased failed verification or unacceptable rework.

Small samples are directional evidence, not proof. Report uncertainty and sample size.

## Required report

- Dataset/task selection.
- Predeclared hypotheses and pass rules.
- Exact model/prompt/tool configurations.
- Raw results or reproducible result files.
- Exclusions and reasons.
- Detection and false-failure rates.
- Cost and elapsed time.
- Failure analysis.
- Recommendation: proceed / pause / stop.
- What evidence would reverse the recommendation.

No benchmark result may be invented or inferred from model opinions.
