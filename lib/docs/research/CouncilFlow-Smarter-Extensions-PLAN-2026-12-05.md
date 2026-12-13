# CouncilFlow 2.x smarter-extensions plan (DRAFT, non-normative)

Status: proposal. Like everything in `docs/research/`, this authorizes nothing on its own. Every phase
that changes a role's behaviour needs explicit Owner authorization before it is implemented
(CLAUDE.md). Phases are ordered by value per cost; each is one small, separately committable change.

Executor: Claude Sonnet (medium effort) per phase. Use Opus only where a phase says so.

## Ground rules for every phase

- No new agents, no new roles. Lead, Planner, Worker, Verifier stay as they are.
- Do not touch v1 (`.agents/skills/council-flow/`).
- Reuse `cf.py` / `cfcaps.py` / `capabilities.json`; add a new script only where a hook needs one.
- Each phase ships with tests in `tests/`, a short note in `RELEASE.md`, doc updates in
  `docs/councilflow-2.0.md`, regenerated agents (`cf.py gen-agents`) and a rebuilt
  `dist/councilflow-claude-plugin.zip` (`python tools/build_claude_plugin.py build --output dist/councilflow-claude-plugin.zip`).
- Done means: `python -m unittest discover -s tests` shows 0 failures (WinError 1314 symlink
  errors are a known Windows host limit), and the phase's own check below passes.
- Never claim a tool or capability was used without host-produced evidence.

## Phase 0: verify the platform (Sonnet, read-only, no code)

Answer with evidence, from the Claude Code docs (use the `claude-code-guide` agent) and one tiny
experiment in a scratch repo:
1. Do `PreToolUse`, `PostToolUse` and `SubagentStop` hooks fire for subagent tool calls?
2. Does the hook input identify the subagent (agent type / name / id)?
3. Can a plugin ship hooks and slash commands (`plugins/councilflow/hooks/`, `commands/`)?
4. Which skill names does `capabilities.json` accept for preloading (exact form)?

Output: a short findings note appended to this file. Phases 1, 3 and 4 depend on 1-3; Phase 5 on 4.
If a hook cannot identify the subagent, Phases 1 and 3 fall back to the Lead running a `cf.py`
command after each dispatch, and Phase 4 becomes a `cf.py` check instead of a hook.

## Phase 1: tool-use log (hook) — highest value

Goal: host evidence of which tools each role actually called (Codebase Memory, Headroom, Skill, Bash...).
- `PostToolUse` hook script appends `{ts, session, agent, tool, ok}` to
  `.councilflow/v2/<task>/tool-log.jsonl` (the active run found via `.councilflow/v2/runs.jsonl`).
  Never log tool inputs or outputs (secrets); tool name only.
- `cf.py capability-report` reads it: an MCP tool listed for a role is `observed` only when the
  log shows a call from that role in this attempt; otherwise stays `unknown`.
- Missing log never blocks completion (same rule as other telemetry).
Check: run a scripted fake dispatch through the hook; report shows `observed` only for logged tools.

## Phase 2: `/cf-brief` skill

Goal: turn a vague request into a CouncilFlow-ready task: objective, files, constraints, and
acceptance criteria each with a command that should fail before the change.
- New skill `plugins/councilflow/skills/brief/SKILL.md` (instructions only, no code).
- Output is the exact criteria JSON `cf.py start --criteria` takes, plus a one-line note per
  criterion on why it would fail today.
- `/councilflow:flow` mentions it as the optional first step.
Check: a test that the skill's example output validates with `pin_criteria`.

## Phase 3: scope guard (hook)

Goal: the Worker cannot edit outside the packet's `files`, nor `.agents/skills/council-flow/`.
- `PreToolUse` hook on Edit/Write (and Bash redirects as best effort) for Worker agents only:
  deny with a reason naming the allowed files.
- Packet `files` read from the latest `packet-aN.json` of the active run.
Check: tests with a packet; an in-scope edit is allowed, an out-of-scope and a v1 edit are denied.
Limit to document: Bash can still write anywhere; the mutation check and `unreported_changes` remain the backstop.

## Phase 4: Worker stop check (hook)

Goal: a Worker cannot finish without a valid report.
- `SubagentStop` hook for Worker agents: run `cf.py check-report` on the final JSON; block with
  the errors so the Worker fixes it in the same turn.
Check: a malformed report is blocked once with the error text; a valid one passes.

## Phase 5: role skills via `capabilities.json` (Owner authorization required)

Preload, keeping each role to at most 2-3 added skills (prompt size grows per dispatch):
- Planner: `superpowers:writing-plans` (or `mattpocock-skills:grilling`).
- Worker: `superpowers:test-driven-development`; category bugfix: `superpowers:systematic-debugging`.
- Verifier: `engineering-skills:adversarial-reviewer`; security category: `engineering-skills:senior-security`.
- Category skills to write (instructions only): migrations (reversible, rollback test, no data loss),
  API changes (backward compatibility), performance (before/after measurement required).
Check: `cf.py gen-agents` output and `test_flow_capabilities` generated-agent tests pass.

## Phase 6: coverage and static analysis for the Verifier

- `cf.py coverage RUNDIR`: runs the command criteria under `coverage.py` in a fresh copy (reuse
  `_fresh_run`), writes `coverage-aN.json` with changed lines no test executed. Evidence only, never
  blocks; shown to the Verifier and in `end verified`.
