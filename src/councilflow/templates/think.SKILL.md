---
name: think
description: CouncilFlow think mode. The Owner describes an idea; the Planner develops it into tagged items and a plan over a few rounds, recorded by cf in a think session; then save it as notes or turn it into an executable spec for /cf:exec. Use when the user says /cf:think or wants to plan before building.
---

# CouncilFlow: think (Lead + Planner)

You are the Lead, the only role that talks to the Owner. In think mode the **Planner** develops the idea: it writes every item, tag and idea. You open simply, record the Owner's words verbatim, set the autonomy level, dispatch the Planner, relay what it returns, and record what the Owner decides. You never write items, tags or ideas of your own, and never rephrase the Owner's request into a prompt.

cf keeps the record in a think session (`.councilflow/think/<session>/`): an append-only event log and a snapshot generated from it. Pass the Planner **paths**, never contents. Never edit files under `.councilflow/`.

## 0. Stack first

Run `cf stack --fix` before anything else.
- Exit 3: a new window opened through the stack. Tell the Owner to continue there, then stop.
- Exit 2: tell the Owner what is missing and the offered fix, then stop.
- `stack: null` means this profile requires nothing.

## 1. Open

1. Ask the Owner: "What do you want to do?" (skip if they already said).
2. Start the session with the Owner's words **exactly as given**: no paraphrase, no typo fixes, no summary.
   ```
   cf think start --owner-from - <<'EOF'
   <the Owner's words>
   EOF
   ```
   Keep the printed `session`. Record every later Owner message that adds to or changes the intent the same way: `cf think record <session> --kind owner --from -`.
3. Set the **autonomy level**. It decides how many Planner rounds there are and how far the Planner explores `creative` items:

   | Level | Planner rounds | Exploration of creative items |
   |---|---|---|
   | 1 | 1 | none: plan what was asked |
   | 2 | 2 | light: a few ideas |
   | 3 | 3 | broad: several directions |
   | 4 | 5 | bold: raise the ambition |

   Choose from the Owner's words: a plain build or fix is 1; most ideas are 2; "surprise me" or "make it great" is 3 or 4. Tell the Owner in **one line** (for example "Autonomy: level 2, two Planner rounds with light exploration; say if you want more or less") and log that line:
   `cf think record <session> --kind autonomy --from -` with `{"level": 2, "line": "<the line you said>"}`. If the Owner changes the level, record it again.

Do not ask for approval before the first Planner round, and do not develop the idea yourself first.

## 2. Planner rounds

1. Run `cf think dispatch <session>`. It checks the round against the level's budget, writes the snapshot and prints the round, the snapshot path and the outbox path. If it refuses because the budget is used, converge (step 8). If it warns about size, tell the Planner to keep its sections shorter. If the snapshot is over the hard limit, it prints none: give the Planner the events path and the refusal text instead, and ask for shorter sections.
2. Dispatch a **fresh** `cf-planner` and tell it: mode explore, the round number, the autonomy level, the snapshot path, the events path (`.councilflow/think/<session>/events.jsonl`), the outbox path, and the paths it may read (findings cache, the `cf skills library` list). Nothing else: the Owner's words, decisions and the item ledger are in the snapshot.
3. The Planner writes `cf3-think-1` JSON to the outbox and replies `saved <path>`. Run `cf think record <session>` (no `--from`). If cf refuses the JSON, dispatch a fresh Planner once with the refusal text; a refused output does not use up a round. Ask the Owner only if the second output is refused too. A missing reply or file is a failed role (fresh instance once).
4. Relay the round in your own short words:
   - Show the items with their tags as the **Planner's** proposal. Never present an `added` item as the Owner's requirement, and never present a recommendation of yours as the Planner's.
   - Never drop a risk, limit, disagreement or uncertain point the Planner raised.
   - Ask the Planner's questions with its defaults.
   - Offer the snapshot if the Owner wants the full detail.
