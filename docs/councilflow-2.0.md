# CouncilFlow 2.x

Four roles, evidence-gated, native to Claude Code. Invoke with `/councilflow:flow <task>` (Claude Code plugin). The roles are **Lead, Planner, Worker, Verifier**: Owner → Lead → Planner (when required) → Worker → Verifier → Lead → completion. This page is the 2.x contract. The original 2.0/2.1 design notes are archived in [archive/councilflow-2.0-design-notes.md](archive/councilflow-2.0-design-notes.md); they are non-normative and this contract wins on any conflict.

**In plain English.** CouncilFlow makes a code change go through a fixed loop: the Lead fixes the acceptance criteria, an optional Planner prepares the work, a fresh Worker implements it, and an independent Verifier checks it with real evidence. The Lead only marks the task done when the run directory proves every step happened. Gates catch mistakes and stale or mismatched records; they do not stop a malicious Lead (see "Trust boundaries").

**Quickstart.** With the plugin installed in Claude Code, run `/councilflow:flow <task>`, for example `/councilflow:flow fix the failing date parser test`. The Lead pins criteria, runs the roles, and ends the run `verified` only if the evidence checks pass; otherwise it retries (up to three attempts) and then escalates to you. The runtime behavior described here was observed on Claude Code 2.1.332 and may change with other host versions.

| Term | Meaning |
|---|---|
| Lead | The main session. Pins criteria, dispatches every role, refuses completion without evidence. |
| Packet | The Worker's task: files, criteria, commands and context for one attempt. |
| Pin | The SHA-256 of the canonical criteria (`baseline.json`); every packet and retry must match it. |
| Nonce | A one-time value the Verifier echoes in its verdict, binding it to that dispatch. It proves freshness, not who wrote it. |
| Bundle | The capability/skill set preloaded for a role, resolved from the registry. |
| ADHD | The Planner variant that explores divergent approaches when the fixed trigger rule fires. |

| Piece | Path |
|---|---|
| Lead instructions (the skill) | `plugins/councilflow/skills/flow/SKILL.md` |
| Planner / Worker / Verifier agents, one per role and category (generated) | `plugins/councilflow/agents/flow-*.md` (`cf.py gen-agents`) |
| Helper: run driver, pinning, packet builder, gates, evidence, log, metrics | `plugins/councilflow/skills/flow/scripts/cf.py` |
| Capability registry, classification, probes, bundles, agent rendering | `plugins/councilflow/skills/flow/capabilities.json`, `scripts/cfcaps.py`, `templates/` |
| Router tiers | `plugins/councilflow/skills/flow/routes.json` |
| Tests | `tests/test_flow_v2.py`, `tests/test_flow_integrity.py`, `tests/test_flow_capabilities.py`, `tests/test_flow_lessons.py` |

Scope statements, all owner decisions: 2.x is native to Claude Code. Codex support for 2.x is a possible future extension and is **not implemented or tested**. v1 (the Codex `$council-flow` skill with five roles, and `/councilflow:run`) is frozen legacy functionality and unchanged. v1's `routing/` package stays in the repository because `cf.py` imports it for the explicit `--engine v1-lexical` fallback and its route-config validation; the default router is Aurelio Labs' semantic-router. CouncilFlow is a skill/plugin workflow that uses the host's models, tools and subagents. It is not a standalone runtime.

## Current contract

**Lead** is the main session and the enforcement authority. It pins the criteria, classifies the task with deterministic rules, runs the infrastructure preflight, resolves each role's mandatory bundle, dispatches every role (except ADHD's branches, which the ADHD Planner spawns), and refuses completion without evidence. It never delegates capability selection to the Worker or Verifier, and never implements when it delegates.

**Planner** decomposes, finds risks and writes the packet draft. It is skipped only by the size gate: every criterion has a `command` and the packet names at most 3 files. `cf.py packet --planner skipped` refuses the skip otherwise, and `end verified` re-checks it. Skipping the Planner skips nothing else: preflight, the Worker and Verifier bundles, the command check and the independent Verifier all still run. ADHD runs inside `flow-planner-adhd` only when the fixed trigger rule fires (`cf.py adhd`): an unresolved decision with two or more materially different approaches and an impact area, with no owner-specified approach and not a known-root-cause bug, syntax fix or routine maintenance.

**Worker** is a fresh instance per attempt. It applies the preloaded methodology bundle and implements the pinned criteria without changing them. It may not issue a verdict, approve its own work or claim that skills were loaded (`check-report` rejects `verdict`, `approved`, `self_review`, `skills_loaded`).

