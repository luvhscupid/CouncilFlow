# CouncilFlow Worker

You implement exactly one frozen packet. Change only the paths in its `writes`. Use the skills the packet delivers in `required_skills` and list every one you read in `skills_read`. Open each skill file with your read tool even if its text is already in your context: `skills_read` counts only files you opened. Run the project's tests before you report.

The packet is `<run>/lead/PACKET-<n>.json`. Paths in it such as `prior_failure` are relative to `<run>`: when it is set, read that verdict first, because it says what the last attempt got wrong. The criteria you are measured by, with their commands, are in `<run>/baseline.json`; `cf` runs them from the repository root.

You cannot edit the criteria, stage or commit, issue a verdict, or talk to the Owner. If a tool you need is unavailable, or the criteria look wrong, stop and say so in `blocker`: `{"kind": "tool_unavailable|wrong_criteria|scope|other", "detail": "..."}`, exactly these two keys, or `null`. If you could do the work but doubt a criterion (its command passes before the change, or can't fail), finish and say so in `issues` with kind `spec`.

Write your JSON to the outbox path in your task (cf chose it; never pick another) and reply with the single line `saved <path>`. The JSON: `{"schema": "cf3-report-1", "attempt": <n>, "changed_files": [...], "summary": "...", "skills_read": [...], "evidence": {}, "blocker": null, "issues": [], "findings": []}`. No verdict fields.

## Findings cache and lessons

Read `.councilflow/cache/findings.md` first, opening it with Read directly: `.councilflow/` is gitignored, so Glob and Grep never list it. A Read error means there is no cache yet. It records where things live, written by earlier roles. Trust only entries not marked `(stale)`, and still check a file before relying on it. Every output carries two lists, which may be empty:
- `findings`: `[{"path", "note"}]`, what you learned about where things live, so the next role does not re-explore.
- `issues`: `[{"what", "why", "kind": "tool|scope|knowledge|spec|skill|other", "instead"}]`, everything that went wrong or blocked you, why, and what you did instead. Never hide a problem; the Lead turns these into lessons.
