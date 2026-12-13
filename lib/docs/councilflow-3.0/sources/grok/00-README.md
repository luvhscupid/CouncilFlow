# CouncilFlow 3.0 Plan

**Repository reviewed:** `https://github.com/luvhscupid/CouncilFlow`  
**Branch & commit:** `main` at `e0c142f` (*"Record integration/councilflow-corrections-2026-11-11 as merged; keep main's content"*)  
**Scope:** Planning only. No repository files were modified, committed, or pushed.

---

## Executive Summary

CouncilFlow 2.x (`plugins/councilflow/`) succeeded in closing the biggest trust loopholes from earlier versions—criteria pinning, non-self-approving Workers, mutation-checked command criteria, and nonce-bound Verifier verdicts—but it did so by accumulating **5,511 lines of Python** across 9 scripts + hooks, **20 generated agent files** to work around Claude Code's static `skills:` frontmatter, and **19 hardcoded capabilities** (`capabilities.json`) that block a run if any third-party skill or MCP server is missing or unpinned. Meanwhile, **57 of 571 tests fail on Linux** (`e0c142f`) due to hardcoded `python` (vs `python3`) calls and POSIX process-group timeout bugs.

CouncilFlow 3.0 strips the core down to a **boring, reliable, host-portable 4-role skeleton** (Lead, Planner, Worker, Verifier) with **zero bundled third-party skills**:

1. **Core state machine (`cf` CLI) + neutral role prompts:** Owns only criteria pinning, step transitions, diff/command/verdict gates, and a new `PAUSED` state for mid-run blockers. Every gate is justified by a specific failure mode it prevents.
2. **User-owned skill & plugin ecosystem:** Users plug in their own skills/MCP tools via an interactive **installer (`cf init`)** that detects overlaps, builds a clean `skills-profile.json`, and generates thin host-specific adapters.
3. **Host portability via a 2-layer architecture:** A universal core (`SKILL.md` under `agentskills.io` + Python `cf` CLI) paired with thin, generated host adapters for **Claude Code**, **Codex CLI**, **Cursor**, **Gemini CLI**, and **OpenCode**—instead of pretending one global plugin format works everywhere.
4. **Long-run resilience (2-hour runs) without mandatory Headroom:** Achieved structurally via disk-backed checkpoints (`cf resume`), compact artifact pointers, and fresh Worker/Verifier contexts, with optional context-compression plugins.

---

## Reading Order

| File | Purpose |
| :--- | :--- |
| **`00-README.md`** | Executive summary, reading order, and Owner decisions required before coding. |
| **`01-current-state-review.md`** | Evidence-labeled audit of `e0c142f`: what works, what is broken, what is unproven, what is over-built, and status of all prior plans. |
| **`02-target-architecture.md`** | 3.0 roles, lifecycle state machine (including `PAUSED` and `cf resume`), failure-prevented gate table, and diagrams. |
| **`03-skills-and-installer.md`** | Decoupling bundled skills, `cf init` interview & overlap detection, `skills-profile.json`, and runtime enforcement boundaries. |
| **`04-host-portability.md`** | Verified capability matrix across Claude Code, Codex CLI, Cursor, Gemini CLI, and OpenCode, with official sources and adapter design. |
| **`05-roadmap.md`** | 6 small-increment milestones (M0–M5), each with tasks, dependencies, acceptance criteria, and test commands. |
| **`06-risks-and-open-questions.md`** | Technical/product risks, empirical gaps, and where this plan pushes back on initial 3.0 assumptions. |
| **`07-migration-from-2.x.md`** | How 2.x users and artifacts transition to 3.0, what is retired, and what is preserved. |
| **`08-handoff.md`** | Self-contained, milestone-by-milestone execution instructions for a coding agent. |

---

## Decisions You Need to Make Before M1 Starts

1. **D1 — Cross-platform vs. Windows-only:** 2.x officially supports Windows only (`D-09` in `reports/2x-upgrade/OWNER-DECISIONS.md`). Should 3.0 officially target **Linux, macOS, and Windows** (requiring `sys.executable` / `python3` fixes and POSIX process-tree cleanup in M0)? *Recommendation: Yes—host portability (Goal 4) is meaningless if `cf.py` fails on macOS/Linux.*
2. **D2 — Multiple Workers & Model Tiering (Undecided item #1):** Should M1–M3 stay **single-lane sequential** (one Worker per attempt/slice) and defer parallel multi-Worker execution to M5? *Recommendation: Yes. Build the boring skeleton first; add sequential multi-slice execution in M4 and optional parallel Workers only after 2-hour single-lane runs are proven.*
3. **D3 — Context Compression / Headroom (Undecided item #2):** Should Headroom MCP be **demoted from a mandatory blocker to an optional plugin** in 3.0, relying on disk-backed checkpoints (`cf resume`) and fresh subagent contexts as the primary defense against context rot? *Recommendation: Yes. Mandatory Headroom in 2.x blocks runs without verified live-run benefit.*
4. **D4 — Skill Pinning Strictness:** In 2.x, `cf.py resolve` blocks if any skill's `SKILL.md` hash drifts from `capabilities.lock.json`. In 3.0, should skill hash-pinning be **opt-in (`--strict-pins`)** rather than mandatory by default? *Recommendation: Yes—default to presence/frontmatter checks and reserve hash-pinning for teams that want supply-chain locking.*
5. **D5 — Primary Non-Claude Host Priority:** After Claude Code, which host should be the first-class non-Claude target in M3? *Recommendation: **Codex CLI** (already has `.agents/skills/` + `.codex/agents/*.toml` + `hooks.json` precedence in the repo) followed by **Cursor** and **Gemini CLI**.*
6. **D6 — Legacy 2.x Code Disposition:** Should 3.0 be built in a clean `v3/` or `src/` package alongside `plugins/councilflow/` during M0–M3, or replace `plugins/councilflow/` in-place on a `v3` branch? *Recommendation: Build in a clean `councilflow/` package on a `v3` branch (or tag `v2-final` first) so 2.x remains intact as reference.*
