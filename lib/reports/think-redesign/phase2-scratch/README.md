# Phase 2 scratch session: "website for councilflow" (2026-12-15)

Acceptance run for the think/exec redesign phase 2 (role swap), in a throwaway clone of this branch.
Lead: the main session following `think.SKILL.md`. Planner: two fresh subagents given the installed `cf-planner`
prompt (`role_prompt("planner")`), each writing `cf3-think-1` JSON to the outbox and replying `saved <path>`.
**The Owner replies (E4, the accepts E5/E6 and decision E7) were scripted by the implementer, not the real Owner.**

| Check | Result |
|---|---|
| 2 Planner rounds | E3 (round 1), E8 (round 2), both recorded from the outbox with no `--from` |
| Owner words unaltered | E1 and E4 are byte-identical to the input (checked in Python) |
| Added items carry trace + absence | I2 (the only `added` item) has both; cf refuses an `added` item without them |
| No Lead-authored items | items appear only in `proposal` events; no Lead event carries items |
| Core hold | E3's core item I1 stayed pending until accept E5; round 2 promoted the Owner-approved I2/I3 to `core`, held as pending (E8) |

Observed: the snapshot crossed the soft limit (~1,600 estimated tokens) after a single real round. After the
Lead passed on the warning, round 2 came back at ~1,490.

Files: `events.jsonl` (the record), `session.json`, `snapshot.md` (after round 2; paths made repo-relative).
