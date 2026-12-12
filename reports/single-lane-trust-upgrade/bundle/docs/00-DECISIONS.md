# Approved Decisions

These decisions are the current implementation contract. Do not reopen them without new evidence or an explicit owner request.

## 1. Role and execution architecture

| Decision | Binding direction |
|---|---|
| Role structure | Keep Lead, Planner, Worker, Verifier |
| Execution lane | One Worker per attempt; sequential |
| Parallel fleet | Deferred until measured evidence justifies it |
| Dispatcher | No new AI role and no dispatcher implementation now |
| Task graph | No general dependency graph now |
| Future boundary | Existing task directory remains the unit of work |

## 2. Verification

- The Verifier uses a fixed high-tier Opus model initially, independent of Planner route tags.
- The actual model must be enforced by the execution mechanism.
- If the required model cannot be selected or model evidence is missing/unverified, verification blocks.
- Remove any retry fallback that silently omits the required model argument.
- A Verifier PASS does not replace required command checks.
- The Verifier must inspect the actual Git diff against the pinned baseline and rerun the complete criteria against the integrated/current tree.
- A high-tier model is a control choice, not proof of superior detection. Measure catches against known planted defects and clean controls.

## 3. Codebase MCP

Approved fallback policy:

1. Capture repository state.
2. Ensure the index corresponds to that state.
3. Capture state again after indexing/ready signal.
4. If indexing fails or state changes, retry once.
5. If the second attempt fails, continue with Grep/Read fallback.
6. Record retrieval mode and the reason for fallback.
7. Never claim MCP retrieval succeeded when fallback was used.

Authority:
- Filesystem contents and Git state are authoritative.
- Codebase MCP is navigation and structural assistance only.
- Workers and Verifier read relevant changed files from disk.
- Verifier uses `git diff`; `detect_changes` alone is insufficient.

A dirty working tree is not automatically stale. It is fresh if the indexed state exactly matches the current state.

**Unverified boundary:** The MCP server itself was not tested in the source review. Its index scope, ignored-file behavior, worktree behavior, and internal freshness semantics must be inspected/tested before claims are made.

## 4. Write scope and baseline

- Keep the existing `start-snapshot.json` mechanism.
- It already records HEAD and hashes of files differing from HEAD, according to the Round 3 review. Verify this against the local branch before reuse.
- Do not add a second baseline mechanism.
- Add `writes` separately from files-to-read.
- Compute actual changed files from Git/filesystem state against the start snapshot.
- Do not trust Worker-reported `changed_files` as authority.
- Any add, edit, delete, or rename outside declared writes fails the attempt.
- Files already dirty before the run are not attributed to the Worker.
- Never auto-revert a shared tree or overwrite owner changes.

## 5. Risk floor

- Risk floors are deterministic and raise-only.
- Planner labels and route tags cannot lower a floor.
- Pre-Worker assessment uses declared write paths, pinned criteria, and an owner-maintained sensitive-module list.
- Post-Worker assessment inspects the actual diff and can raise the required verification tier. The initial fixed high-tier Verifier makes this a future optimization rather than a current downgrade path.
- An out-of-scope sensitive change is rejected. It cannot be accepted at a lower tier.
- Adding a newly discovered file to the write set requires recomputing the floor and a new attempt at the resulting tier.
- Only the owner may authorize lowering a floor.
- `override_reason` text alone must never bypass a floor.

## 6. Retry and escalation

- Retry policy is cause-aware, not merely packet-number-aware.
- Implementation failures consume Worker attempts.
- Missing context, bad packet, environmental failures, and invalid Verifier verdicts have distinct handling and bounded counters.
- A model-provided cause label may pause or escalate; it may never lower a tier.
- Same criterion failing twice due to implementation failure escalates one tier, subject to the three Worker-attempt cap.
- Environment failures pause for repair and do not consume Worker attempts.
- Missing context is supplied and retried at the same tier.
- Bad packet triggers re-planning at the same tier. Incorrect criteria require the owner/user.
- Invalid Verifier verdict is re-dispatched to the Verifier; Worker tier remains unchanged.
- Unknown cause fails closed and asks the owner/user rather than looping.

## 7. Ponytail Ultra

- Ponytail Ultra remains mandatory for every coding Worker, regardless of Worker tier/model.
- Do not split the skill or invent new variants in this change.
- Preserve the pinned skill integrity mechanism, but normalize line endings before comparison so LF and CRLF copies of identical content do not create false drift.
- Ponytail may challenge implementation approach, but it cannot rewrite pinned criteria. A genuine conflict returns `blocked`.

## 8. Measurement

- Begin logging tier, model evidence, tokens, elapsed time, retry cause, attempt count, and outcome as early as Step 1.
- Run the existing direct-versus-CouncilFlow experiment, which was reported as not yet executed.
- Add a planted-defect dataset with hidden ground truth and clean controls.
- Write pass/fail thresholds before inspecting experiment results.
- Small samples are directional evidence, not proof.
- No Worker Fleet authorization is implied by completing this plan.

## 9. Deferred scope

Do not implement now:
- Parallel Worker fleet
- Scheduler or dispatcher
- General task dependency graph
- Batch manifest
- `dependencies` task field
- Worktree lifecycle manager
- Agent-driven merge conflict resolution
- Per-worktree indexing infrastructure
- Additional classifier or router classes
- Ponytail skill decomposition

Revisit parallel execution only when real workload evidence shows substantial separable tasks with disjoint writes and no shared contract changes, and controlled experiments show improved time or cost without reduced verification quality.
