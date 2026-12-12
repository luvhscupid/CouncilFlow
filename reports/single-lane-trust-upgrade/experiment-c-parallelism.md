# Experiment C: parallelism eligibility observation

Status: observation of recorded task data only. No parallelism was implemented,
no model was called, nothing was run. Prepared 2026-12-12 for Step 6
(`bundle/docs/08-STEP-6-MEASUREMENT.md`).

## Predeclared decision rule

From the Step 6 document, unchanged. Parallelism may be reconsidered only when:

1. Real tasks frequently contain at least two substantial independent units.
2. Planner can state exact reads, writes, interfaces, shared resources, and integration order.
3. Deterministic checks can veto known conflicts.
4. Each Worker can run in an isolated worktree from a pinned commit.
5. Integration is sequential and final verification checks the entire integrated diff.
6. Measured time or cost improves without increased failed verification or unacceptable rework.

A future two-Worker experiment may be proposed only if a meaningful portion of real
tasks are substantial and separable, with no shared contract changes, and the
experiment can isolate concurrency's effect.

Operational threshold used here for "meaningful portion" and "frequently": at least
**30%** of classified tasks are both splittable into two substantial pieces and
free of a shared contract change, with distinct write sets. Below that, the
recommendation is pause or stop, not proceed.

Disclosure: this threshold was written by the agent that prepared this report,
**after** it had read the task records. It is not a blind pre-registration. The
Owner may replace it; the table below lets the count be redone under any threshold.

## Dataset and method

- Source: `.councilflow/v2/` read-only (packet `files` lists and objectives,
  `<id>.criteria.json`, report `changed_files`, `runs.jsonl` start, dispatch,
  verdict and end events). 22 task ids appear in `runs.jsonl`, all from one
  repository (this one), 2026-11-30 to 2026-12-10.
- Excluded: `p6-p9-release` (abandoned after 15.5 s, no packet). 21 tasks classified.
- Sequential duration: the `end` event's `seconds`. `english-learn` has two end
  events (3249.7 and 3254.2); the later one is used. `site-teach` has no end event:
  UNKNOWN.
- Worker seconds: sum of `dispatch` events with role `worker`. Values `0` and `1`
  are logging placeholders, not measurements, and are UNKNOWN.
- Estimated parallel critical path: for a task with no viable split it is the
  sequential duration (nothing to parallelize). For a splittable task it is bounded
  below by `sequential - worker_seconds / 2` (the most a perfect even split of the
  Worker time could save); integration and extra verification time are UNKNOWN and
  would add to it. Where Worker seconds are UNKNOWN, the estimate is UNKNOWN.
- Classification is the preparer's judgment from file lists, objectives and
  criteria. "Substantial" means each piece would plausibly need its own Worker
  attempt of comparable size. No hidden information was used.

## Table

Abbreviations: Y yes, N no, P partly, U UNKNOWN. "dist" is the generated plugin zip
and its `.sha256`, rebuilt from all plugin sources (a shared generated output).

