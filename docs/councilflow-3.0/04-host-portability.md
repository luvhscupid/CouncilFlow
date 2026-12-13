# 04 — Host Portability

## 1. What "runs on mostly any host" can honestly mean

There is no single plugin package that installs natively across Claude Code, Codex CLI, Cursor, Gemini CLI and OpenCode. `SKILL.md` (agentskills.io) and `~/.agents/skills/` have converged; plugin manifests, subagent definitions and hooks have not. So 3.0 ships as:

- **Portable core** — `cf` (Python 3.11+ stdlib), role templates, the Lead `SKILL.md`. No host-specific code.
- **Thin generated adapters** — `cf init --host <h>` writes the host-native glue: skill location, role agent definitions, the `cf` shim, optional hook config, and a host capability descriptor.

The "global plugin" the Owner wants is therefore *one install command that configures every host you use*, not one file every host understands.

## 2. Host capability matrix

From Grok's review with cited official docs (Dec 2026). Treat as **[VERIFIED per source, re-check at each adapter's spike]** — host formats change fast.

| Capability | Claude Code | Codex CLI | Cursor | Gemini CLI | OpenCode |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `SKILL.md` locations | `~/.claude/skills/`, `.claude/skills/` (not `.agents/skills/`) | `~/.agents/skills/`, `.agents/skills/` | `~/.agents/skills/`, `~/.cursor/skills/`, reads `.claude/skills/` | `~/.agents/skills/`, `~/.gemini/skills/` | `~/.agents/skills/`, `.claude/skills/`, `.opencode/skills/` |
| Custom subagents | `.claude/agents/*.md` | `.codex/agents/*.toml` | `.cursor/agents/*.md` | yes (no nested) | agent configs |
| Skill preload per subagent | **yes** (`skills:` frontmatter) | no | no | no | no |
| Per-subagent model | yes | partial | yes | yes | yes |
| Hooks | yes | yes, need trust via `/hooks` | yes, two schemas | yes (`BeforeTool`…) | config |
| Parallel subagents | yes | yes | yes | nested blocked | yes |

Sources: code.claude.com docs (plugins, sub-agents, hooks); developers.openai.com/codex (hooks, subagents, customization); cursor.com/docs (subagents, skills, hooks); geminicli.com/docs (skills, subagents, hooks, extensions); agentskills.io.

**Design consequences:** no core gate depends on hooks; only the Lead dispatches; skill delivery is via packet on every host and via preload additionally on Claude Code; `cf` is invoked through a shim, never a hardcoded `python -I`.

## 3. Adapter design

An adapter is **install-time generation + a capability descriptor**, not a runtime. It never spawns models or drives a session — the Lead does that with the host's own tools. (Gemini's plan proposed a runtime `dispatch_role()` interface and a `generic_cli` adapter that drives model CLIs; that would make CouncilFlow an orchestration runtime, which `CLAUDE.md` rules out. See `10-merge-notes.md`.)

```python
# councilflow/adapters/base.py
class Adapter:
    host_id: str                              # "claude-code", "codex", ...
    def detect(self) -> bool                  # is this host installed?
    def capabilities(self) -> dict            # written to host.json at cf start
    def install(self, profile, scope) -> list[Path]   # generate host-native files
    def uninstall(self, scope) -> list[Path]
    def doctor(self) -> list[Finding]         # < 2 s, local checks only
```

`capabilities()` returns: `skill_preload`, `per_role_model`, `parallel_subagents`, `nested_subagents`, `hooks` (`none|optional|trusted_required`), `skill_dirs`, `agent_dir`. The Lead `SKILL.md` reads `host.json` to choose the right dispatch wording; the core reads it to decide which checks are hard vs advisory.

### What each adapter generates

| Host | Skill | Role agents | Notes |
| :--- | :--- | :--- | :--- |
| Claude Code (M2) | `~/.claude/skills/councilflow/SKILL.md` | `~/.claude/agents/cf-{planner,worker,verifier}.md` with `skills:` + `model:` from profile | User-level agents, because plugin agents drop `hooks`/`mcpServers`/`permissionMode`. Plugin zip keeps working for those who prefer it |
| Codex CLI (M6) | `~/.agents/skills/councilflow/SKILL.md` | `.codex/agents/cf-*.toml` | Hooks optional; never required |
| Cursor / Gemini / OpenCode (after M6, one at a time) | `~/.agents/skills/councilflow/SKILL.md` (read by all three) | host-native agent files | Gemini: no nested dispatch — already the core rule |

### The `cf` shim

`cf init` writes `~/.councilflow/bin/cf` (POSIX sh) and `cf.cmd` (Windows) that call the interpreter it resolved (`sys.executable` at install time; fallback `python3` → `python` → `py -3`). Every generated file calls the shim.

## 4. Rules for claiming a host

A host is listed as **supported** only when:
1. adapter unit tests pass on that OS in CI;
2. at least one live run of a non-trivial task ends `verified` under the same evidence rules as Claude Code, with a sanitized record in `reports/3.0/`;
3. its known limits are written down (e.g. "skills advisory only, no preload").

Until then it is **experimental** or **not supported**. Linux/macOS *offline* support starts in M0; *live* support per OS needs its own recorded run.
