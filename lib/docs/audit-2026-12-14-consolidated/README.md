# CouncilFlow consolidated audit and remediation — 2026-12-14

Cross-audit validation of the Gemini and DeepSeek audits against `main @ 744e8b7`, with independent findings and
executable remediation specs. **No product code was changed**; this folder is documentation plus evidence.

Start with `00-CONSOLIDATED-EXECUTIVE-SUMMARY.md`. To fix things, read `HOW-TO-EXECUTE.md`.

## Manifest

| File | Purpose |
|---|---|
| `00-CONSOLIDATED-EXECUTIVE-SUMMARY.md` | Bottom line, counts, top issues, order |
| `01-SOURCE-AUDIT-PROVENANCE.md` | Who audited what commit, hashes, environment |
| `02-CROSS-AUDIT-COMPARISON.md` | Grouping A–G, severity comparison, contradiction resolution |
| `03-VALIDATED-FINDINGS.md` | CF-C01…C16 with evidence, root cause, severity; CF-H01…H03 |
| `04-REJECTED-AND-UNVERIFIED-FINDINGS.md` | False positive, re-scoped and unverified items |
| `05-INDEPENDENTLY-DISCOVERED-FINDINGS.md` | Findings both auditors missed |
| `06-ARCHITECTURE-ASSESSMENT.md` | What holds, where defects cluster |
| `07-REMEDIATION-ROADMAP.md` | Stages, order, dependencies |
| `08-DETAILED-IMPLEMENTATION-SPECIFICATIONS.md` | TASK-01…16: files, changes, edge cases, tests, acceptance |
| `09-TESTING-AND-ACCEPTANCE-CRITERIA.md` | Baseline, reproduction suite, per-task acceptance, release gate |
| `10-UNRESOLVED-QUESTIONS-AND-RISKS.md` | Owner decisions D1–D5, open risks, limits |
| `11-FINDINGS-TRACEABILITY.md` | Original ID → consolidated ID → evidence → task |
| `12-IMPLEMENTATION-EXECUTION-GUIDE.md` | Process for a coding agent |
| `HOW-TO-EXECUTE.md` | Copy-paste agent prompt and checkpoints |
| `evidence/test_repro.py` | 21 reproduction tests (pass = defect present) |
| `evidence/repro-run.log` | Output of the reproduction run on `744e8b7` |
| `evidence/baseline-tests.log` | 211-test baseline output |
| `evidence/manual-checks.log` | Commands and output for checks outside the test file |
| `evidence/SHA256SUMS` | Hashes of every file in this folder |

Source audit inputs (Gemini ZIP, DeepSeek text) are not committed; their SHA-256 hashes are in `01`.
