# 06 — Architecture Assessment

**Overall:** the core design is sound and should be kept. The defects found are almost all at the *edges* of the
gates — inputs the gates accept without normalizing (paths, directories, symlinks, slices) and lists the gates forget
to include (Verifier skills, conditional pins, MCP requirements). None requires a redesign.

## What is strong (do not change)

- **Hash-chained ledger + atomic commit protocol** (`state.py`): forged or edited artifacts are refused
  (verified here by attempting it). Crash recovery tested at every boundary.
- **Evidence from git and disk, not from reports** (`snapshot.py`, `gates.scope`): scope is computed from the tree.
- **Nonce-bound Verifier dispatch** and post-dispatch tree hashing (`unchanged_since`).
- **Strict state machine** with explicit `next_action`.
- **Stdlib-only, offline-testable** core with a broad suite (118 core tests).

## Where the weaknesses cluster

| Pattern | Findings | Underlying cause |
|---|---|---|
| Path inputs not canonicalized to "a file in the repo" | C02, C06, C10 | `rel_path` normalizes but does not assert the result names a file; callers then use `.exists()` |
| Identity function blind to a file type | C03 | `file_sha` returns `None` for symlinks, the same value as "absent" |
| Lists grown in one place, not the gate | C01, C04, C05 | `verifier_skills`, `conditional`, `requires.mcp` were added to producers but not to every consumer |
| CLI contract enforced by convention | C08, C09 | no last-resort handler in `main()`; adapters raise `ValueError` for unsupported layouts |
| Docs ahead of code | C11, C16 | review responses and spec list items as done that are not |

**Structural recommendation (small):** introduce one helper set and use it everywhere: `rel_file_path()` (refuses
empty/dir), `path_fingerprint()` (files + symlinks), and a single `bound_skills(packet)` used by every skill gate. This
removes four of the five patterns. The coding agent implements these inside the tasks in `08`; no separate refactor.

## Scores (this validator; same 0–10 scale for each)

| Area | Score | Note |
|---|---|---|
| Verification integrity | 6.5 | C01, C02, C03 each allow a false VERIFIED in a supported configuration |
| Evidence integrity (ledger) | 9 | forged artifacts refused |
| Scope enforcement | 7 | C06, C07, C10 |
| Failure recovery | 8 | C13 minor |
| CLI contract / installer | 6.5 | C08, C09 |
| Portability | ? | Windows/macOS not executed by anyone (see `10`) |
| Documentation accuracy | 6 | C11, C16 |

Not averaged into one number: the areas are not equally important, and a single score hides that verification
integrity is the one that matters most.
