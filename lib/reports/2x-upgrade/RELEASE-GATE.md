# CouncilFlow 2.x release gate

This report closes the 2.x upgrade plan (phases 0 to 9) task by task. Each row has one status: `done`,
`deferred`, `out of scope`, `not run` or `owner`, and the evidence behind it. Statuses follow Owner
decisions D-09 (Windows only), D-13 (breaking changes need a RELEASE.md note), D-14 (benchmarks
deferred) and D-15 (map only, no refactor) in [OWNER-DECISIONS.md](OWNER-DECISIONS.md). The baseline
before the upgrade is in [BASELINE-2026-12-10.md](BASELINE-2026-12-10.md). Run ids are the CouncilFlow
runs that did the work; the run log is local and ignored by git, so only the ids are cited. A run
`p6-p9-release` was abandoned (a misclassified pin) and replaced by `p6-p9-docs`.

## Task ledger

| ID | Task | Status | Evidence |
| --- | --- | --- | --- |
| P0-01 | Re-audit checkout | done | commit d8dc332 and reports/2x-upgrade/BASELINE-2026-12-10.md; run p0-v1-extraction escalated only on tool limits and the Verifier passed |
| P0-02 | Inventory v1 candidates | done | commit d8dc332 and reports/2x-upgrade/BASELINE-2026-12-10.md; run p0-v1-extraction escalated only on tool limits and the Verifier passed |
| P0-03 | Build dependency graph | done | commit d8dc332 and reports/2x-upgrade/BASELINE-2026-12-10.md; run p0-v1-extraction escalated only on tool limits and the Verifier passed |
| P0-04 | Identify needed legacy behavior | done | commit d8dc332 and reports/2x-upgrade/BASELINE-2026-12-10.md; run p0-v1-extraction escalated only on tool limits and the Verifier passed |
| P0-05 | Design native replacements | done | commit d8dc332 and reports/2x-upgrade/BASELINE-2026-12-10.md; run p0-v1-extraction escalated only on tool limits and the Verifier passed |
| P0-06 | Archive v1 | done | commit d8dc332 and reports/2x-upgrade/BASELINE-2026-12-10.md; run p0-v1-extraction escalated only on tool limits and the Verifier passed |
| P0-07 | Remove runtime dependency | done | commit d8dc332 and reports/2x-upgrade/BASELINE-2026-12-10.md; run p0-v1-extraction escalated only on tool limits and the Verifier passed |
| P0-08 | Remove install/release paths | done | commit d8dc332 and reports/2x-upgrade/BASELINE-2026-12-10.md; run p0-v1-extraction escalated only on tool limits and the Verifier passed |
| P0-09 | Remove v1-only maintenance | done | commit d8dc332 and reports/2x-upgrade/BASELINE-2026-12-10.md; run p0-v1-extraction escalated only on tool limits and the Verifier passed |
| P0-10 | Update docs/versioning | done | commit d8dc332 and reports/2x-upgrade/BASELINE-2026-12-10.md; run p0-v1-extraction escalated only on tool limits and the Verifier passed |
| P0-11 | Clean installation test | done | commit d8dc332 and reports/2x-upgrade/BASELINE-2026-12-10.md; run p0-v1-extraction escalated only on tool limits and the Verifier passed |
| P0-12 | Phase 0 review | owner | Owner acceptance of the standalone 2.x product; not recorded by the workflow |
| P1-01 | Threat model | done | docs/technical/trust-model.md Threat register T-01 to T-10; commit 87f9add, runs p1-p3-trust-audit (escalated after 3 attempts on wording) and p1-p3-trust-fixes (verified) |
| P1-02 | Role independence contract | done | docs/technical/trust-model.md Nonce and independence (structural independence only); commit 87f9add, runs p1-p3-trust-audit (escalated after 3 attempts on wording) and p1-p3-trust-fixes (verified) |
| P1-03 | Nonce audit | done | docs/technical/trust-model.md Nonce and independence (generation, delivery, checks, replay); tests/test_flow_verdict_integrity.py; commit 87f9add, runs p1-p3-trust-audit (escalated after 3 attempts on wording) and p1-p3-trust-fixes (verified) |
| P1-04 | Evidence trust boundary | done | docs/technical/trust-model.md Evidence classes (agent-asserted, workflow-recorded, host-observed, independently validated); commit 87f9add, runs p1-p3-trust-audit (escalated after 3 attempts on wording) and p1-p3-trust-fixes (verified) |
| P1-05 | Workflow/host security boundary | done | docs/technical/trust-model.md Scope and rules (D-10 to D-12) and threat T-10; commit 87f9add, runs p1-p3-trust-audit (escalated after 3 attempts on wording) and p1-p3-trust-fixes (verified) |
| P1-06 | Claude Code permissions review | not run | No live Claude Code permission or host behavior was tested; the page states the host assumptions only (D-11 debug-file evidence) |
| P1-07 | Verifier guarantee | done | docs/technical/trust-model.md Completion contract, twelve conditions; commit 87f9add, runs p1-p3-trust-audit (escalated after 3 attempts on wording) and p1-p3-trust-fixes (verified) |
| P1-08 | Trust adversarial suite | done | tests/test_flow_completion_contract.py plus existing negative tests; commit 87f9add, runs p1-p3-trust-audit (escalated after 3 attempts on wording) and p1-p3-trust-fixes (verified) |
| P2-01 | Criteria lifecycle audit | done | docs/technical/trust-model.md Completion contract conditions 1 and 8 (pinned criteria, criteria hash); commit 87f9add, runs p1-p3-trust-audit (escalated after 3 attempts on wording) and p1-p3-trust-fixes (verified) |
| P2-02 | Command check audit | done | docs/technical/trust-model.md condition 5 and docs/technical/execution-model.md Process inventory; commit 87f9add, runs p1-p3-trust-audit (escalated after 3 attempts on wording) and p1-p3-trust-fixes (verified) |
| P2-03 | Mutation audit | done | docs/technical/trust-model.md condition 6; tests/test_flow_mutation_gate.py and tests/test_flow_mutation_rule.py; commit 87f9add, runs p1-p3-trust-audit (escalated after 3 attempts on wording) and p1-p3-trust-fixes (verified) |
| P2-04 | Regression guard audit | done | docs/technical/trust-model.md condition 6 (regression guard needs a reason; unavailable check blocks a pass without guards); commit 87f9add, runs p1-p3-trust-audit (escalated after 3 attempts on wording) and p1-p3-trust-fixes (verified) |
| P2-05 | Verdict schema audit | done | docs/technical/trust-model.md conditions 8 and 9; tests/test_flow_verdict_integrity.py; commit 87f9add, runs p1-p3-trust-audit (escalated after 3 attempts on wording) and p1-p3-trust-fixes (verified) |
| P2-06 | Dispatch correlation | done | docs/technical/trust-model.md conditions 7 and 8 and Nonce and independence; tests/test_flow_completion_contract.py; commit 87f9add, runs p1-p3-trust-audit (escalated after 3 attempts on wording) and p1-p3-trust-fixes (verified) |
| P2-07 | Retry/stale evidence | done | docs/technical/trust-model.md condition 11 (superseded nonce, earlier attempt evidence); commit 87f9add, runs p1-p3-trust-audit (escalated after 3 attempts on wording) and p1-p3-trust-fixes (verified) |
| P2-08 | Completion bypass audit | done | docs/technical/trust-model.md Completion contract; conditions 1 to 11 are code-enforced and tested, condition 12 (final report disclosure) is a documented limitation F-9; commit 87f9add, runs p1-p3-trust-audit (escalated after 3 attempts on wording) and p1-p3-trust-fixes (verified) |
| P2-09 | Evidence provenance design | done | docs/technical/trust-model.md Evidence classes; commit 87f9add, runs p1-p3-trust-audit (escalated after 3 attempts on wording) and p1-p3-trust-fixes (verified) |
| P2-10 | Completion adversarial suite | done | tests/test_flow_completion_contract.py (missing, corrupt, replay and cross-task cases); commit 87f9add, runs p1-p3-trust-audit (escalated after 3 attempts on wording) and p1-p3-trust-fixes (verified) |
| P3-01 | Capability inventory | done | docs/technical/trust-model.md Capability lifecycle and plugins/councilflow/skills/flow/capabilities.json; commit 87f9add, runs p1-p3-trust-audit (escalated after 3 attempts on wording) and p1-p3-trust-fixes (verified) |
| P3-02 | Lifecycle semantics | done | docs/technical/trust-model.md Capability lifecycle maps the plan states to CONFIGURED, PRELOADED, OBSERVED and APPLIED; VALIDATED is documented as not implemented (F-7); commit 87f9add, runs p1-p3-trust-audit (escalated after 3 attempts on wording) and p1-p3-trust-fixes (verified) |
| P3-03 | Resolution integrity | done | docs/technical/trust-model.md condition 10; tests/test_flow_capabilities.py and tests/test_flow_capability_evidence.py; commit 87f9add, runs p1-p3-trust-audit (escalated after 3 attempts on wording) and p1-p3-trust-fixes (verified) |
| P3-04 | Host loading evidence | not run | docs/technical/trust-model.md Capability lifecycle describes the debug-file evidence design (D-11), but no live Claude Code loading of a skill was observed in this work |
| P3-05 | Application evidence | done | docs/technical/trust-model.md Capability lifecycle (APPLIED is a Verifier verdict entry, D-12); commit 87f9add, runs p1-p3-trust-audit (escalated after 3 attempts on wording) and p1-p3-trust-fixes (verified) |
| P3-06 | Mandatory failure behavior | done | docs/technical/trust-model.md condition 10 (a mandatory capability that is not resolved and preloaded blocks); commit 87f9add, runs p1-p3-trust-audit (escalated after 3 attempts on wording) and p1-p3-trust-fixes (verified) |
| P3-07 | Capability report validation | done | cf.py capability-report and check_independent_verdict() check claims against evidence; tests/test_flow_capability_evidence.py; commit 87f9add, runs p1-p3-trust-audit (escalated after 3 attempts on wording) and p1-p3-trust-fixes (verified) |
| P3-08 | Capability negative tests | done | tests/test_flow_capability_evidence.py (configured but not applied is told apart from applied); commit 87f9add, runs p1-p3-trust-audit (escalated after 3 attempts on wording) and p1-p3-trust-fixes (verified) |
| P4-01 | Subprocess inventory | done | docs/technical/execution-model.md Process inventory; commit fbd5e9f, run p4-p5-execution (verified) |
| P4-02 | Shell/input audit | done | docs/technical/execution-model.md Process inventory (command source, trust, shell columns) and trust-model threat T-07; commit fbd5e9f, run p4-p5-execution (verified) |
| P4-03 | Timeout audit | done | per-criterion pinned timeout (cf.py CRITERION_KEYS, default 120 s); tests/test_flow_exec_safety.py; commit fbd5e9f, run p4-p5-execution (verified) |
| P4-04 | Descendant cleanup | done | ordinary child trees are killed on timeout (tested in tests/test_flow_exec_safety.py); detached descendants can survive and are a documented limitation, trust-model F-8; commit fbd5e9f, run p4-p5-execution (verified) |
| P4-05 | CWD/environment audit | done | docs/technical/execution-model.md Process inventory (working directory and environment columns); tests/test_flow_exec_safety.py; commit fbd5e9f, run p4-p5-execution (verified) |
| P4-06 | Workspace isolation | done | tests/test_flow_mutation_isolation.py (mutation runs on a copy) and tests/test_flow_exec_safety.py (the real tree stays byte-identical); commit fbd5e9f, run p4-p5-execution (verified) |
| P4-07 | Mutation workspace | done | tests/test_flow_mutation_isolation.py; commit fbd5e9f, run p4-p5-execution (verified) |
| P4-08 | Process lifecycle suite | done | tests/test_flow_exec_safety.py lifecycle tests; docs/technical/execution-model.md Failure scenarios; commit fbd5e9f, run p4-p5-execution (verified) |
| P5-01 | Interrupted states | deferred | docs/technical/execution-model.md Run states: Interrupted is not implemented as a state or event; after a crash cf.py next derives the action from the files; commit fbd5e9f, run p4-p5-execution (verified) |
| P5-02 | Crash recovery | done | docs/technical/execution-model.md Failure scenarios (crash during dispatch, evidence write and finalization); end verified re-derives completion from the run directory; commit fbd5e9f, run p4-p5-execution (verified) |
| P5-03 | Concurrency audit | done | docs/technical/execution-model.md Failure scenarios (concurrent run creation and writes) and trust-model F-3; the hazards are enumerated, not fixed; commit fbd5e9f, run p4-p5-execution (verified) |
| P5-04 | Locks/ownership | deferred | No lock files exist; exclusivity comes from exclusive-create per-attempt files and runs.jsonl appends are unlocked (trust-model F-3, docs/technical/execution-model.md Concurrent writes); commit fbd5e9f, run p4-p5-execution (verified) |
| P5-05 | Path/symlink audit | deferred | Symlink escape tests exist (tests/test_flow_integrity.py and tests/test_flow_mutation_isolation.py, skipped without symlink privilege), but no filesystem threat report was written |
| P5-06 | Cleanup recovery | deferred | The real tree is left unchanged after mutation (tests/test_flow_exec_safety.py), but no orphan-cleanup recovery procedure was written or tested |
| P5-07 | Corrupt state tests | done | docs/technical/execution-model.md Failure scenarios (partial report, corrupted state report fix_invalid); tests/test_flow_v2.py; commit fbd5e9f, run p4-p5-execution (verified) |
| P5-08 | Retry after interruption | done | docs/technical/execution-model.md Failure scenarios (restart after interruption recomputes the action from files); tests/test_flow_v2.py; commit fbd5e9f, run p4-p5-execution (verified) |
| P6-01 | Support matrix decision | done | Owner decision D-09 in reports/2x-upgrade/OWNER-DECISIONS.md: Windows only |
| P6-02 | Windows suite | done | Local Windows full suite 476 tests OK with skipped=6 at fbd5e9f; the windows-latest job windows-checkout-and-release passed on PR 39 (Actions run 48589623881) |
| P6-03 | Linux suite | out of scope | Owner decision D-09: Linux is not supported |
| P6-04 | macOS suite | out of scope | Owner decision D-09: macOS is not supported |
| P6-05 | Process parity | out of scope | Cross-platform process parity; Windows only (D-09) |
| P6-06 | Filesystem parity | out of scope | Cross-platform filesystem parity; Windows only (D-09) |
| P6-07 | Install parity | done | docs/technical/support.md Install; tests/test_claude_plugin.py copies the plugin to a cache-style directory and runs cf.py; Windows only |
| P6-08 | Archive validation | done | python reports/2x-upgrade/checks/r3_build.py (two builds identical, equal to the committed zip and sidecar, no v1 entries) |
| P7-01 | Responsibility map | done | docs/technical/responsibility-map.md (Modules, Generated outputs, Schema duplication) |
| P7-02 | Schema duplication audit | done | docs/technical/responsibility-map.md (Modules, Generated outputs, Schema duplication) |
| P7-03 | Generated-source map | done | docs/technical/responsibility-map.md (Modules, Generated outputs, Schema duplication) |
| P7-04 | Module boundaries | out of scope | Owner decision D-15: map responsibilities only, no refactor |
| P7-05 | Incremental extraction | out of scope | Owner decision D-15: map responsibilities only, no refactor |
| P7-06 | Behavior equivalence | out of scope | Owner decision D-15: map responsibilities only, no refactor |
| P7-07 | Obsolete path removal | out of scope | Owner decision D-15: map responsibilities only, no refactor |
| P8-01 | Benchmark task set | deferred | Owner decision D-14: controlled benchmarks cost money and are deferred; experiments/direct-vs-councilflow exists but no run was made |
| P8-02 | Quality rubric | deferred | Owner decision D-14: controlled benchmarks cost money and are deferred; experiments/direct-vs-councilflow exists but no run was made |
| P8-03 | Direct baseline | deferred | Owner decision D-14: controlled benchmarks cost money and are deferred; experiments/direct-vs-councilflow exists but no run was made |
| P8-04 | CouncilFlow runs | deferred | Owner decision D-14: controlled benchmarks cost money and are deferred; experiments/direct-vs-councilflow exists but no run was made |
| P8-05 | Cost/token analysis | deferred | Owner decision D-14: controlled benchmarks cost money and are deferred; experiments/direct-vs-councilflow exists but no run was made |
| P8-06 | Latency/retry analysis | deferred | Owner decision D-14: controlled benchmarks cost money and are deferred; experiments/direct-vs-councilflow exists but no run was made |
| P8-07 | Verification accuracy | deferred | Owner decision D-14: controlled benchmarks cost money and are deferred; experiments/direct-vs-councilflow exists but no run was made |
| P8-08 | Publish benchmark | deferred | Owner decision D-14: controlled benchmarks cost money and are deferred; experiments/direct-vs-councilflow exists but no run was made |
| P9-01 | Docs audit | done | python reports/2x-upgrade/checks/r1_docs.py; four v1-only pages removed and listed in archive/v1/README.md; historical folders docs/CouncilFlow-Full-Plan, docs/development-runs, docs/superpowers, docs/plans, docs/multi-agent-evolution-plan-*, docs/gate3, docs/decisions and docs/research are not active docs and were left unchanged; site/*.html v1 links repointed to tag v1-final afterwards |
| P9-02 | Version audit | done | version 2.2.0 in plugins/councilflow/.claude-plugin/plugin.json, RELEASE.md and docs/technical/support.md; python reports/2x-upgrade/checks/r2_support.py |
| P9-03 | Install docs | done | docs/technical/support.md Install (--plugin-dir from the checkout or the extracted dist zip; no marketplace file exists) |
| P9-04 | Package contents | done | python reports/2x-upgrade/checks/r3_build.py (the archive has no skills/run, council- or council-flow entries) |
| P9-05 | Reproducible build | done | python reports/2x-upgrade/checks/r3_build.py (two builds are byte-identical) |
| P9-06 | Release CI | done | windows-checkout-and-release passed on PR 39 (Actions run 48589623881) before the merge commit aa396c1 |
| P9-07 | Upgrade test | not run | The upgrade steps are documented in RELEASE.md and docs/technical/support.md, but no upgrade from an earlier 2.x install was run |
| P9-08 | Limitations/support docs | done | docs/technical/support.md Limitations; no efficiency or cost claims |
| P9-09 | Final release gate | done | Owner signed off on 2026-12-10 after PR 39 and PR 40 merged with Windows CI passing; no version bump was requested, so the version stays 2.2.0 |

## Open items

Not done, or not proven:

- Remote CI (windows-checkout-and-release) passed on PR 39 only; Linux and macOS are not run (D-09).
- No upgrade from an earlier 2.x install was exercised (P9-07).
- Real Claude Code host behavior was not tested (P1-06, P3-04).
- Deferred limitations: no explicit Interrupted status (P5-01), no locking on `runs.jsonl` (P5-04, trust-model F-3), no
  filesystem threat report (P5-05), no orphan-cleanup recovery (P5-06), detached descendants can survive a timeout (F-8).
- Benchmarks are deferred (P8-01 to P8-08, D-14), so the release makes no efficiency, cost or quality claims.
- `site/index.html` and `site/explainer.html` linked removed v1 pages and `.agents` paths; those links now point to the same files at tag v1-final on GitHub.
- The Owner signed off on 2026-12-10 (P9-09). No version bump was requested; the version stays 2.2.0.
