# 00 — Consolidated Executive Summary

**Validated commit:** `main @ 744e8b7ad14d0bb04e92fc571d52a9ef61f04e4a` (3.1.0.dev0) · **Validator:** Claude
(`claude-opus-5-5`) · **Date:** 2026-12-14 · **Inputs:** Gemini (ZIP, same commit, executed), DeepSeek (text,
commit `c39bc6d`, static only). Grok: not received.

## Bottom line

CouncilFlow's core (ledger, commit protocol, state machine, nonce binding) held up under direct attack. The real
problems sit at the edges of the gates: three of them let a run end **VERIFIED** when the spec says it must be refused.
All fixes are small and local; no redesign is needed.

## Numbers

| | Count |
|---|---|
| Original findings received | 19 (Gemini 14, DeepSeek 5) |
| Unique after merging | 18 |
| Consolidated defects | **16** — High 3 · Medium 8 · Low 5 |
| Confirmed (reproduced or directly verified) | 16 |
| False positives | 1 (DeepSeek 005: forged check artifact — ledger refuses it) |
| Design choices / capabilities (not defects) | 2 (mutation probe opt-in; evidence relevance) |
| Unresolved / potential | 1 (Windows case-insensitivity) + 5 Owner decisions |
| Found independently by this validator | 1 new High (C02), 1 elevated (C11), 3 extensions |
| Tests | 211/211 baseline pass · 21 reproduction tests written and run |

## The three High findings (fix first)

1. **CF-C01 — Verifier skills are never gated.** `evidence_problems()` checks Worker skills only. A required Verifier
   skill's evidence and assessment can be absent and the run still ends VERIFIED.
2. **CF-C02 — A directory counts as an evidence file.** `"."` or `"src"` satisfies `red_test_path`-style evidence keys
   and meaningfulness `evidence_refs`, because `rel_path(".") == ""` and the check uses `.exists()`. *Missed by both
   auditors.*
3. **CF-C03 — Symlink retargets after dispatch go undetected.** `file_sha()` returns `None` for every symlink.

## How the auditors fared

- **Gemini:** accurate and reproducible; 14/14 findings real. Over-rated four severities, over-claimed the symlink
  scope impact and the `.lock` issue, and its fix for ignored-directory secrets was underspecified.
- **DeepSeek:** older commit, no execution, approximate line numbers. One false positive (check forgery is already
  prevented, including the exact fix it proposed), one misreading of intended design (directory writes), two valid
  design observations, one unverified portability lead.

## Recommended order

Owner decisions (D1 `lead_answer`, D2 directory writes) → TASK-02 → 03 → 01 → 04 (false-VERIFIED fixes) → 05, 06,
07, 10 → 08, 09 → 13, 14, 15 → 16 (start with `lib/docs/AGENTS.md`). Details: `07`, `08`, `12`.

## Biggest unresolved risks

Windows behaviour is unexecuted by everyone (case-insensitivity, symlinks). The Grok audit is missing. In-flight runs
should be closed before upgrading (TASK-04/07 change what is compared).