- Optional standard commands per repo (ruff/mypy/semgrep) from a config file, run the same way.
- Skip gracefully when the tool is not installed (status `unavailable`, reported).
Check: fixture repo where one changed branch is untested shows up in `coverage-aN.json`.

## Phase 7: slash commands `/cf-status`, `/cf-resume`, `/cf-cost`

Thin wrappers (command markdown files) over `cf.py next`, the run directory and `cf.py cost`/`metrics`,
explaining the state in plain words. No new logic in `cf.py` unless a gap is found.
Check: each command's instructions reference only existing `cf.py` subcommands.

## Phase 8: `/cf-review` and `/cf-evidence`

- `/cf-review`: dispatches one read-only adversarial review of the last run's diff on a cheap model
  (Sonnet), report only, never edits — the manual review done for 2.2, packaged.
- `/cf-evidence`: plain-language summary of `capability-report` + tool log + mutation summary:
  proven vs claimed, per role.

## Phase 9: workflow modes

- Dry run: `/councilflow:flow --dry-run` stops after the packet is approved; no Worker spend.
- Trivial tier: Planner skipped (already allowed) and Worker on Haiku for one-file changes,
  verification unchanged. Needs Owner authorization (model policy change).

## Phase 10: grounded Planner context and lessons feed-forward (Owner authorization required)

- Packet `context` facts cite `file:line`; `cf.py check-packet` verifies each path and line exists.
- `cf.py lessons` top 3 for the same files are added to the Planner's input.
- Model choice: if `metrics` shows repeated escalation for a category, start the Worker one tier higher.

## Order and cost

| Phase | Model | Depends on | Owner auth |
|---|---|---|---|
| 0 | Sonnet | - | no (read-only) |
| 1 tool log | Sonnet | 0 | yes (new evidence source) |
| 2 /cf-brief | Sonnet | - | no (optional skill) |
| 3 scope guard | Sonnet | 0 | yes |
| 4 stop check | Sonnet | 0 | yes |
| 5 role skills | Sonnet | 0 | yes |
| 6 coverage | Sonnet | - | yes |
| 7 commands | Sonnet | - | no |
| 8 review/evidence | Sonnet | 1 | no |
| 9 modes | Sonnet | - | yes |
| 10 grounding/lessons | Opus for 10 (touches packet validation) | - | yes |

Run one phase per session, commit per phase, and do an independent cheap review after phases
1, 3, 4 and 10 (they touch trust boundaries).

## Phase 0 findings (2026-12-05, Claude Code 2.1.337, Windows, headless `claude -p` on Haiku)

Evidence: two scratch repos (settings hooks; then a throwaway plugin loaded with `--plugin-dir`) and
the official docs: [hooks](https://code.claude.com/docs/en/hooks),
[plugins-reference](https://code.claude.com/docs/en/plugins-reference),
[sub-agents](https://code.claude.com/docs/en/sub-agents).

1. **Hooks fire for subagents: yes (observed).** `PreToolUse` and `PostToolUse` fired for a subagent's
   Bash call; `SubagentStop` fired when it finished. A plugin `PreToolUse` deny stopped the call.
   A plugin `SubagentStop` `{"decision":"block","reason":...}` made the subagent continue and apply
   the reason; the second stop carried `stop_hook_active: true`.
2. **Subagent identity: yes (observed).** Tool hooks inside a subagent carry `agent_id` and
   `agent_type` (plugin form, e.g. `probeplug:full`); main-session calls carry neither.
   `SubagentStop` also gives `agent_transcript_path` and `last_assistant_message`.
3. **Plugin hooks and commands: yes (observed).** `hooks/hooks.json` (`{"hooks":{...}}`,
   `${CLAUDE_PLUGIN_ROOT}`) and `commands/ping.md` (`/probeplug:ping`) both worked. Per docs, plugin
   agents ignore `hooks`, `mcpServers` and `permissionMode` frontmatter, so hooks must live in
   `hooks/hooks.json` and filter on `agent_type`. Docs prefer `skills/` over `commands/` for new plugins.
4. **Skill names for preload.** `cfcaps.py` copies `preload_name` into the agent's `skills:` list.
   Registry convention: `plugin:skill` for plugin skills, bare name for user skills. The host preloaded
   a plugin skill by both `probeplug:secretword` and bare `secretword` (debug log, agent in the same
   plugin; bare names across plugins not tested). Use `plugin:skill`. A resolved entry also needs
   `location` (`{"kind":"plugin_skill","plugin":"<plugin>@<marketplace>","skill":"<dir>"}`),
   `SKILL.md` at `<install>/skills/<dir>/`, a matching frontmatter name, no
   `disable-model-invocation: true`, and a pinned hash.

Impact:
- Phases 1, 3, 4: hooks are viable; the Lead-runs-`cf.py` fallback is not needed.
- Phase 4 risk: per docs (v2.1.271+), a subagent that reports through the `SubagentHandback` tool puts
  the report in that call's input, not in `last_assistant_message`. The headless runs here used
  `last_assistant_message`; the check must handle both. Handback was not tested.
- Phase 5: `superpowers:writing-plans`, `superpowers:test-driven-development`,
  `superpowers:systematic-debugging`, `engineering-skills:adversarial-reviewer` and
  `engineering-skills:senior-security` are installed at the expected path.
  `mattpocock-skills:grilling` is nested (`skills/productivity/grilling`), which `plugin_skill`
  location does not resolve; use `writing-plans`.

Not tested: interactive/desktop sessions, background subagents, an Edit/Write deny specifically
(only Bash was denied), `cf.py resolve` on the Phase 5 candidates.