**Verifier** judges independently. It reruns the commands, inspects the change, and for every criterion with a `command` records whether that command would fail if the criterion were unmet (`command_assessments`). It cannot pass a criterion whose command it judged meaningless. A frontend Verifier must also list `rendered_evidence`.

**Command-only tasks** produce two distinct results that are never merged. Result A, `cf.py check`, runs the criterion commands and writes `check-aN.json` (`independent: false`). Result B is the Verifier's nonce-bound verdict. `end verified` needs both. A failing check goes straight to retry; a passing check still goes to the Verifier. There is no blacklist of "suspicious" commands: the Verifier's judgement is the control, and the live run is the evidence of how well it works.

**Mutation check.** When any criterion has a `command`, `cf.py mutate RUNDIR [--repo ROOT] [--base REF]` runs before the Verifier is dispatched. It copies the repository to a temporary directory (without `.git`, `.councilflow` and `__pycache__`), reverts every file in the report's `changed_files` to `REF` (default `HEAD`; files absent there are deleted), reruns each criterion command in the copy with a 120 s timeout, and writes `mutation-aN.json` once (`cf-mutation-1`, bound to the packet and report hashes, and to the Verifier dispatch). `discriminates: false` means the command also exits 0 without the change. A PASS on such a criterion needs `regression_guard: true` in its command assessment (with the usual reason), so a command that cannot fail is accepted only as an explicit guard for behaviour that must not change. It proves that a command *can* fail without the change, not that it tests the criterion or that the Verifier judged it correctly. Status `unavailable` (no git, `REF` not a commit, a changed path outside the repository, or the changed files equal `REF` because the change is already committed; then pass `--base`) never blocks, and `end verified` records it so the Lead reports it. Known limits: a command with absolute paths still reads the real repository, a command that calls git fails in the copy (no `.git`), build caches other than `__pycache__` are copied as they are, and the copy is slow on very large trees.

**Pinned criteria.** `cf.py start --criteria FILE` writes `baseline.json` (id, text and command per criterion, in order, canonical UTF-8 JSON with sorted keys and no whitespace, SHA-256) and records the hash in `runs.jsonl`. Every packet, retry included, must equal the pin exactly; `check`, `next`, `packet`, `retry` and `end` all validate against it. A hash proves consistency with a pinned value, not who wrote the file.

**Completion** (`cf.py end ID verified`) is derived from the run directory, never from a claim. It requires all of:

- the pinned baseline matches the log;
- attempts are contiguous and each earlier one failed;
- the report is valid, and all-command packets have a passing command check;
- a mutation check (`ran` or `unavailable`) when any criterion has a command, and `regression_guard: true` for every passed command that does not discriminate;
- a recorded Verifier dispatch whose packet, report, check and mutation hashes still match, and a PASS verdict that echoes the dispatch nonce;
- classification and a passing preflight for this registry;
- the planner gate (plus a current Planner bundle if it ran, and an ADHD result if it fired);
- non-blocked Worker and Verifier bundles for the final attempt;
- model evidence with no mismatch.

`log` cannot write `start` or `end` events.

**Failure and retry.** FAIL needs corrections. A fresh Worker gets the same criteria plus `prior_failure`. Three attempts, then escalate. An invalid verdict is set aside under `rejected/` and the Verifier is re-dispatched with a new nonce; a valid FAIL or PASS can never be re-rolled.

**Lessons (optional).** `cf.py lessons [--runs RUNS.jsonl] [--dir RUNS_DIR] [--out FILE] [--min-count N]` looks back over past runs (`runs.jsonl` and every task directory) and reports recurring signals: FAIL criteria and corrections, escalations (always listed), rejected verdicts and drafts with the error they reproduce, commands judged not meaningful, non-discriminating or unavailable mutation checks, blocked bundles, retries, dispatches without tokens, model or preload mismatches and `fix_invalid` causes. Each pattern has a normalized `signature`, a count, the tasks and evidence paths (task id and file), and a `suggestion`. It is read-only: it never edits code, templates, the registry, gates or run files, `--out` refuses to overwrite, and corrupt files are skipped with a warning. It is evidence-pointer based, not a judgement: suggestions are hypotheses about where to look, not fixes, and nothing is patched automatically (a role must not rewrite the gates that check it). A recurring lesson becomes a human-reviewed PR with a regression test. Small samples prove nothing; `--min-count` (default 2) only hides one-off signals.

