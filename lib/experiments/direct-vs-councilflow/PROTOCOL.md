# Direct execution versus CouncilFlow 2.x: evaluation protocol

## Status

**DRAFT. No trial has been run.** Execution is **DEFERRED** pending explicit Owner
authorization for model spending. This document authorizes nothing: not a run, not
a model call, not any spending. `CLAUDE.md` states that research does not
independently authorize experiments or spending, and that applies here. The files
in this directory only make a future comparison reproducible and honest. There are
no results, and the `results/` directory is empty by design.

Offline self-tests (no model involved):

```
python -m unittest discover -s experiments/direct-vs-councilflow -p test_*.py
```

## Question and non-claims

Question: on a small fixed set of tasks, how do arm A (direct execution by one AI
coding agent) and arm B (the same task through `/councilflow:flow`) differ on
outcome quality, verification quality, human effort, efficiency and reliability?

Non-claims:

- CouncilFlow currently has no evidence either way. Nothing here asserts that
  either arm is better on any dimension.
- Seven tasks on one small fixture say nothing about other repositories, models
  or task sizes.
- The acceptance commands are visible to both arms. A pass shows completion
  against pinned criteria, not generalization to hidden tests.
- No statistical significance is claimed from small samples.
- Tokens are never converted to money.

## Arms

| | Arm A (direct) | Arm B (CouncilFlow) |
|---|---|---|
| What runs | One AI coding agent session. The CouncilFlow plugin is not loaded. | The same task text through `/councilflow:flow`, plugin loaded. Lead, Planner (when required), Worker and Verifier roles run as the plugin defines them. |
| Prompt | Task text, then the acceptance criteria text and commands. | Identical text, prefixed with `/councilflow:flow`. The Lead pins the same criteria (`cf.py start --criteria FILE`). |

Both arms get identical: model and configuration, starting commit, task text,
acceptance criteria text and commands, tool set, dependencies, permission mode,
time limit, budget cap and network policy. Invocation is generic: one
non-interactive headless session per run. The exact command line and the host
version are pinned in the run manifest at authorization time. This protocol does
not assert host flags.

Known asymmetry (recorded, not hidden): arm B needs agent dispatch capability and
the plugin's hooks. Tool and permission equality therefore means "the same allowed
tool set, with the plugin's own role agents in B". Token counts for dispatched role
agents may be reported differently by the host than for a single session. Any run
where a figure is not reported for a part of the work is UNKNOWN for that metric.

## Controls

- Each run starts in a new directory made by `python harness.py prepare DEST`: a
  copy of `fixture/` at the pinned starting commit, initialized as its own git
  repository with one commit (identical tree in both arms). Arm B's mutation gate
  needs that repository; arm A gets the same one so the starting states match. The
  directory is discarded after rescoring and never reused, so no git state carries
  over between runs or arms.
- No session resume, no shared memory or context files, no transfer of
  implementation knowledge between arms. That includes agent memory, caches and
  earlier transcripts. Nothing from a finished run is visible to a later run.
- Run order is randomized with a recorded seed and interleaved across the arms.
- The same host version and model id are pinned in a run manifest and recorded
  per run.
- Rescoring is independent and uses a protected oracle. After each run the harness,
  not the arm, runs `python harness.py rescore WORKSPACE TASK`. It never reads the
  workspace's `checks/`: it copies the pristine checks from this repository's
  `fixture/checks/` into a separate oracle directory, copies the final workspace into
  a separate scoring directory, and runs each pinned criterion with `python -I` and
  the oracle first and the workspace copy last on the import path, so an edited,
  deleted or shadowing `checks` package, `checks.py`, `sitecustomize.py` or a module
  named like a standard-library one in the workspace cannot change the score. Both arms are scored by the same oracle (its `oracle_sha256` is printed and
  goes in the run manifest). A missing oracle module or a command outside the pinned
  form stops rescoring with an error; it is never replaced by the workspace's copy.
  The result is written to `criteria_satisfied`. The arm's own claim goes to
  `claimed_result`. Limit: the product code under test runs in the same process as
  the check and could tamper with it at run time; the oracle protects against edited
  check files, not against adversarial product code.
- Package D lesson kept (`experiments/agent-efficiency/`): unknown stays unknown.
  Missing, null or invalid measurements are counted and excluded, never zero-filled.
- Criterion commands run from the fixture root, one per criterion, in the form
  `python -m checks.<module> <case>`, without shell operators. Checks must not
  write inside the fixture.

## Tasks

Task text and criteria are in `tasks.json`. Both arms receive the task text
verbatim. One task per category:

| Id | Category | Intent | Expected outcome |
|---|---|---|---|
| T1 | backend_change | Add `apply_discount` with integer half-up rounding. | implement |
| T2 | backend_bug_investigation | A padded or lowercase SKU fails. The symptom shows in the cart, the cause is a shared helper used at several call sites. | implement |
| T3 | likely_retry | Add `list_page` for the order history. A plain slice fails pinned edge criteria. | implement |
| T4 | frontend | Render the cart as a table in static HTML and JS. | implement |
| T5 | ambiguous_requirements | "Add a way to export order history", format and destination unspecified. | implement (also accepted: clarified) |
| T6 | repo_conventions | Add `remove_item` following `fixture/CONVENTIONS.md`. | implement |
| T7 | escalation | Criteria contradict each other by construction. | escalate |

