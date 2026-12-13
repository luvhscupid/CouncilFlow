# 06 — Risks, Trade-Offs, and Open Questions

## 1. Technical & Architectural Risks

| Risk | Likelihood | Impact | Mitigation |
| :--- | :--- | :--- | :--- |
| **Host API/spec drift** (Claude Code, Codex, Cursor, Gemini CLI change skill/subagent/hook formats rapidly) | High | Medium | Keep host adapters thin and isolated in `councilflow/adapters/<host>.py`. Core `cf` CLI has zero host-specific code. |
| **Skill "enforcement" gap on non-Claude hosts** (Codex/Cursor/Gemini lack `skills:` frontmatter preloading) | High | Medium | Inject `required_skills` paths/instructions directly into `packet-aN.json` and role prompts; document honestly that prompt-following is advisory, not sandboxed. |
| **Subagent recursion limits** (Gemini CLI blocks subagent-spawning-subagent) | High | Low | Core 3.0 workflow dispatches all roles strictly from the Lead. No nested subagent spawning. |
| **Codex hook trust friction** (Codex skips untrusted `~/.codex/hooks.json` until user runs `/hooks`) | Medium | Low | Core 3.0 workflow does **not** require hooks to function. Hooks remain optional telemetry. |
| **POSIX vs. Windows shell differences in criterion commands** (`cmd.exe` vs `sh`/`bash`) | High | Medium | Standardize criterion examples on cross-platform commands (`python3`/`sys.executable` or project test runners like `pytest`/`npm test`); document OS shell behavior in `cf start`. |
| **Context rot in Lead during 2-hour runs** | Medium | High | `cf next` returns pointers only; rolling `checkpoint.md` (<2 KB) enables `cf resume` in a fresh Lead session at any point. |
| **Tamper-evidence vs. adversarial agents** (same OS user/filesystem) | Inherent | Low (accepted per D-10) | Keep 2.x's honest trust boundary: gates catch accidental/buggy shortcuts, not a malicious process with write access to `.councilflow/`. |

---

## 2. Where This Plan Challenges Your Initial 3.0 Goals

1. **Global plugin vs. Core + Thin Adapters:** A single global plugin file does not exist across hosts. Trying to force one will reproduce 2.x's Claude-only lock-in.
2. **Mandatory Headroom compression:** Unproven in live runs (`reports/councilflow-2x-mission/README.md`) and a major source of 2.x setup failure. Structural pointer-passing + `cf resume` is cheaper, simpler, and works on every host.
3. **Parallel Workers & cheap/strong model splitting:** Unproven (`D-14`). Cheap models that fail and trigger retries + Verifier runs increase `CPAT = cost / P_accept`. Build the single-lane skeleton and sequential slices first; measure before adding parallelism.
4. **Installer complexity:** Avoid building an LLM-powered or over-engineered overlap analyzer in `cf init`. Deterministic name/tag collision warnings + a 4-question interview is fast, predictable, and debuggable.

---

## 3. Open Questions for the Owner

1. **Python requirement on target machines:** Is requiring **Python 3.11+** on the user's machine acceptable for the `cf` CLI across all hosts, or do you want a zero-Python fallback (e.g., single-binary or Node)? *(Python 3.11+ stdlib is already the 2.x baseline and keeps zero external dependencies.)*
2. **Global vs. per-repo install default:** Should `cf init` default to **global (`~/.councilflow/` + `~/.agents/skills/`)** with per-repo overrides, or per-repo by default? *(Goal 4 says "global plugin", so global default with repo override is recommended.)*
3. **Dashboard (`cfdash.py`):** In 2.x, `cfdash.py` is 1,020 lines bundled inside the plugin. Should 3.0 **exclude the dashboard from the core plugin** (keeping it as an optional standalone viewer tool) to keep the skeleton lean?
4. **Live spending budget for M3/M4 validation:** Unlike 2.x (`D-14`), validating 2-hour runs and cross-host portability requires at least 2–3 real end-to-end runs on Claude Code and Codex CLI. Confirming a small test budget up front avoids stalling M3/M4.