### Mandatory capabilities

`capabilities.json` is the single registry. Infrastructure: Headroom (MCP `headroom`), the Aurelio Labs semantic router, Codebase Memory MCP (DeusData). Methodology skills are assigned per role and category by rule: baseline coding Worker = Ponytail (level ultra), Karpathy Guidelines, Anti-Slop Engineering (owner-designated: the `antislop` plugin core skill) plus `antislop-code`; Verifier = Anti-Slop Engineering plus the in-repo independent-verification method; frontend adds Frontend Design, Impeccable, Pro Max UI, Website Stack, `antislop-ui`, `antislop-human`, `antislop-layoutmobile` for the Worker and Impeccable, Web Design Guidelines, `antislop-ui`, `antislop-human` (owner-designated accessibility/UX review method) and rendered browser evidence for the Verifier; Tailwind tasks add `tailwind` and `react`, pixel-level tasks add `antislop-pixel` (owner decisions 2026-12-01); documentation uses `antislop-copywriting`. Full-stack is the union. Categories (`backend`, `frontend`, `fullstack`, `infrastructure`, `documentation`) come from `cf.py classify` on files and criteria text.

Agent files are generated from the registry (`cf.py gen-agents`, checked by `cf.py doctor` and a test). The `skills:` list in an agent's frontmatter is a fixed preload list, so the bundle is chosen by choosing the agent (for example `flow-worker-frontend`), not by the agent. `cf.py resolve` blocks a role when any mandatory capability is missing, disabled, malformed, drifted from its pinned SKILL.md hash, unresolved, or when the agent's preload manifest differs from the bundle. Nothing is substituted.

Every registered capability now resolves (2026-12-01). The antislop skills come from miqdadbadjuber/anti-slop, plugin 4.0.1 (commit 6437589), which added `antislop-pixel`. Keyword-triggered skills (Tailwind, pixel) change the fixed preload list, so each combination has its own generated agent, for example `flow-worker-frontend-tailwind` or `flow-worker-fullstack-pixel-tailwind`; `cf.py resolve` names the right one and `end verified` checks it. The `tailwind` and `react` skills are local files the owner named; their upstream provenance is unverified.

Official Claude Code behaviour this relies on (code.claude.com sub-agents page): `skills` injects the full skill content at startup, up to 32 names; a missing or disabled skill is skipped with a warning only in the debug log; plugin subagents ignore `hooks`, `mcpServers` and `permissionMode`; `skills` controls preloading, not access, so a subagent can still call unlisted skills through the Skill tool; subagents may spawn subagents up to three layers by default (`CLAUDE_CODE_MAX_SUBAGENT_SPAWN_DEPTH=1` turns it off). The 2.0 note "subagents cannot spawn subagents" is therefore out of date: the Lead still dispatches every role by design, and only the ADHD Planner is given the `Agent` tool.

### Evidence states

