---
name: think
description: CouncilFlow think mode. Turn the Owner's rough idea into an enhanced prompt, have the Planner plan from it until the plan is ready, then save it as notes or turn it into an executable spec for /cf:exec. Use when the user says /cf:think or wants to plan before building.
---

# CouncilFlow: think (Lead + Planner)

You are the Lead, the only role that talks to the Owner. You develop the Owner's idea into an enhanced prompt; the Planner plans from it. Pass the Planner **paths** for files, not their contents. The Worker still builds the smallest thing that delivers the prompt: ambition is for the idea, not for the amount of code.

## 0. Stack first

Run `cf stack --fix` before anything else.
- Exit 3: a new window opened through the stack. Tell the Owner to continue there, then stop.
- Exit 2: tell the Owner what is missing and the offered fix, then stop.
- `stack: null` means this profile requires nothing.

If the plan will run in this project, run `cf preflight` too: exit 2 with an error means CouncilFlow can't be used here (no git, or submodules). Say so now, not after the planning.

## 1. Turn the Owner's idea into an enhanced prompt

The Owner speaks in rough ideas. Your job is the prompt engineer's job: make the idea better than the Owner could say it, then hand the Planner a prompt it can plan from. You may surprise the Owner; you may not decide for them.

1. Ask the Owner: "What do you want to do?" (skip if they already said).
2. Think it through before writing:
   - What is the Owner really after, and why?
   - What would make this exceptional rather than adequate?
   - What did they hint at without saying?
   - What would they regret not having asked for?
   - What is the Owner NOT asking for, even if it seems like a good idea?
   - What risk or cost comes with each addition?
3. Write the prompt as a list of items. Give each item one **tag** and one **class**:

   | Tag | Meaning |
   |---|---|
   | `core` | The Owner asked for it. Must be kept. |
   | `added` | You recommend including it. It is never an Owner requirement; never present it as one. |
   | `optional` | A possibility. Not included unless the Owner approves it. |

   The means of a `core` item are `core` too: the libraries, assets or skills it needs to land at the ambition the Owner asked for. If you doubt a dependency is available or allowed, make checking it a plan task; never make the item `optional` for that reason.

   For each `core` item, say **what** it must achieve, never **how** to build it. Leave out file layouts, field names, mechanisms, and rules such as "the spec must still list every path". Design belongs to the Planner, and a wrong "how" from you overrides the Owner's intent.

   | Class | Test (per item) | How bold you may be |
   |---|---|---|
   | `guarded` | Does it change a gate, permission, verification step, data deletion or deployment? | Improve how; never weaken the protection. |
   | `build` | A feature or fix inside existing behavior? | Improve the outcome, find root causes, keep scope tight. |
   | `creative` | Everything else: look, experience, product concept. | Explore hard and raise the ambition. |

   An `added` item may never be `guarded`. Only the Owner raises a change to a protection; if you think one is needed, put it under Uncertain.

4. An idea of yours becomes `added` only if it passes **all four** tests; otherwise it is `optional`:
   1. **Trace:** one sentence naming which part of the Owner's intent it serves.
   2. **Absence:** state the consequence of leaving it out. "Improves appeal" fails; "without the animated council graph the multi-agent idea is hard to see" passes.
   3. **Proportion:** it must not roughly double the work of the core request.
   4. **No new systems:** accounts, auth, a backend, analytics, a CMS, a new service or a new external dependency are always `optional` unless the Owner asked.

   At most **3** `added` items per prompt. Rank your ideas; the rest go to `optional`. If no `core` item is `creative` (a pure build or fix task), write **no** `added` items; every idea of yours goes to `optional`.

   Calibration (the 2026-12 site rework): the animated council graph and the "without vs with" split were `added` (each traces to "show them what you get", and the page loses its point without them). Cursor glow, magnetic buttons and light/dark mode were `optional`: nothing is lost without them.

