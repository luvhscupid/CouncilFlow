# 03 — Skills and the Installer

## 1. Core vs. skills

| Layer | Contents | Maintained by |
| :--- | :--- | :--- |
| **Core** | Roles, state machine, pin/nonce, command check, scope gate, dispatch, retry/escalate, preflight, pause/resume, checkpoint, installer | CouncilFlow |
| **Skills** | Methodology, domain rules, optional evidence requirements, tools/MCPs they need | User, community, optional CouncilFlow packs |
| **Profile** | Which skills go to which role, which are required, strictness | User (written by `cf init`, editable by hand) |

The core ships **zero** third-party skills. It ships one tiny built-in reference skill, `cf-criteria-discipline` (how to write command criteria and report honestly), so a fresh install can complete a trivial task.

Skills are never new roles. They decorate Planner, Worker and/or Verifier (and the Lead, for `context` plugins).

## 2. Two files, two jobs

The plans disagreed here (Grok: one profile file, skills untouched; Gemini: a `skill.json` per skill). Both are kept, each for what it is good at.

### 2a. `skills-profile.json` — the user's choices (required)

Location: `~/.councilflow/skills-profile.json` (global, default) with an optional repo override `.councilflow/skills-profile.json` (merge rule: repo keys replace global keys per role).

```json
{
  "schema": "cf-skills-profile-1",
  "strict_pins": false,
  "profile": "standard",
  "roles": {
    "lead":     { "skills": [], "context": [{"id": "headroom", "required": false}], "model": "opus" },
    "planner":  { "skills": ["writing-plans"], "mcps": ["codebase-memory"], "model": "sonnet" },
    "worker":   {
      "skills": [{"id": "karpathy-guidelines", "required": true}, "tdd"],
      "conditional": [
        {"when_category": "frontend", "skills": ["frontend-design"]},
        {"when_keyword": "tailwind", "skills": ["tailwind"]}
      ],
      "mcps": ["codebase-memory"],
      "model": "sonnet"
    },
    "verifier": {
      "skills": ["adversarial-reviewer"],
      "conditional": [{"when_category": "frontend", "skills": ["browser-verification"]}],
      "model": "opus"
    }
  },
  "skipped_recommendations": []
}
```

- A bare string means `{"id": …, "required": false}`.
- `profile`: `minimal` | `standard` | `strict` (strict turns on the mutation probe and `strict_pins`).
- `model` values are passed to the adapter; hosts that can't set per-role models record that in `host.json` and the field becomes advisory.

### 2b. Skill sidecar — what a skill needs (optional)

Any existing `SKILL.md` works as-is. A skill *may* add a sidecar `councilflow.json` next to its `SKILL.md` (or a `councilflow:` block in frontmatter) to tell the workflow more:

```json
{
  "schema": "cf-skill-1",
  "roles": ["worker"],
  "category": ["frontend", "ui"],
  "requires": { "cli": ["npx"], "mcp": ["playwright"] },
  "evidence_keys": ["screenshot_path"],
  "conflicts": ["other-ui-skill"]
}
```

Without a sidecar the skill is delivered and acknowledged, but has no evidence keys and no declared tool requirements. Community skills therefore work on day one; skill authors can opt into stronger checks.

## 3. `cf init` — the installer interview

Runs from the shell (`cf init`) or inside a host (`/councilflow:init`). Deterministic; no LLM-based matching. Interview-style, short, re-runnable.

**Step 1 — Detect.** Hosts installed (`~/.claude/`, `~/.codex/`, `~/.cursor/`, `~/.gemini/`, `~/.config/opencode/`), Python interpreter, existing profile.

**Step 2 — Discover.** Scan `~/.agents/skills/`, `~/.claude/skills/`, `~/.claude/plugins/`, `~/.cursor/skills/`, `~/.gemini/skills/` and repo-local equivalents. Parse `SKILL.md` frontmatter (`name`, `description`) and any sidecar. Read MCP configs to list configured servers.

**Step 3 — Overlap and conflict check.**
- *Duplicate*: same skill name in two locations → say which one the target host will actually load.
- *Overlap*: two or more skills for the same role sharing category tags or keyword stems in name/description (e.g. three "UI design" skills on the Worker) → warn: more context, possibly contradicting rules; pick a primary or keep all.
- *Conflict*: a sidecar `conflicts` entry matches another chosen skill → refuse the combination unless the Owner overrides explicitly.

**Step 4 — Interview (4–5 questions, defaults offered).**
1. Global or this repo only?
2. What kind of work? (backend / frontend / mixed / infra / docs / other) — drives suggested role mapping.
3. Role mapping: discovered skills grouped by suggested role; include / skip / reassign / mark required.
4. Optional tools: codebase search/memory (suggested for repos > ~50 files), context compression (explained as optional — `cf resume` already handles long runs).
5. Strictness: minimal / standard (recommended) / strict.

After the interview it briefs the user in plain words: what was added, what was skipped and why, what is missing on this host and how to install it.

**Step 5 — Write and verify.** Write `skills-profile.json`, generate host adapter files (`04-host-portability.md`), run `cf doctor` (< 2 s).

## 4. How the workflow enforces chosen skills

No tool can force a model to obey every line of a skill. What 3.0 enforces deterministically is **delivery, acknowledgement, required tools, and declared evidence** — and it says honestly which of those are checks and which are advice.

1. **Snapshot** — `cf start` resolves the profile into `skills-snapshot.json`. The skill set can't drift mid-run.
2. **Bind** — `cf packet` resolves base + conditional skills for this attempt and writes `required_skills: [{id, path, delivery}]` into `packet-aN.json`. The Lead never has to remember skill names; the Owner never copy-pastes them.
3. **Deliver** — per host:
   - Claude Code: role agents preload profile skills through `skills:` frontmatter; conditional skills are listed as paths the role must read first.
   - Codex / Cursor / Gemini / OpenCode: skill paths (or short inlined bodies) go into the dispatch prompt via the packet.
4. **Acknowledge** — if `required_skills` is non-empty, `report-aN.json` must list `skills_read`; a missing required id makes the report invalid (`cf next` → `invalid_report`). This is a structural check, not proof of quality.
5. **Evidence keys** — if an active skill's sidecar declares `evidence_keys`, the report or verdict must contain them before `end verified`. No sidecar → no extra keys.
6. **Verifier** — receives `required_skills` and judges observable outcomes against them. Its judgement on skill application is advisory unless the profile is `strict`.

Required tools missing at preflight or mid-run → pause (`02-architecture.md §4`).

## 5. Failure modes prevented

| Failure | Prevention |
| :--- | :--- |
| Agent forgets a methodology | Packet binding + `skills_read` check |
| Owner copy-pastes skills between chats | Profile is durable global/repo state |
| Required tool missing mid-run | Preflight + `PAUSED` + fix offer |
| Contradictory methodologies loaded | Installer conflict/overlap check |
| Core bloat from every domain | Skills live outside core |
| Users with 0 skills can't run | Built-in reference skill; 4-role skeleton runs with an empty profile |

## 6. From 2.x capabilities

`capabilities.json` + resolve/pin/lock was a working prototype of "declare → resolve → block". 3.0 keeps the idea, makes the list user-owned, and turns blocking into pausing. The 21 old capabilities become an optional "2.x-like" recommended profile that `cf init` can offer to users who want the old behaviour.
