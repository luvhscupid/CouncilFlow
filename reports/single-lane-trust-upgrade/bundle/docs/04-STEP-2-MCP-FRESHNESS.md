# Step 2 — Codebase MCP Freshness and Fallback

**Dependency:** Step 0  
**Approved policy:** Reindex once, then recorded Grep/Read fallback. Verification remains strict.

## Objective

Ensure structural context is tied to the exact repository/worktree state from which it was built. The index is advisory; filesystem and Git state are authoritative.

## State contract

A repository state identity must include:
- Canonical worktree root.
- HEAD commit.
- A deterministic inventory of every file differing from HEAD, including untracked non-ignored files.
- Content hash for each present differing file.
- Explicit deleted-file state.
- Rename represented as deletion plus addition, or an equivalently complete representation.
- Staged and unstaged changes reflected through actual on-disk content and Git status.
- Any relevant submodule state, if the repository uses submodules and the index includes them.

Do not define freshness as “working tree clean.” A dirty tree can be fresh if the indexed state exactly matches the current state.

Use existing `start-snapshot.json` helpers only if Step 0 confirms their semantics fit this index-state contract. Do not conflate the run's start snapshot with an MCP index snapshot if their purposes differ.

## Indexing protocol

1. Resolve and record the exact worktree root.
2. Capture state S1.
3. Build or refresh the index for that exact root.
4. Wait for the MCP/indexing mechanism's real ready/complete signal. Do not use arbitrary sleep delays.
5. Capture state S2.
6. Accept the index only if S1 equals S2 and the index reports the same root.
7. Recompute state before every Worker dispatch and before Verifier dispatch.
8. If state differs or indexing fails, retry indexing once.
9. If the second attempt fails, continue with Grep/Read and record:
   - retrieval mode = fallback
   - reason
   - root and HEAD
   - state identity or inability to compute it
10. If the repository state cannot be determined, stop. Do not use a graph whose scope cannot be established.

## Worktree behavior

Each worktree requires its own index if structural retrieval is used there. The main repository index must never be treated as a valid index for a different worktree root.

No worktree execution is being introduced in this plan. This rule prevents accidental cross-root reuse and establishes future-safe semantics.

## Agent instructions

- Lead may use shallow structural orientation.
- Planner may trace dependencies before defining work.
- Worker retrieves narrow symbols on demand.
- Verifier reads every changed file from disk and inspects `git diff`.
- All roles must treat MCP results as navigation hints, not authoritative file content.
- When fallback is active, agents use Grep/Read and must not claim MCP context was retrieved.

## Scope of staleness

Any added, modified, deleted, or renamed non-ignored file must affect the state identity, regardless of extension. Do not maintain a hand-written extension allowlist.

Ignored files are excluded only according to the repository's actual ignore policy. Record that policy and test representative ignored/unignored cases. Do not silently treat an ignored source file as indexed if the MCP server excludes it.

## Failure cases

- State changes while index is being built.
- Index reports wrong root.
- Main-repository index used for another worktree.
- Added/changed/deleted/renamed file omitted from state.
- Untracked file omitted.
- Staged and unstaged differences not represented.
- MCP unavailable.
- MCP reports ready while index is incomplete.
- State cannot be computed.

## Acceptance tests

- Edited `.go` file changes state.
- Deleted `.py` file changes state.
- New `.py` file in a new directory changes state.
- Staged rename changes state.
- Unstaged rename changes state.
- Untracked non-ignored file changes state.
- An unchanged dirty tree that was indexed as-is is fresh.
- A state change during indexing rejects that index and triggers one retry.
- Wrong-root index is rejected.
- Main index is not accepted for a different worktree.
- Before each retry Worker and Verifier dispatch, freshness is checked.
- Second indexing failure activates Grep/Read fallback and records it.
- A successful fallback is never reported as successful MCP retrieval.

## Evidence boundary

The Round 3 review exercised `cf.py`'s freshness check with a hand-made index status file. It did not test the MCP server itself. Direct server behavior (indexed roots, ignored files, worktrees, readiness semantics) must be separately tested and reported as previously unknown until then.
