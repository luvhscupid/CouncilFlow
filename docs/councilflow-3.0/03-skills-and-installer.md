# 03 — Skills and the Installer

## 1. Core vs. skills

| Layer | Contents | Maintained by |
| :--- | :--- | :--- |
| **Core** | Roles, state machine, pin/nonce, command check, scope gate, dispatch, retry/escalate, preflight, pause/resume, checkpoint, installer | CouncilFlow |
| **Skills** | Methodology, domain rules, optional evidence requirements, tools/MCPs they need | User, community, optional CouncilFlow packs |
| **Profile** | Which skills go to which role, which are required, strictness | User (written by `cf init`, editable by hand) |

The core ships **zero** third-party skills. It ships one tiny built-in reference skill, `cf-criteria-discipline` (how to write command criteria and report honestly), so a fresh install can complete a trivial task.

Skills are never new roles. They decorate Planner, Worker, Verifier **and the Lead**. The Lead always has a skill slot; the recommended default profile pre-fills it with `codebase-memory`, `codebase-design` and `improve-codebase-architecture` for the `FINALIZE` stage (`12-owner-additions.md` OD-1). They remain user-owned profile entries, not core capabilities.

## 2. Two files, two jobs

The plans disagreed here (Grok: one profile file, skills untouched; Gemini: a `skill.json` per skill). Both are kept, each for what it is good at.

### 2a. `skills-profile.json` — the user's choices (required)

Location: `~/.councilflow/skills-profile.json` (global, default) with an optional repo override `.councilflow/skills-profile.json`.

**Merge rule (global + repo), applied per role:**
- Scalars (`model`, `profile`, `strict_pins`, `mutation_probe`): repo value replaces global.
- Lists (`skills`, `mcps`, `context`, `conditional`): **union by `id`**, repo entry wins on conflict (e.g. repo can flip `required`).
- Removing a global item in one repo: list it in that role's `exclude: ["id", …]` in the repo file.
- `cf skills explain <id>` shows which file each resolved entry came from. The merged result is what `cf start` snapshots.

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
- `profile`: `minimal` | `standard` | `strict` is only a **preset** for two independent switches, `mutation_probe` (D2) and `strict_pins` (D4). `strict` turns both on by default; either can be set explicitly and the explicit value wins.

**Who decides the task category, and when** (for `when_category` / `when_keyword`):

```text
cf start ── provisional categories from task text (routes.json keywords)
   │         → Planner gets planner-role conditional skills from these
Planner ── proposes `writes`, may add categories (one-line reason each)
   │
cf packet ── final categories = provisional ∪ path tags from `writes` (e.g. *.tsx, tailwind.config.* → frontend) ∪ additions
          ── resolve conditional skills for Worker/Verifier · packet-scoped preflight for their tools (may pause)
          ── freeze packet → dispatch Worker
```

Nobody may remove a category `cf` assigned. Worker and Verifier conditional skills are therefore fixed at `cf packet`, before the Worker starts; a retry re-runs this step against the new packet. Categories are recorded in the packet with their source, so the Verifier and the ledger see exactly which conditional skills fired and why.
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
  "conflicts": ["other-ui-skill"],
  "contract": ">=1,<2",
  "trust": "community",
  "implements": null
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

No tool can force a model to obey every line of a skill. What 3.0 enforces deterministically is **delivery, acknowledgement, required tools, and declared evidence** — and it says honestly which of those are checks and which are advice:

| Guarantee | Can CouncilFlow enforce it? | How |
| :--- | :--- | :--- |
| Selected skill is **delivered** to the role | Yes, structurally | Packet binding + host delivery |
| Required skill is **acknowledged** | Yes, structurally — but the acknowledgement is self-reported | `skills_read` in the report |
| Skill methodology is **followed** | Only through observable evidence + independent judgement | Declared evidence keys checked by `cf`; artifacts inspected by the Verifier |

**Product language rule:** docs, release notes and `cf` output say "delivered" and "acknowledged", never "applied" or "enforced", unless a skill's declared evidence was checked. A self-reported acknowledgement is never presented as proof of application.

1. **Snapshot** — `cf start` resolves the profile into `skills-snapshot.json`. The skill set can't drift mid-run.
2. **Bind** — `cf packet` resolves base + conditional skills for this attempt and writes `required_skills: [{id, path, delivery}]` into `packet-aN.json`. The Lead never has to remember skill names; the Owner never copy-pastes them.
3. **Deliver** — per host:
   - Claude Code: role agents preload profile skills through `skills:` frontmatter; conditional skills are listed as paths the role must read first.
   - Codex / Cursor / Gemini / OpenCode: skill paths (or short inlined bodies) go into the dispatch prompt via the packet.