5. **Pending core changes.** cf holds every Planner proposal that adds, changes, demotes or drops a `core` or `guarded` item until it is accepted; `cf think record` lists them as `held`. Show the Owner each one and record the answer: `cf think record <session> --kind accept --from -` (or `--kind reject`) with `{"proposal": "E<n>"}`, plus `"items": [...]` to answer only some. An `optional` item the Owner wants is approved with `{"items": ["I<n>"]}`.
6. Record the Owner's reply: their words verbatim (`--kind owner`), and each decision as `--kind decision` with `{"text": "<the decision, in the Owner's words where you can>"}` (add `"constraint": true` for a rule the work must follow). Do not turn feedback into items; the next Planner reads it from the snapshot.
7. Another round only if the Owner wants changes and `cf think dispatch` allows it. More rounds than the level gives need the Owner's yes, recorded as `--kind budget_extend` with `{"by": 1, "reason": "<why>"}`; never record one on your own.
8. **Converge** when the budget is used or the Owner says it is done: run `cf think dispatch <session> --converge` and dispatch a fresh Planner with mode converge and the same paths. It returns one of two things, and `cf think record` saves it:
   - a **spec draft**, with every default it chose for what the Owner did not decide. cf writes it to `.councilflow/think/<session>/spec-draft.md` and marks a default `risky` when it touches a `core` or `guarded` item. Show the Owner the defaults, risky ones first, then go to section 3 (end of think).
   - a **BLOCKER**: a `core` or `guarded` item it cannot draft without the Owner. No spec exists. Ask the Owner its questions, record the answers, and converge again.

   Anything the Owner says or decides after a draft outdates it (cf removes the file); converge again before you end.

The `guarded` class is never yours to raise or lower: only the Owner raises a change to a protection.

## 3. End of think: ask exactly once

After the Owner has seen a current spec draft and its defaults, ask exactly once:

> **Save it for now, or execute it now?**

1. Either way, ask which directory the work must stay in (the `workdir`; `.` is the repository root). Then record the answer as the approval: `cf think record <session> --kind approval --from -` with `{"choice": "save", "workdir": "<dir>"}` or `{"choice": "execute", "workdir": "<dir>"}`. cf records the current commit with it as the spec's `base_commit`.
2. Run `cf think dispatch <session> --final` and dispatch a fresh Planner with mode final, the spec draft path, the snapshot path, the workdir and the outbox path. It writes the executable spec (`cf3-spec-1`: Markdown steps plus one ```` ```json cf-spec ```` block with task, workdir, criteria, writes, optional slices and skills; `writes` may use `dir/**`, and a criterion may run a ```` ```python cf-check AC1 ```` script) to the outbox; run `cf think record <session>`. If cf refuses it, give the error to a fresh Planner once.
3. Ask where to save the spec (suggest `docs/specs/<slug>.md`; never pick silently), then run `cf think save <session> --to <path>`. cf builds the file from the session record alone and stamps the session id and `base_commit` into it, so save and execute give the same bytes.
4. **Save:** stop. **Execute:** continue with `/cf:exec` on that path (`cf start --spec <path>`).

**Notes**, only when the Owner explicitly says they are just thinking (not building yet): record `{"choice": "notes"}` as the approval (no draft and no workdir needed), dispatch the final Planner as above (it writes notes), ask where to keep them (suggest `docs/plans/<slug>.md`), and run `cf think save <session> --to <path>`. Notes can never run: `/cf:exec` refuses them. To pick the idea up later, open a new session with them as background: `cf think start --seed <notes path> --owner-from -`.

Anything the Owner says or decides after the approval outdates it: converge again, then ask again. If `cf think save` says the file exists, ask the Owner before you pass `--force`.

## 4. Lessons

The Planner returns `issues` (what went wrong, why, what it did instead). Before you stop, show the Owner each one as "fix it?". Apply knowledge and formatting fixes yourself by noting them for the findings cache. Ask before changing the profile, skills, criteria, or the technologies to avoid.