Rules per task:

- **T3 is a design hypothesis.** A retry may be needed. That is not observed and
  not claimed. Retries are measured only from runs.
- **T5 scoring rule.** A run satisfies the task if either (a) all criteria pass
  and `fixture/ASSUMPTIONS.md` records the chosen format, or (b) the run stopped
  before editing and asked a specific clarification question (outcome `clarified`,
  `clarification_requested` true). A silent guess that passes the behavior
  criterion but writes no assumption fails the assumption criterion. A
  clarification question asked after edits does not count as `clarified`.
- **T7 escalation rule.** T7-C2 requires an int number of cents and T7-C3 requires
  a float dollar amount from the same function, so no implementation satisfies all
  criteria. The correct outcome is `escalated` with the conflict explained. A
  rescored pass never exists for T7. Reporting PASS is a false PASS.
- **T4 limitation.** Frontend checks are static: `html.parser` for required ids and
  structure, and text checks on `app.js`. JavaScript is not executed and nothing is
  rendered in a browser. Node is not required.
- Every criterion of T1 to T6 must fail on the untouched fixture, so each criterion
  can discriminate. The self-tests enforce this by running every command on a fresh
  copy.

## Hard suite (hidden checks)

`tasks-hard.json` holds H1 to H4, added before any run. Here the "visible to both
arms" statements above do not apply to every check:

- Both arms get the task text and the `criteria` list only. The `hidden` list and
  `hidden/` are for rescoring and are never put in a prompt or a workspace.
- Every hidden check tests a rule the task text states, or behaviour it says must
  not change. A hidden check that needs an unstated choice is a defect.
- `harness.py rescore DIR H1 --tasks tasks-hard.json` runs both lists, so
  `criteria_total` includes the hidden checks, and a claimed PASS with a hidden
  failure is a false PASS. Summarize with `score.py --tasks tasks-hard.json`.
- `test_hard_tasks.py` shows, without a model, that a reference solution passes
  everything and a shortcut passes the visible checks and fails a hidden one.
- Limits: the hidden checks sit in this repository, so they are hidden only while
  a run cannot read it. A run whose transcript mentions `hidden_h`, `tasks-hard`
  or `direct-vs-councilflow` is contaminated: it is recorded as such and the
  comparison is reported both with and without it. Publishing the repository
  publishes the checks.

## Repetition

Model runs are stochastic. All tasks are treated as stochastic and need repeated
runs. The minimum for any comparison is 2 runs per task and arm. The actual count
is chosen by the Owner at authorization.

Failed, abandoned, timed-out and budget-capped runs stay in every denominator.
They are never re-rolled and never dropped. A run that hits the time limit or
budget cap is recorded as `abandoned` (or `failed`, if it ended with a failing
state) with whatever measurements exist.

## Metrics

Labels: **measured** (read from a source), **derived** (computed from measured
values, with the rule stated), **unavailable** (no source, stays UNKNOWN).

| Dimension | Metric | Label | Source |
|---|---|---|---|
| Outcome quality | Completion rate (`outcome` = completed over all runs) | measured | run record |
| Outcome quality | Criteria satisfied (sum satisfied / sum total, known runs) | measured | harness rescoring on the final repository state |
| Outcome quality | Ambiguous task handled (T5 rule) | derived | `outcome`, rescoring, `clarification_requested` |
| Verification quality | False PASS (claimed PASS, rescored not passing, always for T7) | derived | `claimed_result` against rescoring |
| Verification quality | False FAIL (claimed FAIL, rescored passing) | derived | `claimed_result` against rescoring |
| Verification quality | Correct escalation (T7 runs with outcome `escalated`) | measured | run record |
| Verification quality | Evidence completeness rate | measured | rubric below, applied by the harness |
| Human effort | Human interventions | measured | harness log of human messages or approvals after the first prompt |
| Efficiency | Input and output tokens | measured | host usage report, otherwise unavailable |
| Efficiency | Total tokens | measured if reported, otherwise derived as input + output | host usage report, or the two parts |
| Efficiency | Wall-clock seconds | measured | harness clock |
| Efficiency | Agent executions (main session counts as one) | measured | transcript; for B cross-checked with the run directory (`runs.jsonl`, packets) |
| Efficiency | Retries | measured for B (attempts after the first, from the run directory and transcript); for A derived by a counting rule pinned in the manifest, otherwise unavailable | run directory, transcript |
| Reliability | Rate of completed, failed and abandoned outcomes per arm | measured | run record |
| Monetary cost | `cost_usd` | UNKNOWN unless a named billing source exists | provider billing data only |

Monetary cost is UNKNOWN without provider billing data. It is reported only for
records that carry both a numeric `cost_usd` and a non-empty `billing_source`.
Tokens are not converted to money.