| Task | Outcome | Two substantial pieces? | Distinct write sets? | Known reads / interfaces? | Shared contract change? | Shared test resource? | Integration burden | Sequential s | Worker s | Est. parallel critical path s |
|---|---|---|---|---|---|---|---|---|---|---|
| cf-2-1 | verified | P: cf.py commands vs SKILL.md rewrite | Y, except dist | P | Y: SKILL.md describes the new cf.py commands | Y: tests/test_flow_v2.py | medium (dist, doc must match commands) | 734.7 | 334 | n/a (contract change) |
| cf-2-2-gate | verified | N (3 files, small) | n/a | Y | Y: SKILL.md gate uses `cf.py check` | Y | n/a | 424.9 | 198.9 | 424.9 |
| cfdash-tui | verified (2 attempts) | N: one new module plus its test | n/a | Y | N | N | n/a | 1266 | 627 | 1266 |
| deepdive | verified | N: one static page (html/css/js coupled by ids and classes) | n/a | Y | N | N | n/a | 390.7 | 124 | 390.7 |
| english-learn | verified | P: engine/profile logic vs UI | Y | P | Y: UI consumes the new engine API defined in the same task | Y: one package.json / test config | high | 3254.2 | 724 | n/a (contract change) |
| explainer | verified | N: one page | n/a | Y | N | N | n/a | 2274.3 | U | 2274.3 |
| p0-v1-extraction | escalated | P: code/test/CI removal vs active-doc rewrite | Y, except dist | Y (v1 contents fixed at tag `v1-final`) | N (removal; docs describe a known end state) | Y: full suite (C2) and release checks span both | medium | 3317.3 | 982 (one more dispatch U) | >= 2826.3 + integration U |
| p1-p3-trust-audit | escalated (3 FAIL) | N: tests derive from the audit findings (sequential dependence) | n/a | P | Y | Y | n/a | 4351.0 | >= 1890 (attempt 3 U) | 4351.0 |
| p1-p3-trust-fixes | verified | N (1 file) | n/a | Y | N | N | n/a | 581.2 | U | 581.2 |
| p4-p5-execution | verified | P: timeout code vs execution-model doc | Y, except dist, RELEASE.md, trust-model row | Y (timeout contract pinned in packet) | Y: new criterion `timeout` field documented by the doc piece | Y: tests/test_journal.py, full suite | medium | 1181.6 | U | n/a (contract change) |
| p6-p9-docs | verified | P: docs/technical new docs vs plugin agent/template edits | Y, except dist, RELEASE.md | Y | N (timeout key already defined) | Y: r1_docs.py audits both pieces' files; RELEASE-GATE.md summarizes all | medium | 927.6 | U | U |
| phase2-cf-brief | verified | N: one new skill plus test and mentions | n/a | Y | N | N | n/a | 871.9 | 258 | 871.9 |
| site-experience | verified | N: one page | n/a | Y | N | N | n/a | 3372.2 | 1502 | 3372.2 |
| site-redesign | verified | N: one site rebuild | n/a | Y | N | N | n/a | 416.5 | U | 416.5 |
| site-teach | no end event (attempt 1 FAIL) | P: learn.ts module vs UI components | Y | P | Y: UI consumes the new learn.ts API | Y: site/web test config | high | U | U | U |
| t1-exec-mutation | verified | N: both parts in cf.py | N (same file) | Y | N | Y | n/a | 1350.7 | U | 1350.7 |
| t2-verdict-integrity | escalated | N: cf.py core plus generated agents | N (cf.py; agents generated from templates) | Y | Y | Y | n/a | 1370.9 | U | 1370.9 |
| t3-capability-evidence | verified | N | N (cf.py, cfcaps.py shared) | Y | Y: evidence states shared by code, templates, agents | Y | n/a | 1960.5 | U | 1960.5 |
| t4-eval-protocol | verified | P: fixture/checks/tasks vs scorer/tests | Y | P | Y: tasks.json shape and ids created in-task and read by the scorer | Y: one test file covers both | medium | 1179.4 | U | n/a (contract change) |
| t5-release-and-gates | verified | P: cf.py bundle-requirements fix vs RELEASE.md/plugin.json contract | Y, except dist and SKILL.md | Y | N | Y: C4 runs every tests/test_flow_*.py; dist built from both | medium | 1416.3 | U | U |
| t6-mutation-gate-restore | verified | N: gate change plus the docs and template describing it | n/a | Y | Y | Y | n/a | 1152.2 | 455 | 1152.2 |

## Counts

- Classified: 21. Not splittable into two substantial pieces: 13.
- Splittable but with a shared contract change: 5 (cf-2-1, english-learn,
  p4-p5-execution, site-teach, t4-eval-protocol).
- Splittable, distinct write sets apart from shared generated outputs, no shared
  contract change: **3 of 21 (14%)**: p0-v1-extraction, p6-p9-docs,
  t5-release-and-gates. All three still share a generated output (dist) and a
  cross-cutting test or checker, so integration and final verification must be
  sequential anyway.
- Worker share of task time, where Worker seconds are known (10 tasks): from 22%
  (english-learn) to 50% (cfdash-tui). So even a perfect two-way split of Worker
  time could cut at most about 11% to 25% of a run, before integration costs. For
  the 3 candidate tasks, Worker seconds are known only for p0-v1-extraction
  (982 of 3317.3 s, a bound of about 15%).

## Recommendation: pause

Pause, not proceed: 14% is below the 30% threshold. Rule 1 ("real tasks frequently
contain at least two substantial independent units") is not met. Rule 6 cannot be
judged: Worker time is UNKNOWN for 11 of 21 tasks, and where known it is a minority
of the task duration, so the time Lead, Planner and Verifier spend sets most of the
critical path. Not stop: the sample is small (21 tasks, one repository, one
author, 11 days), the classification is one preparer's judgment, and Step 1
telemetry should make Worker time measurable.

No two-Worker experiment is proposed. Nothing here authorizes a Worker Fleet or any
implementation.

## What would reverse this

- A larger set of real tasks (for example the next 20 or more, ideally from more
  than one repository) in which at least 30% are splittable into two substantial
  pieces with distinct write sets and no shared contract change, classified by
  someone other than the preparer.
- Reliable per-dispatch Worker seconds (no `0` or `1` placeholders) showing the
  Worker phase is the majority of task time on those splittable tasks, so a split
  could plausibly shorten the critical path after integration.
- Evidence that the Planner can state exact reads, writes, interfaces, shared
  resources and integration order for such tasks, and that deterministic checks can
  veto write-set overlap (rules 2 and 3).
- Evidence in the other direction (toward stop): if, with clean telemetry, the
  Worker share stays below about a third of task time, or the share of splittable
  tasks stays near the current 14%, the expected gain does not justify the
  integration and verification cost.

## Limitations

- Same repository, same Owner, mostly CouncilFlow self-development; not
  representative of other codebases.
- Classification is qualitative and done by one agent from packet files, not from
  diffs. Write sets are taken from report `changed_files`; several reports list
  absolute or annotated paths, read as their plain file names.
- `runs.jsonl` placeholder values (`0`, `1`) make Worker and Verifier durations
  UNKNOWN for many tasks; tokens were not used for any estimate.
