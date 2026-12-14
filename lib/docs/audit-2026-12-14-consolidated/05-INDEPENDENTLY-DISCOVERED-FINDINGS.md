# 05 — Independently Discovered Findings

Problems neither Gemini nor DeepSeek reported (or reported only as a minor bullet), found by this validator.

| ID | Finding | Severity | Status | Detail |
|---|---|---|---|---|
| CF-C02 | Any directory, including `"."`, satisfies a required `*_path`/`*_file` evidence key and a meaningfulness `evidence_refs` entry | **High** | CONFIRMED (run reached `VERIFIED`) | `03` CF-C02, `08` TASK-02/03 |
| CF-C11 | `lead_answer` ledger logging is marked "Fixed" in `11-review-response.md:22` and required by `02-architecture.md:39`, but no code records it | Medium | CONFIRMED (search) | Gemini listed it as one doc-drift bullet; it is a claimed control, so separated. `08` TASK-11 (Owner decision) |
| CF-C15 (extension) | Run numbering after 999 does not just collide — `cf start` loops forever when `1000_<minute>_<slug>` exists | Low | CONFIRMED (killed by 15 s timeout) | Gemini reported only a collision |
| CF-C08 (extension) | `cf init --layout plugin --host codex` writes `.councilflow/skills-profile.json` **before** crashing | Medium | CONFIRMED | Partial install; Gemini predicted it but did not show it |
| CF-C16 (extension) | `lib/docs/AGENTS.md` tells agents the only active product is 2.x with pre-OD-2 paths | Low (high practical impact for agents) | CONFIRMED | Loaded automatically by agents working under `lib/docs/` |

## How CF-C02 was found

Gemini's CF-AUDIT-007 showed `rel_path(".")` returns `""`. Tracing every caller of `rel_path` led to
`gates._ref_exists`, whose last fallback is `(root / rel_path(target)).exists()`. `root / ""` is the repo root, and
`.exists()` is true for directories. A full run with `red_test_path: "."` and `evidence_refs: ["."]` ended `VERIFIED`
(`evidence/repro-run.log`, `[IND001]`).

## Areas examined that held up (no defect found)

- Ledger hash chain and artifact hashes (`state.commit` / `state.verify`): forged and edited artifacts are refused.
- State machine ordering: out-of-order verbs are refused with a clear `next_action`.
- New sensitive file at the repo root, and new untracked symlinks outside `writes`: caught by scope.
- Crash consistency at every commit-protocol point for state-changing verbs: existing test suite passes.
- Full CI offline suites: 211/211 pass on Python 3.13.18 (Gemini reported the same count on 3.11.2).
