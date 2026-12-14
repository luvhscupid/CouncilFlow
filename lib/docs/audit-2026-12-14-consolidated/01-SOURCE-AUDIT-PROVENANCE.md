# 01 — Source Audit Provenance

## Validator

| Field | Value |
|---|---|
| Model ID | `claude-opus-5-5` |
| From | Claude |
| Role | Independent Cross-Audit Validator |
| Date | 2026-12-14 (Asia/Jakarta) |
| Repository | `https://github.com/luvhscupid/CouncilFlow` |
| Validated commit | `main @ 744e8b7ad14d0bb04e92fc571d52a9ef61f04e4a` ("Merge pull request #54 from luvhscupid/archive-site"), clean tree |
| Environment | Linux (cloud workspace), Python 3.13.18, git 2.43.0 |

## Source audits

| Source | Model ID | Received as | SHA-256 of what was received | Commit audited | Executed tests? | Processed |
|---|---|---|---|---|---|---|
| Gemini | UNKNOWN (not stated in package) | ZIP `CouncilFlow-Independent-Audit.zip`, 40 395 bytes, 16 files | `cf2b86d953b840d99486689eb9e660f4341a9d2eb1582a03b3783df63e66b302` | `744e8b7ad14d…` (same as validated) | Yes: 211 tests + 12 adversarial scenarios, Linux, Python 3.11.2 | Yes |
| DeepSeek | UNKNOWN (not stated) | Plain text (could not produce a ZIP) | `20118e7607dcc4859ea322727e58334e3860eb3251d29a8e38316c0a3b4d976d` (text file as received) | `c39bc6dfb1640080efcd7f3326c4b8e171dac2b3` ("OD-2 cutover (moves only)"), **7 commits behind** | No: static only, stated by the auditor | Yes |
| Grok | UNKNOWN | Not received (Owner could not retrieve the ZIP) | — | — | — | **No** |

The original Gemini ZIP and DeepSeek text are not committed to the repository (they are third-party outputs; size is
small but licensing is unknown). They are preserved outside the repo with the hashes above. To re-verify a copy:
`sha256sum <file>` and compare.

## Gemini package inventory

`audit-deliverables/README.md`, `manifest.md`, `docs/00-AUDIT-SUMMARY.md` … `docs/10-FINDINGS-TRACEABILITY.md`
(11 docs), `evidence/repository-baseline.md`, `evidence/reproduction-records.md`, `evidence/test-results.md`.
Complete relative to its own manifest. No raw logs or test scripts — reproduction records are prose with commands.

## DeepSeek inventory

One text document: baseline, 5 findings (CF-AUDIT-001…005), architecture table, roadmap, condensed specs (T1–T3).
Missing: ZIP, test execution, evidence files. Line numbers and several code snippets are approximate ("simplified",
"approximate" in its own text); e.g. it cites packet `writes` handling at `artifacts.py:41-42`, actually `:69-70`.

## Commit drift between audits

`c39bc6d` → `744e8b7` adds: OD-2 path cutover (f77035a), M8 `cf runs` (2fc0c51), Lead re-dispatch on rejected JSON
(5eb5255), M6–M8 report and version `3.1.0.dev0` (0507681), leftover cleanup (0d59ab2), website archive (4e8247c).
None of these change the code paths of DeepSeek's five findings, so each was re-evaluated on `744e8b7` directly; no
DeepSeek finding is "resolved since".

## Provenance per finding

See `11-FINDINGS-TRACEABILITY.md` (every original ID → consolidated ID → evidence → task).