4. **Acknowledge** — if `required_skills` is non-empty, `report-aN.json` must list `skills_read`; a missing required id makes the report invalid (`cf next` → `invalid_report`). This is a structural check, not proof of quality.
5. **Evidence keys** — if an active skill's sidecar declares `evidence_keys`, the report or verdict must contain them before `end verified`. No sidecar → no extra keys. Evidence keys are a **hard completion gate only for skills marked `required`**. For an optional skill that was delivered, missing evidence keys are recorded as a gap and shown to the Verifier and in the final summary, but do not block `verified`. A skill that was never delivered (optional and unavailable, or its condition didn't fire) contributes no keys at all — an optional skill can never silently become a mandatory gate. Where an evidence key names a file (e.g. `screenshot_path`), `cf` checks that the file exists inside the run dir or repo and records its hash; the Verifier inspects it.
6. **Verifier** — receives `required_skills` and judges observable outcomes against them. Whether that judgement gates completion is its own setting, **`skill_verification`**, separate from `mutation_probe` and `strict_pins` and not tied to the `strict` preset:
   - `evidence` (default) — `cf` gates on declared evidence keys of required skills (step 5); the Verifier's skill notes are advisory and shown in the summary.
   - `verifier` — additionally, the verdict must contain one `skill_assessments` entry per required (non-overridden) skill: `followed: yes | no | not_observable` with basis and evidence refs; PASS is refused if any is `no`; `not_observable` is allowed and listed.
   Documented guarantees follow the setting in force: with `evidence`, "methodology checked" is claimed only for skills whose evidence keys were checked.

Required tools missing at preflight or mid-run → pause (`02-architecture.md §4`).

## 4b. Replaceable role implementations (proposal — pending D11)

The four roles are **canonical contracts**: what goes in (packet, evidence paths), what comes out (report, verdict schemas), and what authority each has. *How* a role does its job is replaceable.

```text
Canonical Worker contract  (input: packet-aN.json · output: report-aN.json · authority: none over verdicts)
   ├── Standard Worker     (built-in template)
   ├── TDD Worker          (community)
   ├── Frontend Worker     (community)
   └── Custom Worker       (the Owner's own)
```

**Mechanism — deliberately thin:**
- A role implementation is a skill whose sidecar declares `"implements": "worker"` (or planner / verifier) and supplies a role template that replaces the built-in one. At most one implementation per role per run; `cf init` and the profile choose it (`roles.worker.implementation: "<id>"`).
- **Package layout (minimal):**
  ```text
  my-tdd-worker/
    SKILL.md              # normal skill body, delivered like any skill
    councilflow.json      # {"implements":"worker","template":"templates/worker.md","contract":">=1,<2",...}
    templates/worker.md   # role instructions replacing the built-in worker template
  ```
  `template` defaults to `templates/<role>.md`; it must be a relative path inside the package (no `..`, no symlinks out).
- **Resolution:** profile `roles.<role>.implementation: "<id>"` → `cf init` records the package path it discovered (`roles.<role>.implementation_path`) → `cf start` reads `councilflow.json`, checks `implements` equals the role and `contract` includes the current version, loads the template, and stores `{id, path, template_sha256}` in `skills-snapshot.json`.
- **Composition:** the effective role prompt = implementation template + a **canonical contract footer appended by `cf`** (inputs, required output schema, authority limits, "you cannot issue verdicts / edit criteria"). An implementation cannot remove or override the footer; the built-in template is used when no implementation is set.
- **Delivery:** the adapter writes the composed prompt into the host's role agent file (e.g. `~/.claude/agents/cf-worker.md`) at `cf init`, and `cf start` re-checks that the installed agent file's hash matches the composed prompt; a mismatch (implementation changed since install) is a preflight failure telling the Owner to re-run `cf init`. Hosts without agent files receive the composed prompt in the dispatch text via the packet.
- **Preflight failures** (pause, not crash): implementation id not found; `councilflow.json` invalid; `implements` ≠ role; contract range excludes current version; template missing, not UTF-8, empty, or over 32 KB; installed agent file out of date.
- It may change prompts, method, skills it loads, and model. It may **not** change the input/output schemas, add roles, or gain authority: `cf` validates every artifact against the canonical schema regardless of which implementation wrote it, so a custom Worker still cannot write a verdict, edit criteria or bypass the scope gate.
- **Verifier implementations** must keep independence: no access to Planner history or Worker reasoning, nonce echo required, meaningfulness assessment required (`05-spec.md` invariant 4). A Verifier implementation that is also the Worker implementation in the same run is refused.
- **Compatibility contract:** every canonical artifact carries `schema` with a version (`cf3-packet-1`, …). A sidecar declares `"contract": ">=1,<2"`; `cf start` refuses an implementation whose range doesn't include the current contract version and says which version it needs.
- **Trust modes** (sidecar `"trust"`, default `community`): `builtin` (ships with core), `owner` (the Owner's own), `community`. In 3.0 the mode only affects what `cf init` warns about and how the summary labels the run; it never grants extra authority. Anything heavier (signing, sandboxing) is out of scope until there is a real third-party ecosystem.

This model implements the existing direction ED1–ED5 recorded in `07-risks-and-decisions.md` (hybrid role replacement: replace the **methodology**, never the **authority**). D11 only asks the Owner to confirm the thin form before M4. **A custom implementation of one role can never act as another role in the same run — in particular a Worker implementation can never be the Verifier.**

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
