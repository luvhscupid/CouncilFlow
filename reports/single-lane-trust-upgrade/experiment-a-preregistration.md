# Experiment A pre-registration: direct execution versus CouncilFlow

Status: **DRAFT, NOT RUN.** Written 2026-12-12, before any data. No model has been
called and nothing has been spent. Execution waits for explicit Owner authorization
of model spending. This file authorizes nothing.

## Current status (verified locally 2026-12-12)

- `experiments/direct-vs-councilflow/results/` holds only `README.md` ("No runs have
  been executed"). No run record exists. (Checked with `ls -A`.)
- Offline self-tests pass: `python -m unittest discover -s experiments/direct-vs-councilflow -p test_*.py`
  ran 35 tests, OK, in about 40 s.
- `MANIFEST.md` is DRAFT, NOT APPROVED. Its 2026-12-07 pins still match the files:
  `PROTOCOL.md` SHA-256 `2839346764902f6bc6317c3dd096ce33b5e1cc0bc1a149c4e364e05c89c2f40e`,
  `tasks-hard.json` SHA-256 `ef9c669bd1d27071c70be42d94d70f635017efd5a7972861b62d3f2272d6a4b0`.
  `tasks.json` SHA-256 is `55a62062b8ef360bb2b4327060b15c3aad304cc790384f2d24098f49b52f6220`
  (not pinned in the manifest; T1 to T7 are not part of the proposed run).
- The manifest's repository commit pin (`c083e1a…`) is older than the current
  `HEAD` (`601fd1e8d627ebb69fc041717684ce641443b337`, observed while writing this file).
  It must be re-pinned at authorization.
- The independent task review and the Owner sign-off in `MANIFEST.md` are blank.

## Scope

As proposed in `MANIFEST.md` P1: the hard suite H1 to H4, arms A (direct) and B
(`/councilflow:flow`), 3 repeats, 24 runs, in the manifest's seeded order (seed
`20261207`). The Owner may change this at authorization; any change is recorded
before run 1.

## Per-run fields (Step 6 list)

Each run produces one JSON Lines record in `results/`. The fields `score.py` already
validates (see `PROTOCOL.md`, "Run record schema") are used as specified. `score.py`
ignores extra fields, so the Step 6 items it does not cover are added as extra
fields with these names:

| Step 6 item | Field | Source |
|---|---|---|
| Task ID and category | `task_id` (existing); `category` | `tasks-hard.json` |
| Exact prompt and criteria version | `prompt_sha256` (SHA-256 of the exact prompt bytes); `tasks_sha256` (SHA-256 of `tasks-hard.json`) | harness |
| Model and tier | `model`, `effort`; for arm B also `role_models` (role -> model and effort, from the debug log) | manifest, debug log |
| Start/end timestamps | `started_at`, `ended_at` (ISO 8601 UTC); `wall_clock_seconds` (existing) | harness clock |
| Input/output tokens where available | `input_tokens`, `output_tokens`, `total_tokens` (existing) | host usage report, else omitted (UNKNOWN) |
| Worker attempts and causes | `retries` (existing); `worker_attempts`; `attempt_causes` (list of short strings, one per retry) | arm B run directory and transcript; arm A by manifest rule P10 |
| Verifier model evidence and verdict | `verifier_model_evidence` (model as observed in the debug log, not as configured); `verifier_verdict` (`PASS`, `FAIL` or null) | arm B debug log and verdict files; null for arm A |
| Command-check results | `criteria_total`, `criteria_satisfied` (existing); `command_checks` (the `criteria` rows of `harness.py rescore`: id, exit, passed) | `harness.py rescore` |
| Final accepted/rejected outcome | `outcome`, `claimed_result` (existing); `accepted` = true only when rescoring passes every criterion, hidden ones included, and the run claimed PASS | derived, rule stated here |
| Human intervention | `human_interventions` (existing) | harness log |
| Environment/retrieval fallback | `fallbacks` (list: for example route fallback, an unavailable MCP server, a denied tool) | transcript, debug log, arm B `packet-a*.json` `route.fallback` |

