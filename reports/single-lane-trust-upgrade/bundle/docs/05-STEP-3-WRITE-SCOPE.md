# Step 3 — Declared Write Scope and Actual-Diff Enforcement

**Dependency:** Step 0 and confirmed start-snapshot behavior.

## Objective

Separate read permissions/context from write scope, then enforce the declared write set against actual repository changes.

## Task packet contract

Add a `writes` field distinct from the existing read-file/context field.

- Read set: files the Worker is expected to inspect; not permission to modify.
- Write set: exact repository-relative paths the Worker may add, edit, delete, or rename.
- Criteria: pinned criteria owned by this task, or an explicit `integration only` designation where appropriate.
- Base state: reuse the existing start snapshot if verified.
- Evidence: actual diff and checks, not Worker self-report alone.

Do not add a `dependencies` field. No current code consumes it.

## Scope comparison

At run start:
1. Record the existing start snapshot.
2. Identify pre-existing dirty files.
3. Do not attribute pre-existing owner changes to the Worker.

At completion/next transition:
1. Compute actual changed paths against the run's start snapshot.
2. Include additions, modifications, deletions, and renames.
3. Compare actual changed paths with declared `writes`.
4. Reject any path outside the write set.
5. Do not trust Worker-reported `changed_files` as the source of truth.
6. If baseline is missing, malformed, unreadable, or cannot distinguish owner changes from Worker changes, fail closed.
7. Never automatically revert a shared working tree.

Use the repository's existing Git abstraction and snapshot machinery where possible. Avoid introducing a second baseline implementation.

## Path semantics

Define and test canonical repository-relative path handling:
- Normalize separators consistently.
- Reject absolute paths and traversal (`..`) escapes.
- Define rename handling explicitly. Both old and new paths must be within the allowed scope unless the contract explicitly supports a safe rename rule.
- Treat case sensitivity according to the actual supported platform/filesystem behavior; do not assume Windows and POSIX behave identically.
- Avoid symlink/path traversal bypasses. If the repository permits symlinks, establish whether resolved targets can escape the repository and reject unsafe writes.

## Failure cases

- New file outside write set.
- Modified file outside write set.
- Deleted file outside write set.
- Rename with old or new path outside write set.
- Worker lies or omits `changed_files`.
- Missing or malformed start snapshot.
- Files dirty before run.
- Path traversal or absolute path in declared writes.
- Symlink escapes repository.
- Git state changes during comparison.

## Acceptance tests

- Out-of-scope add is rejected.
- Out-of-scope edit is rejected.
- Out-of-scope delete is rejected.
- Out-of-scope rename is rejected.
- In-scope changes pass scope gate.
- A file dirty before start is not blamed on Worker.
- Worker-reported `changed_files` cannot hide an actual edit.
- Missing/unreadable snapshot blocks acceptance.
- Path traversal and absolute writes are rejected.
- Scope comparison includes all supported file types, not an extension allowlist.
- Rejection does not auto-revert owner changes or other files.

## Security boundary

A declared write set plus a PreToolUse hook is not a complete filesystem sandbox. Bash or other tools may bypass Edit/Write hooks. The scope gate detects and rejects unauthorized changes after the fact; it does not guarantee the Worker was technically prevented from making them. Do not claim hard write isolation unless an actual sandbox boundary is implemented and tested. Sandbox implementation is not part of this plan.
