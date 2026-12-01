# Live run 3: frontend, Tailwind, Planner and ADHD paths

Date: 2026-12-01. Claude Code 2.1.332. Each run is a real `/councilflow:flow` child session in its own throwaway git repo (never this repo):
`cat prompt.txt | claude -p --plugin-dir <repo>/plugins/councilflow --permission-mode auto --output-format stream-json --verbose --debug-file <live>/<run>/debug.log`.
The Lead was told where its debug log was and ran `cf.py host-evidence` itself. Afterwards every run was re-checked independently with `recheck.json` (produced outside the child session): criteria vs the owner file and every packet, nonce vs dispatch record, `cf.verify_completion` recomputed, the host log re-parsed with `cfcaps.parse_host_log`, preloads compared with the generated agent manifests (`gen-agents --check`: no drift from `capabilities.json`), distinct agent ids, and every criterion command rerun.

Sanitized like `live-run-2`: user paths are `<home>`, `<live>`, `<repo>` or `<live-project>`; the Codebase Memory project list of this machine is removed from `index_status`; raw debug logs and stream transcripts are not stored. `host-debug-excerpt.log` keeps only preload, model, request-source and completion lines.

| Directory | Path proven | Outcome | Key evidence |
|---|---|---|---|
| `frontend-2-verified/` | frontend, Planner (base) | `verified`, attempt 1 | classify `frontend` (index.html, style.css, app.js); `flow-planner` → `flow-worker-frontend` (11 skills preloaded, incl. antislop 4.0.1 `antislop`, `-code`, `-human`, `-layoutmobile`, `-ui`) → `flow-verifier-frontend` (6 skills: `antislop`, `-human`, `-layoutmobile`, `-ui`, `impeccable`, `web-design-guidelines`); verdict nonce matches; `rendered_evidence` has 6 entries (typed 50/20 → `$60.00`, 3px focus outline on both inputs, no console errors) |
| `tailwind-2-verified/` | Tailwind variant, Planner (base) | `verified`, attempt 1 | `flow-worker-frontend-tailwind` with `tailwind` and `react` preloaded (13 skills); `flow-verifier-frontend`; nonce matches; 6 `rendered_evidence` entries (click toggles `$12/mo` ↔ `$120/yr` and `aria-pressed`, Tailwind styles computed) |
| `planner-adhd/` | Planner, ADHD, nested parallel branches | `verified`, attempt 1 | `adhd` triggered (open storage design, impact architecture/design/flexibility); `flow-planner-adhd` with `adhd` preloaded; 8 nested branches per Planner dispatch (`parent_tool_use_id` = the Planner, `general-purpose`); `adhd-parallel.json`: waves of 5 and 3 branches overlapping (wall span 9.6 s vs 44.9 s summed, 12.1 s vs 35.6 s); all 8 agent ids in `adhd-result.json`'s `parallel_evidence` match host-log agent ids |
| `frontend-1-planner-draft-blocked/` | defect found | `escalated` | Planner put each command into `check`; `packet` rejected the draft; `save-json` refused to replace `draft.json`: no supported recovery. Fixed (below) |
| `tailwind-1-meaningless-command/` | completion gate, Tailwind preload | `escalated` (correctly) | fixture error: AC3 reused AC2's non-rendering command; Verifier judged it not meaningful and CF refused `end verified`. Preload of `tailwind`/`react` already observed here |

All final dispatches ran on `claude-sonnet-5-5` per the host log; every agent id is distinct; every rerun criterion command exits 0 in the verified runs.

## Defects found and fixed (in `cf.py`/`cfcaps.py`, tested)

1. **Static page classified as full-stack.** `app.js` next to `index.html` counted as backend, so a plain static page would have been routed to `flow-worker-fullstack`. Found by a dry `classify` before the first run. Fix: a `.js/.mjs/.ts` file in the same directory as an `.html` deliverable is frontend (`cfcaps._file_signals`). Test: `test_script_next_to_its_page_is_frontend`.
2. **No recovery from a rejected Planner draft.** `packet` now moves a rejected `<dir>/draft.json` to `<dir>/rejected/draft-<ms>.json` (kept as evidence, like an invalid verdict), so a fresh Planner's draft can be saved. A draft outside the run directory is never moved. Tests: `test_rejected_draft_is_set_aside_so_a_fresh_planner_draft_can_be_saved`, `test_rejection_never_moves_a_draft_outside_the_run_dir`. The fix was live during the ADHD run: its first draft was rejected, set aside (`planner-adhd/run/persist-todo/rejected/`), and a fresh ADHD Planner produced the accepted draft.
3. **Planner template invited the criterion drift.** `templates/planner.md` showed criteria as `{id, text, check}`. It now shows `command` verbatim and forbids moving a command into `check`; the two Planner agents were regenerated. `SKILL.md` describes the re-dispatch.

## Observed, not fixed (recorded)

- Browser tools in the frontend Verifier (`mcp__Claude_Browser__*`) exist only in the desktop app. In a CLI child session the Verifier drove a locally installed headless Edge/Chrome over CDP from Bash, as the prompt allowed. `cf.py` still cannot tell that `rendered_evidence` came from a real browser.
- With a criterion that has no command, CF writes no `check-aN.json`; the command criteria of mixed tasks rest on the Verifier's own reruns (and on this re-check). Changing that is a contract change, not a defect fix.
- `adhd-result.json`'s `parallel_evidence` is the Planner's word; `cf.py` checks only that it is non-empty. Here it was cross-checked by hand against the host log.
- Leads logged Planner tokens as 0 when the count was not reported; host evidence for a re-dispatched Planner keeps only the last occurrence unless `--occurrence` is passed.
