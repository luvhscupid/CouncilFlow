# 07 — Migration from CouncilFlow 2.x to 3.0

## 1. What Is Preserved vs. Retired

| Component | 2.x Location | 3.0 Disposition |
| :--- | :--- | :--- |
| **Core verification logic** (pinning, check, mutation probe, nonce dispatch, scope gate, retry causes) | `plugins/councilflow/skills/flow/scripts/cf{core,exec,evidence,gates,mutation}.py` | **Refactored & Preserved** into `councilflow/` core CLI (with `sys.executable` & POSIX timeout fixes). |
| **Deterministic routing (`routes.json`)** | `plugins/councilflow/skills/flow/routes.json` | **Preserved** as optional risk-floor config (simplified, user-editable). |
| **`/councilflow:brief` skill** | `plugins/councilflow/skills/brief/SKILL.md` | **Preserved** as an optional companion skill installed by `cf init`. |
| **20 generated agent files** (`flow-worker-frontend-pixel-tailwind.md`, etc.) | `plugins/councilflow/agents/flow-*.md` | **Retired.** Replaced by 3–4 role templates + `skills-profile.json`. |
| **Hardcoded 19-item `capabilities.json` & `capabilities.lock.json`** | `plugins/councilflow/skills/flow/capabilities.json` | **Retired.** Replaced by user-owned `skills-profile.json` + optional `--strict-pins`. |
| **Mandatory Headroom hook blocker** (`toollog.py` → `headroom_compress`) | `plugins/councilflow/hooks/toollog.py` | **Retired.** Hooks become optional telemetry; Headroom becomes an optional user plugin. |
| **ADHD nested-subagent Planner** (`flow-planner-adhd.md`) | `plugins/councilflow/agents/flow-planner-adhd.md` | **Retired from core.** Not portable to hosts that block nested subagents (Gemini CLI); can be an optional user plugin on Claude Code. |
| **Bundled dashboard (`cfdash.py`)** | `plugins/councilflow/skills/flow/scripts/cfdash.py` | **Decoupled** from core plugin; optional standalone viewer reading `.councilflow/v3/` or `v2/`. |
| **v1 & historical docs** (`docs/CouncilFlow-Full-Plan/`, `docs/adaptive/`, `docs/gate3/`) | `docs/`, `archive/v1/` | **Kept untouched** as frozen historical archive (per `CLAUDE.md`). |

---

## 2. User Migration Path (2.2.0 → 3.0)

1. **Finish or abandon open 2.x runs:** `.councilflow/v2/` runs are not migrated into `.councilflow/v3/` (matching 2.x's own `D-13` policy). Existing `.councilflow/v2/` folders remain untouched for audit history.
2. **Tag `v2-final` before 3.0 cutover:** Preserves 2.2.0 (`plugins/councilflow/`) at a clean git tag, mirroring how v1 was archived at `v1-final`.
3. **Run `cf init`:**
   - Detects the user's existing installed skills (`~/.claude/skills/`, `~/.claude/plugins/`, `~/.agents/skills/`).
   - If the user already has 2.x skills (e.g., `karpathy-guidelines`, `antislop`, `ponytail`), `cf init` discovers them and asks which ones to keep in `skills-profile.json`—without forcing all 19.
4. **Remove 2.x session flag:** Users no longer need `claude --plugin-dir plugins/councilflow` per session; `cf init` installs the global skill/agents into `~/.claude/` (or `~/.agents/skills/` for Codex/Cursor/Gemini).

---

## 3. Repository Cleanup Recommendations (Optional, Post-M1)

- Consolidate active 3.0 documentation into `README.md` + `docs/v3/` and move superseded 2.x/v1 planning docs (`docs/plans/`, `docs/CouncilFlow-Full-Plan/`, `docs/adaptive/`) clearly under `docs/archive/` (while keeping `docs/gate3/` and `CHARTER-AMENDMENT-001.md` untouched as required by `CLAUDE.md`).
- Update `CLAUDE.md` and `AGENTS.md` once M1 is complete so future coding agents follow the 3.0 contract instead of 2.x's hardcoded capability rules.
