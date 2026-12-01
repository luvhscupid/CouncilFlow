I couldn't build the tip calculator: the run stopped at the planning step and no Worker or Verifier ever ran. `index.html`, `style.css` and `app.js` don't exist. I closed the run with `CF end tip escalated`.

**What blocked it**
1. The first Planner rewrote the pinned criteria. It replaced the `command` fields on AC1 and AC2 with its own `check` text, so `CF packet` rejected the draft (criteria differ from the pinned baseline).
2. I sent the error to a fresh Planner, and its draft has the criteria exactly as pinned. But `CF save-json` refused to save it, because `.councilflow/v2/tip/draft.json` can only be written once. CF has a re-do path for an invalid Verifier verdict but none for a Planner draft, so `CF next` still asks for a plan and there is no supported way to give it one.

The only ways forward were to delete `draft.json`, save under another name, or edit the draft myself. You told me not to work around blockers, so I stopped.

**What the run directory proves**
- **Done:** the criteria were pinned from `owner-criteria.json`, copied as-is. The task was classified as `frontend` from the three files. ADHD did not fire because the owner specified the approach. Preflight passed: headroom, the semantic router and codebase-memory were all up, after I indexed the repo.
- **Planner:** it is resolved as `flow-planner`, and both Planner dispatches are logged (about 31k tokens in total).
- **Planner evidence is not reliable:** host evidence says the Planner ran as `claude-sonnet-5-5` with no preload expected. But there is only one evidence file and I didn't pass `--occurrence`. It may describe either Planner dispatch, so I can't say which one it shows.
- **Not proven:** no packet, Worker report, command check, Verifier dispatch or verdict exists. AC1, AC2 and AC3 are all unverified. The rejected first draft is still in `draft.json`.

**How to unblock (your call)**
- Change CF so a Planner draft that failed `packet` can be replaced, the way an invalid verdict can.
- Or allow a one-time manual removal of `tip/draft.json`.

The corrected draft is ready to save in either case: `<home>\AppData\Local\Temp\claude\a2169358e42a99a9\35396950-59f0-46cf-853e-e16326af1ea9\scratchpad\planner2.json`. I'd also tighten the Planner prompt so it never rewrites the pinned criteria.

`.councilflow/` is untracked and nothing is committed.