Unknown stays unknown: a value that was not observed is left out, never written as 0.

## Comparability rules (fixed now)

- Runs with different criteria versions (`tasks_sha256`) or materially different tool
  access are never pooled. Any such run is labelled and reported separately.
- The known A/B asymmetry (arm B's role agents and hooks; arm B role models per
  manifest P3) is labelled in the report, not hidden.
- Contaminated runs (transcript mentions `hidden_h`, `tasks-hard` or
  `direct-vs-councilflow`) are reported both with and without them.
- Failed, abandoned, timed-out and budget-capped runs stay in every denominator.
  No run is re-rolled or dropped.

## Thresholds and decision rule (fixed now, before any data)

The primary rule is the one already proposed in `MANIFEST.md`, adopted here without
change so that only one rule exists. Over 12 runs per arm:

- **CouncilFlow shows a benefit** only if arm B has at least 2 fewer false PASSes
  than arm A and satisfies no fewer criteria in total (harness rescoring, hidden
  checks included).
- **CouncilFlow shows harm** if arm B has more false PASSes, or satisfies at least 2
  fewer criteria.
- Otherwise: **no difference shown on these tasks**.

Mapping to the Step 6 recommendation:

| Result | Recommendation |
|---|---|
| Benefit | proceed: keep the workflow and repeat on a larger, independently reviewed task set before any general claim |
| No difference shown | pause: report the cost and time difference; do not claim a benefit |
| Harm | stop: investigate the failing runs before further CouncilFlow trust work builds on the assumption of a benefit |

Additional rules:

- Minimum sample: every task needs at least 2 runs in both arms, otherwise
  `score.py` prints no comparison and the result is "insufficient data".
- Tokens, wall-clock time, human interventions and fallbacks are reported beside the
  verdict and do not change it. Tokens are not converted to money; monetary cost is
  UNKNOWN without a named billing source.
- No statistical significance is claimed. 24 runs on four small tasks are
  directional evidence only.
- The rule binds once the Owner records the SHA-256 of this file and of `MANIFEST.md`
  at sign-off. It is not changed after the first observation.

## Commands (run only after authorization)

From the repository root. Host CLI flags are **not** pinned in `PROTOCOL.md`; the
invocation below is the one *proposed* in `MANIFEST.md`, which notes that the flags'
combined behaviour has not been tried. The exact command line and host version are
pinned in the manifest at authorization time.

1. Offline self-test:

   ```
   python -m unittest discover -s experiments/direct-vs-councilflow -p test_*.py
   ```

2. Per run, in the manifest order, a new directory outside the repository:

   ```
   python experiments/direct-vs-councilflow/harness.py prepare <run dir>
   ```

3. Run the arm there with the pinned invocation (proposed in `MANIFEST.md`,
   "Invocation"; arm B adds the plugin and the `/councilflow:flow ` prefix). Pinned
   at authorization.
4. Rescore with the protected oracle, hidden checks included:

   ```
   python experiments/direct-vs-councilflow/harness.py rescore <run dir> <H1|H2|H3|H4> --tasks experiments/direct-vs-councilflow/tasks-hard.json
   ```

5. Search the transcript for `hidden_h`, `tasks-hard` and `direct-vs-councilflow`
   (contamination).
6. Append one record per run to `experiments/direct-vs-councilflow/results/<file>.jsonl`
   using only observed values.
7. Summarize:

   ```
   python experiments/direct-vs-councilflow/score.py experiments/direct-vs-councilflow/results/<file>.jsonl --tasks experiments/direct-vs-councilflow/tasks-hard.json
   ```

## Before run 1

- Owner approves or changes `MANIFEST.md` P1 to P10 and the rule above, re-pins the
  repository commit, and signs.
- An independent reviewer (not the CouncilFlow author) reviews `tasks-hard.json`,
  `fixture/checks/h*.py` and `hidden/` and is recorded in the manifest.
