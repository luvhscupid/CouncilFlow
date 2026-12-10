---
name: brief
description: "Turn a vague request into a CouncilFlow-ready task: objective, files, constraints and criteria JSON. Invoke with /councilflow:brief <request>."
argument-hint: "<vague request>"
disable-model-invocation: true
---

# CouncilFlow brief

Request: **$ARGUMENTS** (if empty, ask the user for it and stop).

Produce text only. Do not implement, edit or write files, dispatch roles or run `cf.py start`.

## 1. Orient (read-only)
- Use Codebase Memory first (`search_graph`), then confirm load-bearing facts with Read or Grep.
- Ask the user only when the goal, scope or success is unclear.

## 2. Output
1. **Objective**: the real problem and the wanted result.
2. **Files**: the paths the task is expected to touch.
3. **Constraints**: what must not change.
4. **Criteria**: one JSON block, exactly what `cf.py start --criteria` reads: a bare list of `{"id","text","command"}`, plus an optional integer `timeout` (1 to 3600 seconds, default 120) only when a command needs longer than the default; no other keys. Write 2 to 6 observable criteria with unique ids, every one with a command that should fail before the change.
5. **Why each fails today**: after the JSON block, outside it, one line per criterion id.

Command rules:
- Commands run from the repo root through the platform shell (cmd.exe on Windows, so single quotes do not group arguments).
- A command that can exit 0 without the change (for example one that finds no tests) is not acceptable.
- Never describe a command as run or observed failing unless it was.

## Example
For "slugs break on odd titles", in a repo with a `slug.py` module:

```json
[
  {"id": "AC1", "text": "an empty title gives an empty slug", "command": "python -c \"from slug import slugify; assert slugify('') == ''\""},
  {"id": "AC2", "text": "punctuation and spaces collapse to one hyphen", "command": "python -c \"from slug import slugify; assert slugify('a, b?') == 'a-b'\""}
]
```

- AC1 fails today because (assumed for this example) `slugify('')` raises instead of returning an empty string.
- AC2 fails today because (assumed for this example) punctuation is kept in the slug.
