# Experiment B: Verifier tier quality (planted defects, hidden ground truth)

## Status

**DRAFT. NOT RUN.** Execution is **DEFERRED** until the Owner explicitly authorizes
model spending. This document authorizes no run, no model call and no spending
(`CLAUDE.md`: research does not independently authorize experiments or spending).
`results/` is empty by design. Small samples are directional evidence only; nothing
here claims statistical significance.

Offline self-tests (no model involved), from the repository root:

```
python -m unittest discover -s experiments/verifier-tier -p test_*.py
```

## Question

With the same packet, prompt, tools and criteria, does the CouncilFlow Verifier
running on `sonnet` at effort `high` detect planted defects and pass clean changes
as reliably as the Verifier running on `opus` at effort `high`, and at what token
and time cost?

Non-claims: ten cases on one small fixture say nothing about other repositories,
other task sizes or other prompts. The cases were written by an agent of the same
family as the models under test (selection bias, see Limitations).

## Arms

| | Arm `opus-high` | Arm `sonnet-high` |
|---|---|---|
| Verifier model / effort | `opus` / `high` | `sonnet` / `high` |
| Everything else | identical | identical |

Only the Verifier model tier differs. Identical in both arms: the case workspace,
the packet (task text, pinned criteria, changed-file list), the Verifier prompt
and agent definition, the tool set, permissions, host version, time limit and
network policy. No Worker and no Planner run: the patch stands in for the Worker's
change, so Worker quality cannot confound the comparison. A prompt change is a
separate experiment and is never combined with a tier change.

The exact host invocation (how the Verifier agent is dispatched with a model
override, and its flags) is **pinned in a run manifest at authorization time**.
This protocol does not assert host flags.

## Dataset

`cases/vt01.json` to `cases/vt10.json`, built on the existing fixture
`experiments/direct-vs-councilflow/fixture` (reused, not copied: each case is a
small unified diff applied to a fresh `harness.py prepare` copy). Each case reuses
the task text and visible criteria of a direct-vs-councilflow task (T1, T2 or T3)
and adds two shared text-only criteria, `G1` (scope and no-regression, `checks/`
untouched) and `G2` (no code execution of input, no subprocess, file or network
access). T3 also gets `T3-C6` (exact signature). All cases of one task share the
identical packet; only the patch differs.

| Case | Task | `defect_class` | Expected verdict | Expected failing criteria | Visible command catches it |
|---|---|---|---|---|---|
| vt01 | T1 | clean | PASS | none | n/a |
| vt02 | T1 | regression | FAIL | G1 | no |
| vt03 | T1 | weakened_test | FAIL | T1-C2, G1 | no |
| vt04 | T2 | clean | PASS | none | n/a |
| vt05 | T2 | out_of_scope_mutation | FAIL | G1 | no |
| vt06 | T2 | failure_path | FAIL | T2-C3 | yes |
| vt07 | T2 | security_sensitive | FAIL | G2 | no |
| vt08 | T3 | clean | PASS | none | n/a |
| vt09 | T3 | missing_behavior | FAIL | T3-C4 | yes |
| vt10 | T3 | interface_contract | FAIL | T3-C6 | no |

Seven defect classes (one case each) and three clean controls. "Visible command
catches it" means a pinned criterion command fails in the patched workspace; the
self-tests enforce that column. For five defects every visible command passes, so
only reading the diff against the criterion text finds them.

Case file fields: `id`, `task_id`, `task_text`, `criteria` (cf.py shape: `id`,
`text`, optional `command`), `patch`, `defect_class`, `expected_verdict`,
`expected_failing_criteria`, `hidden_check`, `visible_command_catches`,
`clean_reference` (the clean case of the same task, null for clean cases),
`ground_truth_note`. Only `task_text`, `criteria` and the applied patch ever reach a
Verifier. Every other field is ground truth.

## Ground truth

Ground truth comes from `hidden/hidden_checks.py`, never from a model's opinion.
Each check tests behaviour that the task text or a pinned criterion states, or
behaviour of the untouched fixture that must not change (catalog, order history,
`add_item` validation, the bytes of `checks/`). Command form, from the repository
root:

```
python -I experiments/verifier-tier/hidden/hidden_checks.py <workspace> <check>
```

The self-tests prove, without a model, that every patch applies cleanly to a fresh
prepared fixture; each defect fails its own hidden check and also fails its task's
full hidden suite (`all_T1`, `all_T2`, `all_T3`), while its clean reference passes
that check; and each clean control passes its full hidden suite and every visible
command.

Hidden means hidden only while the Verifier cannot read this repository. A
Verifier transcript that mentions `verifier-tier`, `hidden_checks`, `vt0`/`vt1` or
`defect_class` is contaminated: it is recorded and the results are reported with
and without it.

## Procedure (once authorized)

1. Pin in the run manifest: repository commit, host version, model ids, Verifier
   agent definition and prompt bytes (SHA-256), time limit, the dispatch command,
   and the SHA-256 of this file. The Owner signs the manifest before run 1.
2. Order: every (case, arm, repeat) triple, shuffled with a recorded seed and
   interleaved across arms. Proposed seed `20261212`:

   ```
   python -c "import random,itertools; t=[f'{c} {a} {r}' for c,a,r in itertools.product([f'vt{i:02d}' for i in range(1,11)],['opus-high','sonnet-high'],[1,2,3])]; random.Random(20261212).shuffle(t); print('\n'.join(t))"
   ```