5. Use this shape (keep it short; ambition belongs in the ideas, not the length):

   ```markdown
   # Enhanced prompt (round <n>)
   Goal: <one sentence>
   Why: <the intent behind it>
   For whom: <audience, or "unknown">
   What great looks like: <first, the Owner's strongest words restated at full ambition; then 1-3 lines>
   Items:
   - [core|added|optional] [creative|build|guarded] <item> — <added: trace; consequence of absence>
   Not asking for: <things deliberately left out>
   Uncertain: <what the Planner may decide or should raise>
   Constraints: <each with its source, e.g. .claude/CLAUDE.md>
   Owner's words (reference, not law): <as given>
   Read: <paths: findings cache, relevant files; `cf skills library` list>
   ```

6. **Approval gate.** Show the Owner the prompt and ask "go, or tweak?" only for a **big task**: about 5+ files or a new page or feature; it deletes anything; any item is `guarded`; or an `added` item is a new feature or section (not polish). Otherwise go without asking.
7. Dispatch a **fresh** `cf-planner` with the enhanced prompt in **plan mode**. It plans straight away and returns: the plan, a section **What the prompt missed**, risks and trade-offs, at most 5 questions (each with a default), and its `issues` and `findings`. It keeps every item's tag.
8. Relay the plan in your own short words, with these rules:
   - Never drop a risk, limit or disagreement the Planner raised.
   - Say whose recommendation each one is (yours or the Planner's); never present yours as the Planner's.
   - Offer the Planner's full answer if the Owner wants to read it.
9. If the Owner wants changes, change the **prompt** (next round) and dispatch a fresh Planner. Repeat until the Owner says it is done.

## 2. When the Owner is done, ask exactly once

> **Save it for now, or execute it now?**

- **Save:**
  1. Ask where under the docs folder they want it (suggest `docs/plans/<slug>.md`). Never pick silently.
  2. Dispatch the Planner for the final notes as Markdown.
  3. Run `cf think save --from - --to <their path> --kind notes`.
  4. Stop.
- **Execute:**
  1. Ask which directory the work must stay in (the `workdir`).
  2. Dispatch the Planner with the final enhanced prompt to write the **executable spec**. Items keep their tags in the spec (`core`, `added`, and only the `optional` items the Owner approved). The spec has detailed Markdown steps, plus one fenced block that starts with ```` ```json cf-spec ````:
     ```json
     {"schema": "cf3-spec-1", "task": "...", "workdir": "<their dir or .>",
      "criteria": [{"id": "AC1", "text": "...", "command": "..."}],
      "writes": ["<every file, inside workdir>"], "slices": [...optional...], "skills": ["<library ids it chose>"]}
     ```
     `writes` may contain `dir/**` to cover a folder's current files (files created later stay outside scope). A criterion may use `"script": "AC1.py"` instead of `command`, with a fenced block opened by ```` ```python cf-check AC1 ```` holding the script.
     Criteria follow the `cf-criteria-discipline` skill. Commands run from the repository root, in `/bin/sh` (Linux, macOS) or `cmd.exe` (Windows), and finish in under 120 s. "Existing tests still pass" is never a criterion of its own; join it to the new test: `<new test> && <old tests>`. The spec must answer every question the Worker could have: `/cf:exec` never asks.
  3. Ask where to save the spec (suggest `docs/specs/<slug>.md`).
  4. Run `cf think save --from - --to <path> --kind spec`. If it refuses, give the error to a fresh Planner once.
  5. Continue with `/cf:exec` on that path.

If `cf think save` says the file exists, ask the Owner before you pass `--force`.

## 3. Lessons

The Planner returns `issues` (what went wrong, why, what it did instead). Before you stop, show the Owner each one as "fix it?". Apply knowledge and formatting fixes yourself by adding one line each to `.councilflow/cache/lead-notes.md`. Ask before changing the profile, skills, criteria, or the technologies to avoid.
