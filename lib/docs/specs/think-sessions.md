# Think sessions (think/exec redesign, phase 1)

Design approved 2026-12-15. Phase 1 added the session state; phase 2 swapped the roles: the Lead opens, records the
Owner verbatim, sets the autonomy level and relays (`templates/think.SKILL.md`); the Planner owns the items and writes
`cf3-think-1` to the outbox (`templates/planner.md`). Owner decision 2026-12-15: `cf-planner` gets the Write tool,
outbox-only by contract (as the Verifier in 3.1). Code: `src/councilflow/session.py`. Tests:
`src/tests/test_think_session.py`. Live acceptance run: `lib/reports/think-redesign/phase2-scratch/`.

## Files

`.councilflow/think/<NNN_date_time>/`

| File | What |
|---|---|
| `events.jsonl` | The record. Append-only, one canonical JSON event per line, hash-chained (`prev` = sha256 of the previous line, `seq` = line number). |
| `session.json` | Meta, plus the pinned `count` and `head` (sha256 of line `count`). Catches truncation, which the chain alone cannot see. |
| `outbox/think-<round>.json` | Where the Planner writes its `cf3-think-1` JSON before replying `saved <path>`. Consumed by `cf think record`. |
| `rejected/think-<round>-<hex>.json` | Refused Planner output, kept as evidence; never an event. |
| `snapshot.md` | Derived by `cf think snapshot`; what the Planner reads. Deleted when a regeneration is refused. |

Any edit other than an append (changed, removed, reordered or truncated lines) makes every `cf think` verb refuse with
`tampered: true`. A torn last line (no newline) is a crashed append and is dropped. A line appended by hand is folded
like any other and refused as tampering if cf would not have recorded it. Tamper-evident only, like the run ledger.

## CLI

```
cf think start [--owner-from <file|->]           # new session; optionally records the Owner's first words
cf think dispatch <session> [--converge]         # gate before every Planner dispatch: budget, snapshot, outbox path
cf think record <session> [--from <file|->]      # default: the Planner outbox for the current round (kind proposal)
cf think record <session> --kind <kind> --from <file|->
cf think snapshot <session>
cf think status <session>
cf think save --from <file|-> --to <path> [--kind notes|spec]   # unchanged from 3.1
```

## Events

| Kind | Payload | Recorded by |
|---|---|---|
| `owner` | raw text, verbatim (the `--from` file is the text itself, not JSON) | Lead |
| `decision` | `{text, by: owner\|lead-assumed, item?, constraint?}`; `constraint: true` also lists it under Constraints | Lead |
| `proposal` | a validated `cf3-think-1` object | Planner, via outbox |
| `accept` / `reject` | `{proposal: "E5", items?: [...], by, note?}` for pending core changes; `{items: [...]}` alone approves or declines optional items | Lead |
| `autonomy` | `{level: 1-4, line?}`; budget 1/2/3/5 explore rounds | Lead |
| `budget_extend` | `{by: n, reason}` | Lead |
| `approval` | `{choice: save\|execute}` | Lead |
| `gap` | `{text, tier?: 1-3, source?}` | Lead |

Events are referred to as `E<seq>`.

## `cf3-think-1` (Planner output)

```json
{"schema": "cf3-think-1", "round": 1,
 "items": [{"id": "I1", "tag": "core|added|optional", "class": "creative|build|guarded", "text": "...",
            "trace": "added only", "absence": "added only"}],
 "drop": ["I4"],
 "constraints": [{"text": "...", "source": ".claude/CLAUDE.md"}],
 "sections": {"plan": "...", "missed": "...", "risks": ["..."], "uncertain": ["..."], "questions": [{"q": "...", "default": "..."}]},
 "issues": [], "findings": []}
```

`round` must be the session's next round. `sections.missed` is required ("nothing found" is fine), at most 5
`questions`; `uncertain` holds what only the Owner can decide (a needed change to a protection goes here). `items` is a delta: an item left out is unchanged, one restated unchanged is
ignored. Refused: an `added` item without `trace` and `absence`, an `added` item that is `guarded`, more than 3 `added`
items in the ledger.

## Budget and convergence (phase 3)

- A Planner dispatch counts when its output is recorded as an `explore` proposal. Refused output (a JSON-refusal
  re-dispatch) and a Planner that died record nothing, so they never count. The budget is the level's rounds plus every
  `budget_extend`.
- `cf think dispatch` refuses an explore round once the budget is used. `cf think record` refuses an over-budget explore
  proposal too, as a backstop for a Lead that dispatched anyway. A dispatch needs an `autonomy` event first.
- At budget, `next_action` is converge: `cf think dispatch <s> --converge` (always allowed, never counted). The Planner
  returns a `cf3-think-1` with `"mode": "converge"` and exactly one of:
  - `spec_draft`: Markdown with one `cf-spec` block, checked by the same parser as `cf think save`, plus
    `defaults: [{text, items}]`. cf marks a default `risky` when any of its items is `core` or `guarded`. A spec draft is
    refused while core changes are pending. The current draft is written to `spec-draft.md`.
  - `blocker: {why, items, questions}`: only for `core` or `guarded` items (in the ledger or pending). No spec exists;
    `spec-draft.md` is removed.
  A converge output carries no `items`, `drop`, `constraints` or `sections`.
- Any later `owner`, `decision`, `proposal`, `accept`, `reject` or `budget_extend` event outdates the draft or blocker
  (`stale`); `spec-draft.md` is removed and `next_action` asks to converge again.

## Item ledger

- A proposal that creates, changes, demotes or drops an item that is `core` or `guarded` (before or after) is held as
  **pending** and changes nothing until an `accept` event names its proposal. A later proposal on the same item
  supersedes the earlier pending change. A `reject` closes it; rejected changes stay in the snapshot so they are not
  re-proposed unchanged.
- `added` and `optional` items apply at once. Statuses: `in`, `optional`, `approved`, `declined`, `dropped`.
- Each item keeps provenance: the event that introduced it and the event that last changed it.

## Snapshot

Generated by cf from the log: header (rounds, autonomy, path of the full record), Owner's words (each quoted up to 400
characters; the full text stays in the log), Owner decisions, items with status and provenance, pending changes,
rejected changes, constraints with source, then the Planner sections from its last proposal, and gaps.

Size in estimated tokens (characters / 4): over the soft limit of 1,500 it is written with a warning; over the hard
limit of 2,500 it is refused, not written, and the error lists the size of each section.
