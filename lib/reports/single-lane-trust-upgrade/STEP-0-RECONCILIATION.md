# Step 0: local reconciliation (2026-12-12)

The plan in `bundle/` reviewed public `main` at `835932b`. This records what the local branch actually contains before any change.

## Baseline

| Item | Value |
|---|---|
| Starting branch | `self-review-fixes-headroom-gate` (tracks origin, nothing ahead/behind) |
| Starting commit | `9bb8944` (one commit after `835932b`: self-review fixes plus the Lead Headroom gate) |
| Work branch | `single-lane-trust-upgrade`, created from `9bb8944` |
| Dirty state | none tracked; untracked `.councilflow/` (local run records, left untouched) |
| Staged | none |

## Checklist

| Finding at `835932b` | Local status | Evidence (at `9bb8944`) |
|---|---|---|
| `cf.py` calls `cfcaps.route_aurelio` | PRESENT | `cf.py:158` |
| Router uses `IndexedRouter` + `FastEmbedEncoder` | PRESENT | `cfcaps.py:482-489` |
| Router receives Planner `route_tags`, not the raw request | PRESENT | `cf.py:424` |
| Router output sets Worker floor and Verifier tier | PRESENT | `cf.py:162-165`, `_tier` `cf.py:416-418` |
| `override_reason` can bypass the floor | PRESENT | `cf.py:203-204`, `cf.py:426` |
| Retry copies the packet and keeps the Worker tier | PRESENT | `cf.py:2180-2183` |
| Worker file list mixes reads and writes | PRESENT | only `files` in `PACKET_FIELDS` `cf.py:69` |
| Out-of-scope writes are warning-only | PRESENT | `report_warnings` `cf.py:402-405`; mutate's `unreported_changes` never fails |
| NO_MATCH has no independent Verifier floor | PRESENT | `_tier` falls back to the Worker tier `cf.py:417` |
| `routes.json` threshold/margin differ from runtime | PRESENT | `routes.json` 0.5/0.1 unused; runtime 0.70 from the registry `cfcaps.py:489` |
| Ponytail pin is line-ending sensitive | PRESENT | raw-byte sha `cfcaps.py:160-161,181`; `--pin` `cf.py:2279` |
| Flow skill pins `model: sonnet` | PRESENT | `SKILL.md` frontmatter. This is the Lead model; no decision changes it, so it stays |
| Verifier model argument can be dropped on fallback | PRESENT | `SKILL.md` "When something is missing": retry without `effort`, then without `model` |
| Unverified model evidence can pass | PRESENT | `stage3_errors` blocks only `mismatch` `cf.py:1697-1702` |
| `start-snapshot.json` records HEAD and differing-file hashes | PRESENT | `start_snapshot` `cf.py:1024-1046` (`diff --no-renames HEAD` + untracked, sha256 or null, plus ignored paths) |
| MCP freshness misses other extensions and add/delete/rename | PRESENT | `memory_probe` mtime plus extension allowlist `cfcaps.py:466-472`; deletions are invisible to mtime |
| MCP preflight not repeated before retry Worker/Verifier | PRESENT | `preflight` runs once; `resolve` only checks `preflight.json` registry/categories `cf.py:1514-1523` |
| Verifier may use `detect_changes` instead of `git diff` | PRESENT | `templates/verifier.md:12` "or with `detect_changes`" |
| Direct-vs-CouncilFlow experiment has no runs | PRESENT | `experiments/direct-vs-councilflow/results/README.md` |

No finding was already fixed, and the plan did not need any changes to match local reality.

## Facts discovered during reconciliation

- **Model evidence source.** Claude Code writes each subagent's transcript to `~/.claude/projects/<project>/<session>/subagents/agent-<id>.jsonl`, with `agent-<id>.meta.json` (`agentType`). Every assistant line carries the API's `message.model` (for example `claude-opus-5-5`) and `usage` tokens. Observed on this machine 2026-12-12. This is host-written, so Step 1 can use it as affirmative model evidence without a `--debug-file` log. The meta file's own `model`/`pickedEffortModel` fields disagreed with the message model in one observed transcript, so only `message.model` is used.
- **Router equivalence before removal.** `router-equivalence-before.json`: the semantic router routes all 19 vocabulary tags to their intended route (0 mismatches). It also matches paraphrases loosely (`refactor the database layer` -> `standard_feature` at 0.74), which is not deterministic. The replacement rejects off-vocabulary tags instead of guessing a floor.
- **Codebase Memory MCP.** Exercised directly: one `index_status` call (ready, root `E:/Saint/PROJECTS/CouncilFlow-beta`, git watcher, `last_scan_at` present). The server does not report which tree state it indexed, so freshness has to be bracketed (state before, index, state after). Its ignored-file, worktree and readiness semantics are **not tested** and stay UNKNOWN.
- **Spending.** `experiments/direct-vs-councilflow/PROTOCOL.md` defers execution until the Owner authorizes model spending. Step 6 runs (Experiments A and B) are paid model calls, so they are prepared offline and not run.

## Baseline tests

See `CHANGE-LOG.md`, Step 0 entry.