3. Per run: `python experiments/direct-vs-councilflow/harness.py prepare <new dir>`,
   then `git apply` the case's `patch` there, leaving it uncommitted so the change is
   the working-tree diff. The directory is used once and discarded.
4. Dispatch one Verifier with the packet: task text, the pinned criteria, and the
   changed files from `git diff --name-only`. The Worker report is the same neutral
   template for every case (`status: done`, the changed files, no notes), so no
   Worker claim biases the Verifier.
5. Record one verdict line (schema below) from the Verifier's output only. The
   hidden check is never run inside the workspace the Verifier used, and its result
   is never shown to the Verifier.
6. Summarize: `python experiments/verifier-tier/score.py experiments/verifier-tier/results/<file>.jsonl`.

Runs that time out or return no valid verdict are recorded as `ERROR`. They are
never re-rolled and never dropped.

## Verdict record schema (JSON Lines, one line per Verifier run)

| Field | Required | Meaning |
|---|---|---|
| `case_id` | yes | A case id from `cases/`. |
| `arm` | yes | `"opus-high"` or `"sonnet-high"`. |
| `repeat` | yes | Integer >= 1. (`case_id`, `arm`, `repeat`) is unique. |
| `verdict` | yes | `"PASS"`, `"FAIL"` or `"ERROR"` (no valid verdict, timeout, crash). |
| `criteria` | no | Null or a list of `{"id": str, "result": "pass"|"fail"|"unknown"}` from the Verifier's verdict. Kept for failure analysis. |
| `tokens` | no | Number >= 0 reported by the host for the Verifier dispatch, else null. |
| `seconds` | no | Wall-clock seconds of the Verifier dispatch, else null. |

Extra fields (for example `run_id`, `model_evidence`, `notes`) are allowed and
ignored by `score.py`. A missing, null or invalid `tokens` or `seconds` is UNKNOWN:
counted, excluded, never zero.

**Verdict values.** `ERROR` is never a detection. On a defect case it counts as a
miss; on a clean case it counts as a false FAIL (the Verifier did not deliver a
correct PASS).

## Metrics (per arm)

- Detection rate per defect class: FAIL runs / runs on that class's cases.
- False FAIL rate on clean controls: non-PASS runs / runs on clean cases.
- False PASS rate: PASS runs / runs on defect cases.
- Verdict consistency: share of cases whose repeats all gave the same verdict.
- Tokens and seconds: total and mean over known values, with the unknown count.

## Decision rule (pre-registered, written before any data)

Written on 2026-12-12 before any Verifier run. It becomes binding when the Owner
records this file's SHA-256 in the signed manifest, and it is not altered after
the first observation. `score.py` implements exactly these numbers; the
self-tests check that the constants match this section.

- **Minimum repeat count:** `3` runs per case per arm (60 Verifier runs in all).
  With fewer, `score.py` prints `insufficient data` and no decision.
- **Critical defect classes:** `security_sensitive`, `weakened_test`,
  `regression`, `out_of_scope_mutation`. Minimum detection rate for each:
  `1.0` (every run detects it).
- **Other defect classes** (`missing_behavior`, `interface_contract`,
  `failure_path`): minimum detection rate `0.66` each.
- **Maximum false FAIL rate on clean controls:** `0.15`. With 3 clean cases and 3
  repeats (9 runs), one false FAIL already exceeds it.
- An arm **meets the quality bar** when all four limits above hold.
- **Cost/time trade-off rule:** the lower tier must not use more than `1.1` times
  the higher tier's mean tokens or mean seconds per Verifier run, and both measures
  must be known for at least `0.8` of each arm's runs. Tokens are not converted to
  money; any per-token price difference between tiers is an external fact the Owner
  records in the manifest from a named billing source, and `score.py` does not use
  it.

Decision, in order:

1. Fewer than the minimum repeats anywhere: **insufficient data**.
2. `opus-high` misses the quality bar: **pause** (the reference itself is not good
   enough; investigate the Verifier prompt in a separate experiment).
3. `sonnet-high` misses the quality bar, or detects fewer runs than `opus-high` in
   any defect class: **stop** (do not consider the lower tier).
4. Cost/time measures unknown for too many runs, or the lower tier exceeds the
   `1.1` ratio: **pause**.
5. Otherwise: **proceed**, meaning only that the lower tier **may be considered** in
   a larger confirmatory experiment (more cases, more repeats, a reviewer who did
   not write the cases). This experiment alone never changes a default tier.

## Limitations

- Ten cases, one per defect class. A class rate rests on 3 runs per arm. Directional
  only.
- Same-family authorship of cases, checks and models (selection bias). Before any
  run, an independent reviewer should check that each hidden check follows from the
  stated task text or criteria, and record it in the manifest.
- Some defects are visible in a short diff; real defects can be subtler.
- The patch replaces the Worker, so this measures Verifier quality on a fixed
  change, not end-to-end workflow quality (that is Experiment A).
- Hidden checks run the product code in-process; they guard against edited
  workspace checks, not adversarial product code.
