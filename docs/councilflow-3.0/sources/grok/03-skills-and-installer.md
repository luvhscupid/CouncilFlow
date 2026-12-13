# 03 — Skills, Plugins, and the Installer

CouncilFlow 3.0 removes all 19 bundled third-party skills and MCP servers from the core (`capabilities.json` is retired). The core ships **zero** domain methodology skills; users bring their own.

---

## 1. The `skills-profile.json` Contract

Instead of a hardcoded plugin registry, user choices live in a single, human-readable JSON file (stored at `~/.councilflow/skills-profile.json` globally, or `.councilflow/skills-profile.json` per-repo override):

```json
{
  "schema": "cf-skills-profile-1",
  "host": "claude-code",
  "strict_pins": false,
  "roles": {
    "planner": {
      "skills": ["writing-plans"],
      "mcps": ["codebase-memory"]
    },
    "worker": {
      "skills": ["karpathy-guidelines", "tdd"],
      "conditional": [
        {"when_category": "frontend", "skills": ["frontend-design"]},
        {"when_keyword": "tailwind", "skills": ["tailwind"]}
      ],
      "mcps": ["codebase-memory"]
    },
    "verifier": {
      "skills": ["adversarial-reviewer"],
      "conditional": [
        {"when_category": "frontend", "skills": ["browser-verification"]}
      ],
      "mcps": []
    }
  },
  "skipped_recommendations": ["headroom"]
}
```

**Why this fixes 2.x bloat:**
- Users with 2 skills get 2 skills. Users with 0 external skills can still run CouncilFlow's 4-role verification skeleton immediately.
- No combinatorial 20-agent file matrix: the host adapter generates at most **4 role definitions** (or injects conditional skills into the attempt's `packet-aN.json`).

---

## 2. The Interactive Installer (`cf init`)

Running `cf init` (from CLI or via `/councilflow:init` inside a host) executes a short, deterministic **4-step interview**:

### Step 1: Host & Environment Detection
- Auto-detects installed hosts (`~/.claude/`, `~/.codex/`, `~/.cursor/`, `~/.gemini/`, `~/.config/opencode/`) and Python (`sys.executable`).
- Asks the user which host(s) to configure (default: detected host(s)).

### Step 2: Skill & Plugin Discovery + Overlap Check
- Scans standard skill directories (`~/.agents/skills/`, `~/.claude/skills/`, `~/.cursor/skills/`, `~/.gemini/skills/`, plus repo-local `.agents/skills/`, `.claude/skills/`, etc.) and parses `SKILL.md` frontmatter (`name`, `description`).
- **Deterministic Overlap Check (no LLM required):**
  - Flags **duplicate skill names** across paths (e.g., same skill in both `~/.agents/skills/foo` and `~/.claude/skills/foo` → warns which takes precedence on the target host).
  - Flags **keyword/category collisions** using simple token/tag matching on `name` + `description` (e.g., if the user selects 3 different "UI design" or "code review" skills for the Worker, warns: *"You have 3 overlapping frontend-design skills; keeping all 3 inflates subagent context and may cause conflicting rules. Pick primary or keep all?"*).

### Step 3: Short Advisory Interview (3–5 Questions)
1. **Scope:** *"Install globally for all repos, or only for this repository?"*
2. **Role mapping:** Shows discovered skills grouped by suggested role (`Planner`, `Worker`, `Verifier`) and lets the user **include, skip, or assign** them.
3. **Optional MCPs / Tools:** Checks if `codebase-memory` or `headroom` are present. Advises:
   - *Add* a codebase search/memory tool if working on large repos (>50 files).
   - *Skip* context compression plugins unless experiencing session limits (explains that `cf resume` already handles long runs).
4. **Strictness:** *"Block runs if a chosen skill is missing/edited (`strict_pins: true`), or warn and pause (`strict_pins: false`, recommended)?"*

### Step 4: Generate `skills-profile.json` & Host Adapters
- Writes `skills-profile.json`.
- Generates the thin host adapter files for the chosen host(s) (see `04-host-portability.md`).
- Runs `cf doctor` to verify the installation in <2 seconds.

---

## 3. How Chosen Skills Are Enforced During a Run (Goal 3)

**Honest Enforcement Model (pushing back on over-promising):**
No workflow tool can *force* an LLM to obey every sentence of a skill in every host runtime. What CouncilFlow 3.0 **can** enforce deterministically is **delivery + structural verification**:

1. **Snapshot at Start (`cf start`):** Copies `skills-profile.json` into `.councilflow/v3/<run-id>/skills-snapshot.json` so the run's skill set cannot drift mid-run.
2. **Packet Binding (`cf packet`):** Resolves the exact skills for that attempt's category/keywords and writes `required_skills: [{id, path, delivery_mode}]` directly into `packet-aN.json`.
3. **Host-Specific Delivery:**
   - **Claude Code:** Uses `skills:` frontmatter preloading on the role agent (for static profile skills) AND instructs the Worker/Verifier to read any conditional `SKILL.md` paths listed in `packet-aN.json` before coding.
   - **Codex / Cursor / Gemini / OpenCode:** Injects the exact `SKILL.md` file paths (or inlines concise skill bodies) into the subagent's dispatch prompt / `packet-aN.json`, so the Lead never has to "remember" them and the user never copy-pastes between chats.
4. **Post-Attempt Check (`cf check-report` / Verifier):**
   - If `required_skills` is non-empty, the Worker's `report-aN.json` must list `skills_read: [...]` (purely structural check that paths were acknowledged, **never** treated as proof of quality).
   - The **Verifier** receives `required_skills` in its dispatch and checks observable outcomes against them—without blocking completion on unprovable "application" rubrics unless the user enabled strict mode.
