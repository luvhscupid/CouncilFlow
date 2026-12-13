# Step 0 — Reconcile the Local Branch

**Gate:** No implementation changes before this step is complete.

## Purpose

The review findings refer to public `main` at `835932b`. The local branch may contain fixes or different code. Establish the actual baseline and map every finding to present, absent, changed, or unknown.

## Procedure

1. Record:
   - `git status --short --branch`
   - `git branch --show-current`
   - `git rev-parse HEAD`
   - `git log -1 --oneline --decorate`
   - `git diff --stat`
   - `git diff --cached --stat`
2. Identify all untracked files without modifying them.
3. Read root and scoped instructions (`CLAUDE.md`, `AGENTS.md`, skill files, relevant docs).
4. Locate actual implementations and tests for:
   - `cf.py` routing and tier selection
   - `cfcaps.py` / `route_aurelio`
   - `routes.json`, `capabilities.json`
   - `start-snapshot.json` creation and comparison
   - Codebase MCP preflight/freshness
   - Worker and Verifier dispatch/model evidence
   - Retry, `next`, verdict validation
   - mutation checks and tool-call logs
   - Ponytail pin verification
   - direct-versus-CouncilFlow experiment
5. Compare the local implementation with each finding below. Use exact local file/line evidence in the report.

## Reconciliation checklist

| Finding from review at `835932b` | Local status |
|---|---|
| `cf.py` calls `cfcaps.route_aurelio` | PRESENT / ABSENT / CHANGED / UNKNOWN |
| Router uses `IndexedRouter` and `FastEmbedEncoder` | PRESENT / ABSENT / CHANGED / UNKNOWN |
| Router receives Planner `route_tags` rather than raw request | PRESENT / ABSENT / CHANGED / UNKNOWN |
| Router output sets Worker floor and Verifier tier | PRESENT / ABSENT / CHANGED / UNKNOWN |
| `override_reason` can bypass floor | PRESENT / ABSENT / CHANGED / UNKNOWN |
| Retry copies packet and retains same Worker tier | PRESENT / ABSENT / CHANGED / UNKNOWN |
| Worker file list mixes reads and writes | PRESENT / ABSENT / CHANGED / UNKNOWN |
| Out-of-scope writes are warning-only | PRESENT / ABSENT / CHANGED / UNKNOWN |
| NO_MATCH lacks independent Verifier floor | PRESENT / ABSENT / CHANGED / UNKNOWN |
| Router config threshold/margin differs from runtime threshold | PRESENT / ABSENT / CHANGED / UNKNOWN |
| Ponytail pin comparison is line-ending-sensitive | PRESENT / ABSENT / CHANGED / UNKNOWN |
| Flow skill pins `model: sonnet` | PRESENT / ABSENT / CHANGED / UNKNOWN |
| Verifier model argument can be omitted on retry fallback | PRESENT / ABSENT / CHANGED / UNKNOWN |
| Unverified model evidence can pass | PRESENT / ABSENT / CHANGED / UNKNOWN |
| `start-snapshot.json` already records HEAD and differing-file hashes | PRESENT / ABSENT / CHANGED / UNKNOWN |
| MCP freshness misses non-Python/JS extensions and add/delete/rename cases | PRESENT / ABSENT / CHANGED / UNKNOWN |
| MCP preflight is not repeated before retry Worker and Verifier | PRESENT / ABSENT / CHANGED / UNKNOWN |
| Verifier can use `detect_changes` instead of `git diff` | PRESENT / ABSENT / CHANGED / UNKNOWN |
| Existing direct-vs-CouncilFlow experiment has no runs | PRESENT / ABSENT / CHANGED / UNKNOWN |

Do not mark MCP-server behavior present/absent based only on `cf.py` freshness code. The server's index semantics remain UNKNOWN until directly tested.

## Required output

Create a concise local reconciliation report containing:
- Branch, commit, dirty-state summary.
- Relevant files and tests.
- Each checklist result with evidence.
- Findings already fixed and therefore excluded from implementation.
- Differences that require updating this plan.
- Baseline test command and result, if feasible.
- Any environment blockers.

## Acceptance

- Every checklist item is classified.
- No user changes are overwritten.
- `start-snapshot.json` behavior is confirmed before reuse.
- MCP server behavior is explicitly marked untested unless directly exercised.
- The implementation sequence is updated for local reality.
- Owner approval is obtained before any material scope change.
