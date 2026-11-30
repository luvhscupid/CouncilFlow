# CouncilFlow 2.0: first real end-to-end run (2026-11-30)

**Kind: real.** Real subagents were dispatched with real model and effort settings and edited real files. This is not a simulation. The target was a throwaway git copy of `demo/receipt`, made so the repo was not touched.

| Step | Role | How dispatched | Model / effort | Tokens | Time |
|---|---|---|---|---|---|
| 1 | Lead | main session | **Opus 5.5 (not the static Sonnet/medium; see gaps)** | n/a | n/a |
| 2 | Planner | `general-purpose` + `flow-planner.md` instructions (fallback: plugin agents not yet loaded) | Sonnet / high | 42,188 | 49 s |
| 3 | Router | `cf.py route "new cli option"` → `standard_feature`, floor Sonnet/high | deterministic | 0 | <1 s |
| 4 | Worker | `general-purpose` + `flow-worker.md` (fallback) | Sonnet / medium (below the floor, with `override_reason`) | 38,279 | 49 s |
| 5 | Verifier | **native `councilflow:flow-verifier`** (it loaded mid-run) | Sonnet / high (router tier) | 21,554 | 40 s |

**Result: PASS on attempt 1, all 4 criteria with evidence.** End-to-end: 245 s wall clock, 102,021 subagent tokens.

Evidence files are in this folder:

| File | Contents |
|---|---|
| `packet-a1.json` | the Worker packet |
| `report-a1.json` | the Worker report |
| `verdict-a1.json` | the Verifier verdict (condensed by the Lead from the Verifier's full JSON) |
| `route.json` | the router decision |
| `risks.json` | the Planner risks passed to the Verifier |
| `worker.diff` | the actual change |
| `runs.jsonl` | the run log |
| `metrics.json` | the computed metrics |

## Role behavior observed

- **Planner** stayed read-only (4 tool uses). It copied all four criteria verbatim, added a `check` to each, and flagged one real question (`--discount 0`) instead of deciding it. It also found a real hazard: an ambient 28-digit Decimal context would round large totals.
- **Lead** answered the question itself (print the line) and recorded the answer in `decisions`. It accepted the Planner's tier below the router floor with a written reason. `check-packet` rejected the same packet without that reason (negative control).
- **Worker** returned a report with no verdict, and was honest about what it had not checked ("Did not byte-diff no-flag output against HEAD").
- **Verifier** did not trust the report. It reran pytest, ran all 10 invalid values, and ran the byte-diff of HEAD against the working copy that the Worker skipped. It also checked the Planner's large-total risk (36-digit total, exact). It reported optional findings separately and never edited anything.
- **Lead spot-check:** pytest 16 passed, and the AC1 output was confirmed. `check-verdict` rejected a copy of the verdict with one criterion set to `unverified` (negative control).

## Not exercised in this run (be honest)

- **FAIL → fresh Worker retry → escalate.** Covered only by offline unit tests (`tests/test_flow_v2.py::VerdictTests`, `test_retry_cannot_change_criteria`). A live retry has not happened yet.
- **The Lead running on static Sonnet/medium.** The skill frontmatter sets it, but this run was driven by hand from an Opus session, not through `/councilflow:flow`.
- **Native Planner and Worker agents** (they ran through the fallback), **Headroom compression** (the context was small enough not to need it), **Codebase Memory** (the scratch repo is not indexed; Grep/Read fallback), **Ponytail** inside the Worker (the fallback Worker could invoke Skill, but whether it did was not captured).
- **Ambiguous requests and grilling, multi-file architecture tasks, cost in USD.** No data yet. One run is an anecdote, not a benchmark.
