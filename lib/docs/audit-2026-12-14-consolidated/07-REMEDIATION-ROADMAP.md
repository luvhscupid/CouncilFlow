# 07 — Remediation Roadmap

One PR per stage is recommended (small, reviewable). Each stage must leave `python -m unittest discover -s src/tests`
green.

```
Stage 0  Owner decisions ........ TASK-11 option A/B, confirm CF-C06 "refuse, don't expand"
Stage 1  False-VERIFIED fixes ... TASK-02 → TASK-03 → TASK-01 → TASK-04
Stage 2  Gate completeness ...... TASK-05, TASK-06 (+TASK-12), TASK-07, TASK-10
Stage 3  CLI contract ........... TASK-08, TASK-09
Stage 4  Low items .............. TASK-13, TASK-14, TASK-15
Stage 5  Docs ................... TASK-16 (AGENTS.md first), TASK-11 docs part
```

| Order | Task | Finding | Priority | Depends on | Size |
|---|---|---|---|---|---|
| 1 | TASK-02 rel_path refuses non-files | C06 | 60 | — | S |
| 2 | TASK-03 evidence must be a file | C02 | 84 | TASK-02 | S |
| 3 | TASK-01 gate Verifier skills | C01 | 88 | — | S |
| 4 | TASK-04 symlink fingerprint | C03 | 76 | — | M |
| 5 | TASK-05 pin conditional skills | C04 | 66 | — | S |
| 6 | TASK-12 override kind | C12 | 40 | — | S |
| 7 | TASK-06 packet MCP preflight | C05 | 62 | (TASK-12 for one assertion) | S |
| 8 | TASK-07 sensitive files in ignored dirs | C07 | 64 | — | M |
| 9 | TASK-10 slice writes | C10 | 52 | TASK-02 | S |
| 10 | TASK-08 layout-aware adapters | C08 | 58 | — | M |
| 11 | TASK-09 JSON-only CLI | C09 | 55 | — | S |
| 12 | TASK-13 trash recover | C13 | 38 | — | S |
| 13 | TASK-14 mcp exact match | C14 | 35 | — | S |
| 14 | TASK-15 run numbering | C15 | 34 | — | S |
| 15 | TASK-11 lead_answer | C11 | 50 | Owner decision | S–M |
| 16 | TASK-16 docs | C16 | 30 | TASK-11 decision | S |

TASK-02 is first even though its own score is lower: TASK-03 (a High) is incomplete without it.

## Not scheduled (need Owner decisions or are capabilities)

- CF-H01 mutation-probe warning or default change.
- CF-H02 structured evidence schema.
- CF-H03 Windows case-insensitivity investigation (run the Windows experiment in `04` first).
- Directory expansion in `writes` (rejected for now; would widen scope).

## Do not change

Ledger and commit protocol, nonce binding, state machine order, attempt limit logic, the four-role contract, the
existing `# Prevents:` checks, frozen Gate 3 records.
