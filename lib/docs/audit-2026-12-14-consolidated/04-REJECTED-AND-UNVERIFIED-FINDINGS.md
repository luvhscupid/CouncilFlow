# 04 — Rejected and Unverified Findings

## FALSE POSITIVE

### DeepSeek CF-AUDIT-005 — "check artifact can be fabricated by the Lead"

**Claim:** `CHECK-{n}.json` is a plain file with no binding; a hand-written one with `exit_code: 0` would satisfy
completion; recommended fix: compare `check["file_hashes"]` with the tree and record the artifact hash in the ledger.

**Evidence against (all reproduced or read on `744e8b7`):**
1. Writing `cf/CHECK-1.json` without running `cf check` → `cf dispatch` exits 1: *"the run is in CHECK, this step needs
   DISPATCH_VERIFIER"* (test `R_DS005_FabricatedCheck`). The state machine, not the file, decides progress.
2. Running a real failing `cf check` and then editing `CHECK-1.json` to all-zero exit codes → `cf dispatch` exits 1 with
   `tampered: true`, *"recorded artifacts changed after they were written: cf/CHECK-1.json"* (test
   `R_DS005b_TamperedRealCheck`). `state.commit` records the sha of every committed artifact; `state.verify`
   (`state.py:235-245`) checks them on every verb.
3. `check["file_hashes"]` **is** compared to the tree at dispatch and verdict (`cli.py:510`, `:527`) — the exact fix
   DeepSeek proposes already exists.

**Residual truth:** the README states gates do not stop a malicious Lead who rewrites the ledger and all hashes
together. That is a documented trust boundary, not this finding.

## RE-SCOPED (not rejected, but the auditor's framing was wrong)

| Original | Auditor framing | Validated framing |
|---|---|---|
| DeepSeek 001 | High: directory writes are a scope-gate bug; expand directories | Medium CF-C06: writes are file-scoped by design; refuse non-file paths early |
| DeepSeek 002 | High: tautological commands pass without the mutation probe | Hardening CF-H01: probe is opt-in by design (`strict`); add a start-time warning |
| DeepSeek 004 | Medium: evidence refs not validated for relevance | Capability CF-H02 (content relevance). The existence check is genuinely broken → that part became CF-C02 |
| Gemini 002 | `changes_since_start()` misses symlinks | New symlinks are caught; only retarget/integrity comparison is affected (CF-C03) |
| Gemini 008 | `.lock` is moved with the run | `.lock` is deleted before the move; real issue is a short unlocked window (CF-C13) |
| Gemini 004 | High | Medium (opt-in feature) |
| Gemini 003 | High | Medium (no false VERIFIED) |

## UNVERIFIED / POTENTIAL

| Item | Status | What would settle it |
|---|---|---|
| CF-H03 (DeepSeek 003) Windows case-insensitive paths | POTENTIAL | On Windows CI: tracked `src/a.py`, packet `writes: ["SRC/a.py"]`, edit file → observe whether scope refuses (fail-closed) or passes. Also rename case-only (`A.py`→`a.py`) mid-run. |
| Gemini's Windows/macOS claims (`cf.cmd`, `taskkill`, NTFS symlinks) | UNVERIFIED (neither auditor nor this validator ran Windows/macOS) | CI matrix already runs `windows-latest`/`macos-latest` for the offline suite; add the new symlink tests with skip guards. |
| Live host behaviour (`claude`, `codex` CLIs, real subagent dispatch) | UNVERIFIED | Live runs; out of scope for offline validation. |
| Archived 2.x suite `lib/archive/v2/tests` | Not run (documented as path-bound in `lib/reports/3.0/open-issues.md`) | — |
| Gemini architecture score 7.3/10 and DeepSeek 6.4/10 | Not adopted; see `06` | — |
