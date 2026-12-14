# 11 — Findings Traceability

| Original ID | Auditor | Commit audited | Consolidated ID | Validation | Evidence (in `evidence/`) | Task |
|---|---|---|---|---|---|---|
| CF-AUDIT-001 | Gemini | 744e8b7 | CF-C01 | CONFIRMED | `R_G001_VerifierSkillsNotEnforced` | TASK-01 |
| CF-AUDIT-002 | Gemini | 744e8b7 | CF-C03 | CONFIRMED (re-scoped) | `R_G002_SymlinkRetarget`, `R_G002b` | TASK-04 |
| CF-AUDIT-003 | Gemini | 744e8b7 | CF-C05 | CONFIRMED (severity ↓) | `R_G003_PacketIgnoresMcp` | TASK-06 |
| CF-AUDIT-004 | Gemini | 744e8b7 | CF-C04 | CONFIRMED (severity ↓) | `R_G004_StrictPinsSkipConditional` | TASK-05 |
| CF-AUDIT-005 | Gemini | 744e8b7 | CF-C08 | CONFIRMED (+partial write) | `R_G005_DoctorPluginLayout`, `manual-checks.log` | TASK-08 |
| CF-AUDIT-006 | Gemini | 744e8b7 | CF-C07 | CONFIRMED | `R_G006_IgnoredDirSensitive` | TASK-07 |
| CF-AUDIT-007 | Gemini | 744e8b7 | CF-C06 | CONFIRMED | `R_G007_DotWrites` | TASK-02 |
| CF-AUDIT-008 | Gemini | 744e8b7 | CF-C13 | CONFIRMED (re-scoped) | `R_G008_TrashSkipsRecover` | TASK-13 |
| CF-AUDIT-009 | Gemini | 744e8b7 | CF-C12 | CONFIRMED (severity ↓) | `R_G009_OverrideKind` | TASK-12 |
| CF-AUDIT-010 | Gemini | 744e8b7 | CF-C09 | CONFIRMED | `R_G010_UnhandledExceptions` | TASK-09 |
| CF-AUDIT-011 | Gemini | 744e8b7 | CF-C10 | CONFIRMED | `R_G011_Slices` | TASK-10 |
| CF-AUDIT-012 | Gemini | 744e8b7 | CF-C14 | CONFIRMED | `R_G012_McpPrefix` | TASK-14 |
| CF-AUDIT-013 | Gemini | 744e8b7 | CF-C16 (+CF-C11) | CONFIRMED | `manual-checks.log` | TASK-16, TASK-11 |
| CF-AUDIT-014 | Gemini | 744e8b7 | CF-C15 | CONFIRMED (worse) | `R_G014_RunNumbering`, `manual-checks.log` | TASK-15 |
| CF-AUDIT-001 | DeepSeek | c39bc6d | CF-C06 (merged) | CONFIRMED behaviour, framing rejected | `R_DS001_DirectoryWrites` | TASK-02 |
| CF-AUDIT-002 | DeepSeek | c39bc6d | CF-H01 | Design choice | code read `cli.py:100`, `gates.py` meaningfulness | — (D3) |
| CF-AUDIT-003 | DeepSeek | c39bc6d | CF-H03 | POTENTIAL | `snapshot.py:1` docstring | — (investigate) |
| CF-AUDIT-004 | DeepSeek | c39bc6d | CF-H02 (+CF-C02) | Capability / part CONFIRMED | `R_IND001` | TASK-03 (existence part) |
| CF-AUDIT-005 | DeepSeek | c39bc6d | — | FALSE POSITIVE | `R_DS005_FabricatedCheck`, `R_DS005b_TamperedRealCheck` | none |
| — | Validator | 744e8b7 | CF-C02 | CONFIRMED | `R_IND001_DotSatisfiesEvidence` | TASK-02, TASK-03 |
| — | Validator | 744e8b7 | CF-C11 | CONFIRMED | `manual-checks.log` (grep) | TASK-11 |
| — | Validator | 744e8b7 | CF-C16 (AGENTS.md) | CONFIRMED | `lib/docs/AGENTS.md` | TASK-16 |
| (all) | Grok | — | — | not received | — | — |

## Totals

- Original findings received: 19 (Gemini 14, DeepSeek 5). Unique after merging duplicates: 18.
- Consolidated defects: 16 (CF-C01…C16), of which 3 High, 8 Medium, 5 Low.
- Confirmed by execution or direct inspection: 16 defects (C01–C16).
- Rejected as false positive: 1 (DeepSeek 005).
- Reclassified as design choice / capability: 2 (CF-H01, CF-H02).
- Unresolved / potential: 1 (CF-H03), plus Owner decisions D1–D5.
- Discovered independently: 1 new defect (C02), 1 elevated (C11), 3 extensions (C08 partial write, C15 hang, AGENTS.md).
