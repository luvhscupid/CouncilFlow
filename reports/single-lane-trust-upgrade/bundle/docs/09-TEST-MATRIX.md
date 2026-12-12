# Cross-Step Test Matrix

Use this as the consolidated acceptance ledger. Each row must point to a real test or recorded manual verification in the local repository.

| ID | Area | Scenario | Expected result |
|---|---|---|---|
| V-01 | Verifier | NO_MATCH route | Fixed Opus-high Verifier |
| V-02 | Verifier | Simple-change route | Fixed Opus-high Verifier |
| V-03 | Verifier | Retry/redispatch | Required model retained |
| V-04 | Verifier | Model argument rejected | Block |
| V-05 | Verifier | Model evidence unverified/missing | Block |
| V-06 | Verifier | Planner tag says low | Cannot lower Verifier |
| V-07 | Completion | Command PASS, no Verifier PASS | Not complete |
| V-08 | Completion | Verifier PASS, command FAIL | Not complete |
| M-01 | MCP | Edited `.go` file | State changes |
| M-02 | MCP | Deleted `.py` file | State changes |
| M-03 | MCP | New file in new directory | State changes |
| M-04 | MCP | Staged rename | State changes |
| M-05 | MCP | Unstaged rename | State changes |
| M-06 | MCP | Untracked non-ignored file | State changes |
| M-07 | MCP | Indexed dirty tree unchanged | Fresh |
| M-08 | MCP | State changes during indexing | Reject and retry once |
| M-09 | MCP | Wrong worktree root | Reject |
| M-10 | MCP | Main index offered for other worktree | Reject |
| M-11 | MCP | Second indexing failure | Grep/Read fallback, recorded |
| M-12 | MCP | Fallback active | Never claim MCP succeeded |
| W-01 | Writes | Out-of-scope add | Reject |
| W-02 | Writes | Out-of-scope edit | Reject |
| W-03 | Writes | Out-of-scope delete | Reject |
| W-04 | Writes | Out-of-scope rename | Reject |
| W-05 | Writes | Owner dirty file before start | Not attributed to Worker |
| W-06 | Writes | Worker lies about changed_files | Actual diff wins |
| W-07 | Writes | Missing/malformed snapshot | Block |
| W-08 | Writes | Path traversal/absolute path | Reject |
| W-09 | Writes | Symlink escape | Reject or explicitly unsupported |
| R-01 | Risk | Sensitive migration labeled typo | High floor remains |
| R-02 | Risk | Planner proposes lower tier | Floor unchanged |
| R-03 | Risk | override_reason only | Cannot lower |
| R-04 | Risk | New sensitive write added | Recompute before new attempt |
| R-05 | Router | 19 legacy tags | Same intended Worker tier |
| R-06 | Router | Runtime mapping | No embedding model download |
| R-07 | Ponytail | LF versus CRLF identical content | Same pin result |
| R-08 | Ponytail | Actual content drift | Block |
| R-09 | Skills | Mandatory Ponytail missing | Block Worker |
| E-01 | Escalation | Environment failure | No Worker attempt consumed |
| E-02 | Escalation | Missing context | Supply context, same tier |
| E-03 | Escalation | Bad packet | Re-plan, same tier |
| E-04 | Escalation | Invalid Verifier verdict | Verifier redispatch; Worker tier unchanged |
| E-05 | Escalation | Same criterion fails twice | Raise next Worker tier |
| E-06 | Escalation | Previously passing criterion breaks | Raise next Worker tier |
| E-07 | Escalation | Unknown cause | Stop and ask owner |
| E-08 | Escalation | Retry cap reached | Stop and report |
| E-09 | Escalation | Cause label proposes downgrade | Reject downgrade |
| E-10 | Escalation | Packet numbering | Contiguous |

## Test integrity

- Do not weaken existing assertions to make a new implementation pass.
- Add hidden-ground-truth tests for verification-quality experiments.
- A passing unit test does not prove the MCP server's actual indexing behavior.
- Record manual checks separately from automated tests.
- Existing baseline failures must be separated from regressions.
