# 10 — Unresolved Questions and Risks

## Owner decisions needed

| # | Question | Options | Default if no answer |
|---|---|---|---|
| D1 | `lead_answer` (CF-C11) | A: implement `cf note --kind lead_answer`; B: retract the claim in docs | Do nothing; TASK-11 stays blocked |
| D2 | Directory entries in `writes` (CF-C06) | Refuse (validator's recommendation) or expand to files | Refuse |
| D3 | Mutation probe (CF-H01) | Keep opt-in + add warning; or default on in `standard` | Keep opt-in, add warning only if Owner approves |
| D4 | Evidence relevance schema (CF-H02) | Design a structured `evidence_refs` kind; or keep existence-only | Keep existence-only (after TASK-03 fix) |
| D5 | Grok audit | Re-run consolidation if the Grok ZIP becomes available | This package stands without it |

## Unresolved technical questions

- **Windows case-insensitivity (CF-H03):** no one has executed this. Risk direction is probably fail-closed (false
  refusals), but a case-only rename mid-run has not been examined.
- **Windows symlinks:** TASK-04 tests will be skipped without Developer Mode; the fix itself uses `os.readlink`, which
  works on Windows symlinks and junction points differently. Confirm on CI.
- **TASK-07 performance** on very large ignored trees: the pathspec listing walks ignored directories. Measured
  behaviour on a small repo only.
- **Backward compatibility of in-flight runs:** TASK-04 and TASK-07 change what is compared. A run started on the old
  version and finished on the new one may report a symlink as changed once (TASK-04); TASK-07 skips when the snapshot
  lacks the new key. Recommend finishing or abandoning open runs before upgrading.

## Risks of the remediation itself

- TASK-02 makes previously accepted packets (with directories) fail at `cf packet`. This is intended but visible; the
  Lead template should mention "files, not directories".
- TASK-05 means editing any conditional skill file during a strict-pins run blocks `verified`, even if it never fired.
- TASK-09's last-resort handler must not swallow `SystemExit` from the crash-test hook (`CF_CRASH_AT`).

## Validation limits (what this package does **not** prove)

- Only Linux was executed. No live host (`claude`, `codex`) sessions. No Grok input.
- Severity and priority scores are judgement, documented in `03`; another reviewer may score differently.
