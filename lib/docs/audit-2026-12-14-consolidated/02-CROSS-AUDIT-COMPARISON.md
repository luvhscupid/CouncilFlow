# 02 — Cross-Audit Comparison

Two audits overlapped on almost nothing: Gemini executed code on the current commit and found implementation
defects; DeepSeek read an older commit statically and mostly described trust-model design choices. Agreement was
therefore never used as evidence — every item was re-checked against `744e8b7`.

## Grouping (prompt categories A–G)

| Group | Items |
|---|---|
| A. Independently corroborated | **CF-C06** — Gemini 007 (`"."` in writes) and DeepSeek 001 (directory writes) describe the same root cause (`rel_path` accepts non-file paths) with different conclusions. |
| B. Unique, strong evidence | Gemini 001, 002, 003, 004, 005, 006, 008, 009, 010, 011, 012, 013, 014 — all reproduced here (severity adjusted for 002/003/004/008/009). |
| C. Unique, weak evidence | DeepSeek 003 (Windows case-insensitivity) — plausible, untested anywhere. |
| D. Contradictory | Directory writes: DeepSeek "expand directories, High"; Gemini (implicitly) "writes are files, refuse `.`". Resolved for Gemini's reading (see below). |
| E. Duplicates | DeepSeek 001 ≡ Gemini 007 (same root cause) → merged into CF-C06. |
| F. False positives | DeepSeek 005 (fabricated check artifact) — refuted by reproduction. |
| G. Further investigation | DeepSeek 003; DeepSeek 002 and 004 as Owner design questions. |

## Severity comparison

| Consolidated | Gemini | DeepSeek | Validated | Why changed |
|---|---|---|---|---|
| CF-C01 verifier skills | High 86 | — | High 88 | agree |
| CF-C02 dir/`.` as evidence | — | — | High 84 | new |
| CF-C03 symlinks | High 80 | — | High 76 | real, but Gemini over-claimed `changes_since_start` (new symlinks *are* caught) |
| CF-C04 strict pins | High 74 | — | Medium 66 | opt-in feature, needs mid-run skill-file edit |
| CF-C05 packet MCP | High 76 | — | Medium 62 | causes worker failure, not false VERIFIED |
| CF-C06 non-file paths | Medium 65 | High 82 | Medium 60 | design is file-scoped; DeepSeek misread intended behaviour as a bug |
| CF-C07 ignored dir secrets | Medium 67 | — | Medium 64 | agree |
| CF-C08 plugin layout crash | Medium 68 | — | Medium 58 | agree; added partial-write evidence |
| CF-C09 raw exceptions | Medium 60 | — | Medium 55 | agree |
| CF-C10 slices | Medium 58 | — | Medium 52 | agree |
| CF-C11 lead_answer | (Low, inside 013) | — | Medium 50 | a review response claims a control that does not exist |
| CF-C12 override kind | Medium 62 | — | Low 40 | audit-record only |
| CF-C13 trash recover | Medium 64 | — | Low 38 | `cf next` recovers; Gemini's `.lock`-moved claim incorrect |
| CF-C14 mcp prefix | Low 42 | — | Low 35 | agree |
| CF-C15 run 1000 | Low 32 | — | Low 34 | worse than reported (infinite loop) but still rare |
| CF-C16 doc drift | Low 40 | — | Low 30 | plus stale `lib/docs/AGENTS.md` |
| CF-H01 mutation probe opt-in | — | High 78 | hardening | design choice (`strict` preset) |
| CF-H02 evidence relevance | — | Medium 58 | capability | needs schema design |
| CF-H03 case-insensitivity | — | Medium 64 | POTENTIAL | untested |
| DS-005 forged check | — | Medium 52 | FALSE POSITIVE | ledger + state machine refuse it |

## Contradiction: directory paths in `writes`

- **DeepSeek:** `writes: ["src/"]` then editing `src/foo.py` is refused, so "the scope gate produces false
  violations"; expand directories (preferred) or reject them.
- **Gemini:** only `"."` is wrong because it normalizes to `""`.
- **Evidence:** `05-spec.md:100` example lists files; `planner.md:5` asks for "the smallest set of `writes`";
  `worker.md:3` "Change only the paths in its `writes`"; `gates.scope()` compares exact paths by design and
  `slice_frozen` logic is file-level. Reproduction confirms the refusal happens late (`cf check`/`cf end`), not at
  `cf packet`.
- **Conclusion:** writes are file-scoped by design → refusing directories at `cf packet` is the fix. Expanding them
  would be a scope-widening feature and needs an Owner decision (recorded in `10`).

## Proposed-fix compatibility

All Gemini fixes are mutually compatible. Dependencies discovered: TASK-03 needs TASK-02 (`rel_path` empty refusal),
TASK-10 needs TASK-02, TASK-06's test for `kind: "mcp"` override benefits from TASK-12. DeepSeek's T3 ("bind check
artifact") is already implemented (`state.verify`, `cli.py:510,527`) and must not be re-implemented.