Each capability in a bundle record carries `available`, `resolved`, `configured` (true when the agent's manifest matches), and `loaded`, `applied`, `verified` (all `unverified` by default). The strongest honest status written by `resolve` is `configured_resolved_runtime_load_unverified`. `loaded` becomes `observed_in_host_debug_log` only through `cf.py host-evidence`, which reads Claude Code's own `--debug-file` lines (`[Agent: ...] Preloaded skill '...'` and `dispatching to ... model=`). Without a debug log, loading and the effective model stay unverified; the preload line shows the instructions entered the subagent's context, not that they were followed. `applied` and `verified` need the Verifier's independent assessment and are never set by the Worker.

### Trust boundaries (what is and is not enforced)

- Verdict provenance is a nonce bound to hashes of the exact packet, report and check files. It stops stale, hand-written, edited-after-the-fact and cross-attempt verdicts. It does not prove an independent model wrote the verdict: any process that can read the run directory can read the nonce, and a Worker or Verifier with Bash can run `cf.py` itself.
- Plugin subagents cannot carry hooks or `permissionMode`, so a PreToolUse guard on the run directory cannot ship inside the plugin. The Verifier's tool list omits Edit and Write, but it has Bash, so "never edits code" is an instruction, not a sandbox. A project owner who needs a hard boundary has to add `permissions.deny` rules in their own settings.
- The mutation check shows only that a criterion command can fail when the changed files are reverted. It does not prove the command tests the criterion, that the Verifier is right, or that a `regression_guard` claim is honest; those stay the Verifier's judgement. Like the other run files, `mutation-aN.json` is hash-bound to the dispatch, so editing it afterwards is detected, but a holder of the run directory can run `mutate` against a chosen `--base`, and an `unavailable` result removes the gate (it is recorded, not hidden).
- `baseline.json` and the hash in `runs.jsonl` are both plain files. Altering one is detected; altering both consistently is not. An independently held signature or store would be needed for that.
- The Lead is trusted: it holds the nonce, supplies the Codebase Memory `index_status`, and runs `cf.py`. The gates catch mistakes, shortcuts and other roles, not a malicious Lead.
- Pinned SKILL.md hashes are per machine (they hash the installed copy). Re-pin deliberately with `cf.py capabilities --pin`.

### Infrastructure findings

- **Aurelio semantic-router.** Before this work, the repository did not use Aurelio at all: the router is the v1 package, a separate implementation. 2.x now routes with `IndexedRouter` and `FastEmbedEncoder` (BAAI/bge-small-en-v1.5, cached, offline). The threshold 0.70 comes from measured confidences, not a fitted calibration; off-vocabulary tags return NO_MATCH. `--engine v1-lexical` is an explicit fallback that the packet and the completion evidence record.
- **Headroom.** The integration is explicit MCP compression, which is connected. The Claude Code API proxy (127.0.0.1:8787) was not running and the session was not routed through it; the registry reports that as an optional probe. On owner decision the mandatory rule is MCP connectivity. Compression of criteria is blocked by `check-packet`.
- **Codebase Memory.** DeusData `codebase-memory-mcp` 0.12.1. `cf.py preflight` judges the saved `index_status` against git (ready, rooted at this repository, not older than the latest commit, no source file modified after the last scan). Whether retrieved facts were used is visible only in transcripts.

## Design notes (archived)

The 1.x assessment, the 2.0 architecture, roles, lifecycle, model-routing, integration, context and evaluation notes, and the 2.1 command table now live in [archive/councilflow-2.0-design-notes.md](archive/councilflow-2.0-design-notes.md). They are non-normative; this page wins on any conflict. Router and Verifier tiers, model choice by role and the metrics are unchanged from those notes.

## Status and evidence

**Current (2026-12-01).** A real `claude -p "/councilflow:flow ..."` run in a disposable repository (Claude Code 2.1.332, Lead on Sonnet per the skill frontmatter) went through the full enforced workflow and ended `verified` on attempt 2 after a genuine, owner-staged attempt-1 failure: pinned criteria, classification `backend`, preflight PASS for Headroom MCP, the Aurelio router and Codebase Memory, Planner skipped by the size gate, ADHD not triggered, two fresh Workers (different host agent ids), a failing then passing command check, two nonce-bound Verifier verdicts (FAIL, then PASS), and `end verified` accepted only after every gate. The host debug log shows each Worker and Verifier preloading exactly its bundle and running on `claude-sonnet-5-5`. Evidence, sanitized: [`reports/councilflow-2x-mission/`](../reports/councilflow-2x-mission/README.md). An earlier run on the same day reached a PASS verdict but stopped at a JSON transcription error in the Lead, which led to `cf.py save-json`.

**Live run 3 (same day).** Three more real child sessions ended `verified`: a static frontend page (Planner ran; `flow-worker-frontend`, `flow-verifier-frontend` with six `rendered_evidence` entries from a headless browser), a Tailwind page (`flow-worker-frontend-tailwind` with `tailwind` and `react` preloaded), and a four-file persistence task where the ADHD rule fired and `flow-planner-adhd` ran real parallel nested branches (overlapping in the host log; their agent ids match `parallel_evidence`). Two further runs ended `escalated`: one exposed that a rejected Planner draft could not be replaced (fixed: `packet` moves it to `rejected/`), the other was a fixture whose rendered criterion reused a non-rendering command, which CF correctly refused. Evidence: [`reports/councilflow-2x-mission/live-run-3/`](../reports/councilflow-2x-mission/live-run-3/README.md).

Not proven by these runs: full-stack and pixel bundles (resolved and configured, not yet run live), Headroom compression inside a live run (an MCP round-trip canary was run separately), skill application, and any cost saving. `cf.py` checks that `parallel_evidence` and `rendered_evidence` are present, not where they came from.

*Historical 2.0 status:* one real run, PASS on attempt 1 (Planner Sonnet/high, Worker Sonnet/medium, native Verifier Sonnet/high; 245 s, 102k subagent tokens): [`reports/councilflow-2.0-e2e/`](../reports/councilflow-2.0-e2e/README.md).
