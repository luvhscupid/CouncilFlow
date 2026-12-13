# 04 — Host Portability

## Current reality (verified from repo)

| Host / platform | Status in 2.x | Source |
|-----------------|---------------|--------|
| Claude Code (Windows) | Supported; live runs recorded | `docs/technical/support.md`, `docs/councilflow-2.0.md` status, mission reports |
| Claude Code (Linux / macOS) | Explicitly not supported or tested | support.md |
| Codex | "Possible future extension, not implemented or tested" | README, PRODUCT.md, AGENTS.md |
| Other (Cursor, Windsurf, Aider, custom, …) | No support claimed | — |

CI: `.github/workflows/verify-portable-release.yml` runs the offline test suite and release packaging on `windows-latest` only.

Plugin format: Claude Code plugin layout (`.claude-plugin/plugin.json`, skills, agents, hooks). Install via `--plugin-dir` or extracted zip; no marketplace root in the repo.

Hooks: `PostToolUse`-style tool logging exists (`hooks/toollog.py`). Whether hooks fire for subagents and can identify the subagent is still an open measurement (Smarter-Extensions Phase 0).

## What "runs on mostly any host" can mean

Realistic target for 3.0:

1. **Core logic** (state machine, artifacts, gates, CLI) is pure Python, standard library preferred, no host APIs.
2. **Host adapter** is a thin layer that knows:
   - How to register/invoke the entry command (slash command, skill, CLI wrapper, …).
   - How to spawn a fresh role context (subagent, separate session, same-session with isolation instructions, …).
   - How to pass the packet / skill instructions into that context.
   - How to retrieve the role's structured output.
   - Optional: hooks or tool-use observation.
3. **Preflight** asks the adapter what the host can actually do *right now* (models, subagents, MCPs, shell).
4. **No claim** of support for a host until that adapter has at least one live end-to-end verified run recorded.

## Adapter interface (proposed shape)

Minimal operations the core needs from an adapter:

```text
adapter.preflight() -> HostCapabilities
adapter.dispatch_role(role, context, skills) -> handle
adapter.await_result(handle) -> RoleOutput   # or poll
adapter.available() -> bool                  # mid-run health
```

HostCapabilities includes: can_spawn_fresh_context, supported_models, mcp_tools, shell, max_context_hint, etc.

Concrete adapters:

- **claude_code** (first): maps to existing plugin + `claude -p` / subagent mechanisms observed in 2.x.
- **codex** (second, when prioritized): maps to Codex skill / agent session model; only after a design spike confirms native fresh-context and evidence handoff are possible.
- **generic_cli**: fallback that drives roles via separate process invocations of a model CLI; lowest common denominator, useful for testing and exotic hosts.

## Preflight and mid-task failure (Owner goal 5)

Before work:

- Resolve skill-set against adapter.preflight().
- Missing mandatory → pause with install/enable instructions.
- Cost / availability warnings surfaced to Lead → Owner if significant.

Mid-task:

- If adapter.available() becomes false or a dispatch fails in a recoverable way → Lead pauses, reports the error and a suggested fix (restart host, re-auth, install missing tool, switch model, …), and waits. The run directory is left intact so resume is possible.
- Do not auto-end the run. Do not invent a degraded path that pretends a skill was applied.

This is a deliberate change from "unresolved mandatory capability blocks" (2.x) toward "surface and wait."

## Evidence requirements for claiming a host

To list a host as supported in README / support docs:

1. Offline unit tests of the adapter pass on that OS.
2. At least one live end-to-end run of a non-trivial task ends `verified` under the same evidence rules used for Claude Code in 2.x (sanitized record committed under `reports/`).
3. Known limits documented (e.g. "no subagent hooks", "single-model only").

Until then the language stays "experimental adapter" or "not supported."

## Sources and measurements still needed

- Exact Claude Code subagent + hook behaviour for the current host version (Smarter-Extensions Phase 0 style measurement).
- Codex native skill / multi-agent capabilities as of the date of the spike (must be re-checked; do not rely on 2025-era assumptions).
- Whether a pure-CLI adapter can achieve acceptable isolation and evidence quality for the Verifier independence requirement.

## Recommendation

Ship 3.0 with:

- Solid Claude Code adapter (Windows + expand offline tests to Linux early).
- Documented adapter interface.
- One experimental secondary adapter only if a short spike shows it is low-risk; otherwise leave the slot empty.
- No multi-host marketing claim until the evidence table above is filled.