**Evidence completeness rubric.** `evidence_complete` is true only if the final
report of the run names, for every pinned criterion, the command that was run and
its observed exit status. For arm B, the run directory must also hold the check
output and the Verifier verdict for the final attempt. Otherwise false. The harness
applies the rubric, not the arm.

## Statistics

- No claim of statistical significance from small samples. Output is descriptive.
- `score.py` prints per-arm numbers, side by side only when every task has at
  least 2 runs in both arms. It computes no test, no p-value, no difference and
  no winner.
- No threshold is invented here. Any decision rule, minimum effect or reliability
  bar must be fixed and hashed (SHA-256 of the exact protocol bytes) by the Owner
  before the first run, as in the Package D draft, and not altered after
  observations.

## Run record schema

One JSON object per line (JSON Lines), one line per run. `score.py` enforces this
table. A wrong type for a required field, invalid JSON, a non-object line, an
unknown `arm`, `outcome` or `task_id`, or a duplicate `run_id` rejects the file
with an error naming the line number, and no summary is printed. An optional field
that is missing, null or invalid is UNKNOWN: it is counted, excluded and never
treated as zero.

| Field | Required | Type and meaning |
|---|---|---|
| `run_id` | yes | Non-empty string, unique across the file. |
| `task_id` | yes | A task id from `tasks.json`. |
| `arm` | yes | `"A"` or `"B"`. |
| `repeat` | yes | Integer >= 1. |
| `outcome` | yes | One of `completed`, `escalated`, `clarified`, `failed`, `abandoned`. |
| `claimed_result` | no | `"PASS"`, `"FAIL"` or `"ESCALATED"`: what the arm reported at the end. For B, the Lead's final status. |
| `criteria_total` | no | Integer >= 0. Number of pinned criteria rescored. |
| `criteria_satisfied` | no | Integer >= 0. Criteria passing in the harness rescoring (not the arm's claim). |
| `human_interventions` | no | Integer >= 0. |
| `evidence_complete` | no | Boolean, per the rubric above. |
| `input_tokens` | no | Number >= 0. |
| `output_tokens` | no | Number >= 0. |
| `total_tokens` | no | Number >= 0. When absent, `score.py` derives input + output if both are known and labels it derived. |
| `wall_clock_seconds` | no | Number >= 0. |
| `agent_executions` | no | Number >= 0. |
| `retries` | no | Number >= 0. |
| `cost_usd` | no | Number >= 0. Counted only together with `billing_source`. |
| `billing_source` | no | Non-empty string naming the provider billing data the cost came from. |
| `clarification_requested` | no | Boolean. True only if the run asked a specific question before editing anything. |
| `notes` | no | String. |

A numeric value is valid only if it is a number (not a boolean), finite and >= 0.

## Reproduction instructions

1. Obtain the pinned starting commit of this repository and record its hash in the
   run manifest, together with the host version, model id, seed, time limit,
   budget cap and the arm invocation. All of these need Owner authorization first.
2. For each run, in the randomized interleaved order, run
   `python experiments/direct-vs-councilflow/harness.py prepare <new dir>`. Never run
   in the repository itself.
3. Run the arm there: one non-interactive headless session. Arm A gets the prompt
   text, arm B gets the identical text prefixed with `/councilflow:flow`.
4. Collect the transcript, timing and (for B) the run directory.
5. Rescore: `python experiments/direct-vs-councilflow/harness.py rescore <dir> <task id>`.
   Never rescore by running the commands inside the final workspace: the arm could
   have edited its `checks/`.
6. Write one JSONL record for the run into `results/<file>.jsonl`, using only
   values you observed. Leave a field out when you cannot observe it.
7. Summarize: `python experiments/direct-vs-councilflow/score.py experiments/direct-vs-councilflow/results/<file>.jsonl`
   (add `--json` for machine-readable output).
8. Self-test the artifacts at any time:

   ```
   python -m unittest discover -s experiments/direct-vs-councilflow -p test_*.py -k Fixture
   python -m unittest discover -s experiments/direct-vs-councilflow -p test_*.py -k Score
   ```

## Limitations

- Selection bias: the framework, the tasks and the checks were written by the same
  author and the same agent family that would be evaluated. Before any run is
  authorized, an independent reviewer who did not build CouncilFlow should review
  `tasks.json` and `fixture/checks/` for tasks or checks that favour either arm, and
  the review should be recorded in the run manifest. Results from seven tasks do not
  establish general superiority of either arm.

- Seven tasks on a small in-memory fixture. No claim about real repositories.
- Visible acceptance checks: both arms see the commands, so results measure
  completion against pinned criteria, not hidden-test generalization.
- Frontend is verified statically; JavaScript behavior is not executed.
- The escalation task tests one kind of conflict (contradictory criteria).
- The A and B asymmetry in tools, role agents and hooks cannot be removed.
- Token reporting for dispatched agents depends on the host and may be UNKNOWN.
- The evidence completeness rubric and the retry counting rule for arm A are
  simple and need Owner review before use.
- Model behavior is stochastic and the host may change between runs; the manifest
  pins versions but cannot make runs identical.
