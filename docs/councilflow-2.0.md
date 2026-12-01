# CouncilFlow 2.x

Four roles, evidence-gated, native to Claude Code. Invoke with `/councilflow:flow <task>` (Claude Code plugin). The roles are **Lead, Planner, Worker, Verifier**: Owner → Lead → Planner (when required) → Worker → Verifier → Lead → completion. This page is the 2.x contract. Sections numbered 1 to 9 and the "CouncilFlow 2.1" table are the original 2.0/2.1 design notes; where they disagree with "Current contract" below, the current contract wins and the note says so.

| Piece | Path |
|---|---|
| Lead instructions (the skill) | `plugins/councilflow/skills/flow/SKILL.md` |
| Planner / Worker / Verifier agents, one per role and category (generated) | `plugins/councilflow/agents/flow-*.md` (`cf.py gen-agents`) |
| Helper: run driver, pinning, packet builder, gates, evidence, log, metrics | `plugins/councilflow/skills/flow/scripts/cf.py` |
| Capability registry, classification, probes, bundles, agent rendering | `plugins/councilflow/skills/flow/capabilities.json`, `scripts/cfcaps.py`, `templates/` |
| Router tiers | `plugins/councilflow/skills/flow/routes.json` |
| Tests | `tests/test_flow_v2.py`, `tests/test_flow_integrity.py`, `tests/test_flow_capabilities.py` |

Scope statements, all owner decisions: 2.x is native to Claude Code. Codex support for 2.x is a possible future extension and is **not implemented or tested**. v1 (the Codex `$council-flow` skill with five roles, and `/councilflow:run`) is frozen legacy functionality and unchanged. v1's `routing/` package stays in the repository because `cf.py` imports it for the explicit `--engine v1-lexical` fallback and its route-config validation; the default router is Aurelio Labs' semantic-router. CouncilFlow is a skill/plugin workflow that uses the host's models, tools and subagents. It is not a standalone runtime.

## Current contract

**Lead** is the main session and the enforcement authority. It pins the criteria, classifies the task with deterministic rules, runs the infrastructure preflight, resolves each role's mandatory bundle, dispatches every role (except ADHD's branches, which the ADHD Planner spawns), and refuses completion without evidence. It never delegates capability selection to the Worker or Verifier, and never implements when it delegates.

**Planner** decomposes, finds risks and writes the packet draft. It is skipped only by the size gate: every criterion has a `command` and the packet names at most 3 files. `cf.py packet --planner skipped` refuses the skip otherwise, and `end verified` re-checks it. Skipping the Planner skips nothing else: preflight, the Worker and Verifier bundles, the command check and the independent Verifier all still run. ADHD runs inside `flow-planner-adhd` only when the fixed trigger rule fires (`cf.py adhd`): an unresolved decision with two or more materially different approaches and an impact area, with no owner-specified approach and not a known-root-cause bug, syntax fix or routine maintenance.

**Worker** is a fresh instance per attempt. It applies the preloaded methodology bundle and implements the pinned criteria without changing them. It may not issue a verdict, approve its own work or claim that skills were loaded (`check-report` rejects `verdict`, `approved`, `self_review`, `skills_loaded`).

**Verifier** judges independently. It reruns the commands, inspects the change, and for every criterion with a `command` records whether that command would fail if the criterion were unmet (`command_assessments`). It cannot pass a criterion whose command it judged meaningless. A frontend Verifier must also list `rendered_evidence`.

**Command-only tasks** produce two distinct results that are never merged. Result A, `cf.py check`, runs the criterion commands and writes `check-aN.json` (`independent: false`). Result B is the Verifier's nonce-bound verdict. `end verified` needs both. A failing check goes straight to retry; a passing check still goes to the Verifier. There is no blacklist of "suspicious" commands: the Verifier's judgement is the control, and the live run is the evidence of how well it works.

**Pinned criteria.** `cf.py start --criteria FILE` writes `baseline.json` (id, text and command per criterion, in order, canonical UTF-8 JSON with sorted keys and no whitespace, SHA-256) and records the hash in `runs.jsonl`. Every packet, retry included, must equal the pin exactly; `check`, `next`, `packet`, `retry` and `end` all validate against it. A hash proves consistency with a pinned value, not who wrote the file.

**Completion** (`cf.py end ID verified`) is derived from the run directory, never from a claim: pinned baseline matching the log; contiguous attempts, each earlier one failed; valid report; passing command check for all-command packets; a recorded Verifier dispatch whose packet/report/check hashes still match; a PASS verdict that echoes the dispatch nonce; classification; a passing preflight for this registry; the planner gate (and a current Planner bundle if it ran; an ADHD result if it fired); non-blocked Worker and Verifier bundles for the final attempt; and model evidence with no mismatch. `log` cannot write `start` or `end` events.

**Failure and retry.** FAIL needs corrections. A fresh Worker gets the same criteria plus `prior_failure`. Three attempts, then escalate. An invalid verdict is set aside under `rejected/` and the Verifier is re-dispatched with a new nonce; a valid FAIL or PASS can never be re-rolled.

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
- `baseline.json` and the hash in `runs.jsonl` are both plain files. Altering one is detected; altering both consistently is not. An independently held signature or store would be needed for that.
- The Lead is trusted: it holds the nonce, supplies the Codebase Memory `index_status`, and runs `cf.py`. The gates catch mistakes, shortcuts and other roles, not a malicious Lead.
- Pinned SKILL.md hashes are per machine (they hash the installed copy). Re-pin deliberately with `cf.py capabilities --pin`.

### Infrastructure findings

- **Aurelio semantic-router.** Before this work, the repository did not use Aurelio at all: the router is the v1 package, a separate implementation. 2.x now routes with `IndexedRouter` and `FastEmbedEncoder` (BAAI/bge-small-en-v1.5, cached, offline). The threshold 0.70 comes from measured confidences, not a fitted calibration; off-vocabulary tags return NO_MATCH. `--engine v1-lexical` is an explicit fallback that the packet and the completion evidence record.
- **Headroom.** The integration is explicit MCP compression, which is connected. The Claude Code API proxy (127.0.0.1:8787) was not running and the session was not routed through it; the registry reports that as an optional probe. On owner decision the mandatory rule is MCP connectivity. Compression of criteria is blocked by `check-packet`.
- **Codebase Memory.** DeusData `codebase-memory-mcp` 0.12.1. `cf.py preflight` judges the saved `index_status` against git (ready, rooted at this repository, not older than the latest commit, no source file modified after the last scan). Whether retrieved facts were used is visible only in transcripts.

Router and Verifier tiers, model choice by role and the metrics are unchanged from the notes below.

## 1. Assessment of CouncilFlow 1.x

What was inspected: `SKILL.md`, the plugin skill and agents, `scripts/` (about 4,000 lines), `routing/`, the builder and the 42 test files. Runtime behavior was checked against the code, not against the docs.

| Finding | Effect | 2.0 decision |
|---|---|---|
| Five roles. The Tester runs the checks, then the Reviewer reruns the same deterministic command and compares SHA-256 hashes of the output. | Two fresh agents read the same candidate and run the same commands. | Merged into a single **Verifier** that reruns the checks itself. |
| The Planner both starts the run and does a final "plan.check". | The Planner is invoked twice; the final check repeats the Reviewer's work. | Removed. The Planner's job ends at the packet. The Verifier is the only judge. |
| Every handoff is a council-flow 1.0/1.1 JSON envelope, validated by `contracts.py` (1,328 lines), with causal ordering, actor bindings and hashes. | Most of the Manager's tokens go to ceremony. Agents must read communication.md, roles.md, roles.yaml and host-claude.md before acting. | Three small JSON shapes (packet, report, verdict), checked by `cf.py` (about 230 lines in 2.0; about 465 in 2.1, see below). Agents read one file: their own. |
| The model is "inherited" everywhere. The only model input is `model_hint`, treated as advice. | No static Lead or Planner tier. The Worker tier is unmanaged. | Static Lead (Sonnet/medium) and Planner (Sonnet/high) set in frontmatter. The Worker tier is chosen per dispatch. |
| The semantic router (`routing/`) is real and deterministic, but off by default, ships no route config, and does not influence dispatch. | Dead weight in practice. | Ships with a tier config, and its output is enforced as a minimum Worker tier and as the Verifier tier. |
| Codebase Memory is wired in through `references/codebase-memory.md`, for the Manager only. | Workers and the Reviewer rediscover the same code. | All four roles get the graph tools they need (read-only, except the Lead refreshing the index). |
| Headroom and Ponytail are not referenced anywhere. | n/a | Integrated where they do real work (section 6). |
| A real end-to-end proof exists only for v1 runs recorded under `reports/`. | n/a | 2.0 has one real run so far (section 9). |

What was kept: fresh contexts per role, "the Manager/Lead does not implement", "no self-approval", "criteria are fixed per task, and retries must not weaken them", independent reruns of commands, "never simulate agents", the router package (reused, not copied), and the Codebase Memory guidance.

## 2. Architecture

```mermaid
flowchart LR
  U((User)) <--> L[Lead<br/>main session<br/>Sonnet / medium]
  L -- task definition --> P[Planner<br/>Sonnet / high<br/>read-only]
  P -- packet draft + tier rec --> L
  L -- route_tags --> R{{Semantic Router<br/>cf.py route}}
  R -- worker floor, verifier tier --> L
  L -- packet-aN.json --> W[Worker<br/>fresh per attempt<br/>Sonnet med / Sonnet high / Opus]
  W -- report-aN.json --> V[Verifier<br/>router tier<br/>no edit tools]
  L -- criteria + risks --> V
  V -- verdict-aN.json --> L
  L -. FAIL: fresh Worker + corrections .-> W
```

*(2.0 note, superseded: Claude Code allows nested subagents; see Current contract.)* The Lead dispatches every role by design. "Worker output goes straight to the Verifier" is therefore implemented as: the Lead forwards the report *path* and does not read or summarize the report first.

## 3. Roles and communication

| Role | Gets | Returns | Cannot |
|---|---|---|---|
| **Lead** | the user | the final result to the user | write code when it delegates; play a role; trust the Planner blindly |
| **Planner** | objective, why, scope, criteria verbatim, constraints, known files | one JSON packet draft plus `route_tags`, a tier recommendation and `risks` | edit, run Bash, talk to the user, reword criteria (it may only raise `questions`) |
| **Worker** | one packet path | `{status, changed_files, commands[{cmd,exit}], blocker}` | choose models, change requirements, issue a verdict (`cf.py` rejects `verdict`/`approved`/`self_review` keys), guess when blocked |
| **Verifier** | packet path, report path, Planner `risks` | `{verdict, criteria[{id,result,evidence}], commands, regressions, corrections, optional}` | edit files (no Edit/Write tools), mark a criterion `pass` without evidence |

Tool lists in the frontmatter set the boundaries: only the Worker has Edit/Write, the Planner has no Bash, and only `flow-planner-adhd` has Agent. `tests/test_flow_v2.py` checks these. The Verifier still has Bash, so this is not a sandbox (see Trust boundaries).

## 4. Lifecycle

```mermaid
sequenceDiagram
  participant U as User
  participant L as Lead
  participant P as Planner
  participant W as Worker (fresh)
  participant V as Verifier
  U->>L: task
  L->>U: questions (only if unclear)
  L->>P: task definition + fixed criteria
  P->>L: packet draft, route_tags, tier rec, risks
  L->>L: compare criteria, cf.py route, choose tiers, cf.py check-packet
  L->>W: packet-a1.json (model/effort set)
  W->>L: report-a1.json (cf.py check-report)
  L->>V: packet + report paths + risks
  V->>L: verdict-a1.json (cf.py check-verdict -> next)
  alt next = retry
    L->>W: packet-a2.json (same criteria + prior_failure), new instance
  else next = escalate (attempt 3)
    L->>U: what still fails, the evidence, the options
  end
  L->>U: verified result + evidence
```

The Lead may skip the Planner and the Worker for trivial edits (a typo, a rename, a one-liner) and do the edit itself. It still dispatches the Verifier unless the user declines. Spinning up three agents for a one-word fix is the "unnecessary agent invocation" the metrics count.

## 5. Model routing

| Role | How the model is chosen | Mechanism |
|---|---|---|
| Lead | static Sonnet/medium | `model: sonnet`, `effort: medium` in the skill's frontmatter |
| Planner | static Sonnet/high | agent frontmatter; the Lead passes no override |
| Worker | `max(Planner recommendation, router floor)`, with any lowering justified in `worker.override_reason` | Agent tool `model` and `effort` per dispatch; `cf.py check-packet` enforces the allowed tiers and the floor |
| Verifier | router `verifier` tier, otherwise the Worker's tier | Agent tool `model` and `effort` per dispatch |

**Division of labor.** The Planner gives a reasoned recommendation. The router is a deterministic second opinion that sets a floor and picks the grader, so the Planner never chooses who grades its plan. The router cannot touch the Lead or Planner tiers: its config only contains Worker and Verifier tiers, and a test enforces that.

**Router limit, stated plainly.** v1's lexical scorer computes `(overlap / max(len))²`, which collapses on long free text. So the router classifies the Planner's `route_tags`, a phrase from a fixed vocabulary, not the raw task. Off-vocabulary input returns NO_MATCH, and the Lead then uses the Planner's recommendation alone. The vector router (FastEmbed) is available in the same package if paraphrase tolerance becomes necessary.

**Runtime capability (observed, Claude Code 2.1.332).** The Agent tool accepts `model` ∈ {sonnet, opus, haiku, fable} and `effort` ∈ {low … max}. Agent frontmatter `model`/`effort` is used by Anthropic's official `claude-security` plugin. Skill frontmatter `model` is documented in the official plugin-dev docs. Skill frontmatter `effort` is used by third-party plugins but was **not** independently confirmed to take effect. Unsupported values: `cf.py` rejects them before dispatch. If the runtime rejects a value anyway, the Lead retries without `effort`, then without `model`, and discloses the downgrade.

## 6. Integrations: what each one does

| Integration | What it actually is (inspected) | Job in the pipeline | Not used for |
|---|---|---|---|
| **Headroom** | an MCP server with `headroom_compress` (stores the original and returns compressed text plus a hash), `headroom_retrieve` and `headroom_stats` | The Lead compresses long *background* (discussion history, big tool outputs) before writing the Planner input or the packet `context`. The Worker and Planner can `headroom_retrieve` a hash when they need the full text. `headroom_stats` goes into the run log. | Criteria, constraints, files, instructions, tests, objective: `cf.py check-packet` rejects any compression marker in those fields. |
| **Codebase Memory** | an MCP server with a code graph (`search_graph`, `get_code_snippet`, `trace_path`, `get_architecture`, `index_status`, `detect_changes`, `index_repository`) | Lead: first orientation and an incremental re-index after a PASS. Planner: gathering context, with each fact confirmed by Read. Worker: targeted snippets before any broad scan. Verifier: `detect_changes` and conventions. | Truth. Load-bearing facts are confirmed against files, and stale results are possible until a re-index. |
| **Ponytail** | a prompt-only Claude Code skill: "smallest complete change", review and debt modes. It has no runtime or API. | The Worker invokes `ponytail:ponytail` (full) before editing, so diffs stay minimal. The Verifier flags unneeded code and `shortcut:` comments as `optional`, which never fails a task on its own. | Gating. "Smaller" is a quality signal, not an acceptance criterion. Its review mode overlaps with the Verifier, so it is not called separately. |
| **Semantic Router** | v1's `routing/` package (lexical plus vector, deterministic, hashed decisions) | Worker floor and Verifier tier (section 5). | Lead/Planner models, dispatch, scope. |

*(2.0 note, superseded.)* Integrations are no longer optional: a missing mandatory capability blocks the affected role (Current contract, Mandatory capabilities).

## 7. Context management

```mermaid
flowchart TB
  H[Full user discussion] -->|Lead keeps decisions only;<br/>headroom_compress background| TD[Task definition]
  TD --> P[Planner]
  CM[(Codebase Memory)] --> P
  P --> D[Packet draft]
  D -->|drop risks, questions, route_tags| PK[Worker packet<br/>fields: objective, context, instructions,<br/>files, constraints, criteria, tests, decisions, worker]
  D -->|risks only| V
  PK --> W[Worker]
  PK --> V[Verifier]
  W -->|report path| V
```

- The Worker never sees the discussion, the Planner's reasoning or earlier Workers. A retry gets the same packet plus `prior_failure`, which holds the Verifier's corrections and nothing else.
- The Verifier sees the criteria, the Planner's risks, the real diff and its own command output. It never sees the plan's reasoning, so it cannot be anchored by it.
- `cf.py check-packet` prints `packet_chars`. The Lead logs it per dispatch, so `cf.py metrics` reports average context per role.

## 8. Verification and retry

- *(2.2 note, superseded: an all-command packet no longer skips the Verifier; `cf.py check` writes `check-aN.json`, never a verdict.)*
- **PASS** is valid only if every criterion is `pass` with evidence and `regressions` is empty. A missing criterion result, `unverified`, or a regression makes a PASS `invalid`, and the Lead re-dispatches the Verifier.
- **FAIL** must carry `corrections` (fix, location, repro).
- `cf.py check-verdict` returns `next`: `done`, `retry` (attempt < max, default 3) or `escalate`.
- A retry packet must keep identical `criteria` and the same `task_id`, use a higher `attempt`, and include `prior_failure`. Otherwise `check-packet --original` rejects it.
- The Lead may raise the Worker one tier on a capability failure. The criteria never change.

## 9. Evaluation

**Metrics** (`cf.py metrics runs.jsonl`). The primary metric is *time and cost per verified result*.

`completion_rate`, `first_pass_rate`, `verification_pass_rate`, `retries_per_task`, `regression_tasks`, `seconds_per_verified_result`, `tokens_per_verified_result`, `usd_per_verified_result`, `avg_packet_chars_by_role`, `rediscovery_reads_per_task`.

Tokens and USD are only as good as what the Agent tool reports back. The Lead logs whatever it reports.

**What is tested, and how:**

| Scenario | Kind | Where |
|---|---|---|
| Valid packet; compressed context allowed, compressed criteria rejected | offline unit | `test_flow_v2.py::PacketTests` |
| Unsupported model configurations (haiku Worker, `low` effort, unknown model, missing effort) | offline unit | `test_unsupported_worker_tiers_rejected` |
| Router floor enforced, and override needs a reason | offline unit | `test_router_floor_enforced_unless_overridden` |
| Retry cannot weaken criteria and must carry the failure | offline unit | `test_retry_cannot_change_criteria` |
| Worker self-approval rejected; blocked report needs a reason | offline unit | `ReportTests` |
| Verifier PASS with unverified, missing or regression results rejected; FAIL → retry → escalate at attempt 3 | offline unit | `VerdictTests` |
| Router tiers, NO_MATCH fallback, router never emits Lead/Planner tiers | offline unit | `RouteAndMetricsTests` |
| Metrics arithmetic | offline unit | `test_metrics` |
| 2.1: `packet` (route embedded, floor raise, invalid draft writes nothing) and `retry` (criteria identical, PASS refused, escalate at max, blocked report) | offline unit | `PacketRetryTests` |
| 2.1: `next` for every action, read-only check | offline unit | `NextTests` |
| 2.1: duplicate-safe `log`, `start`/`end` seconds, deduped `metrics` on a real 10-event log (325,980 tokens per verified result) | offline unit | `RunLogTests` |
| 2.1: `check-report` and `check-packet` warnings (non-blocking) | offline unit | `WarningTests` |
| 2.1: `doctor` passes on the repo and fails on injected defects | offline unit | `DoctorTests` |
| Role tool boundaries and static models in frontmatter | offline static | `AgentFileTests` |
| A real Planner → Worker → Verifier run with real model dispatch | **real, end to end** | section "Status and evidence" |
| Ambiguous request handling, grilling, Lead-does-it-itself | **not tested**: these are Lead judgment calls, and there is no harness to drive the main session | n/a |
| Missing integration at runtime | covered by instructions only | SKILL.md "Capability handling" |

The offline tests check the rules at each handoff. They are not proof that agents behave. Only real runs are.

## CouncilFlow 2.1

2.1 changes the Lead's job from hand-building files to running one `cf.py` command per step, to spend fewer Lead tokens, make it hard to lose its place, and stop hand-built packets. Roles, role boundaries and every validation rule are unchanged; the new commands reuse `check_packet`, `check_report` and `check_verdict`. The helper is a deterministic utility: it never dispatches agents, calls a model or uses the network. The Lead still dispatches every role.

| Command | What it does |
|---|---|
| `start ID --runs LOG` | Logs the start event (duplicate-safe) and creates the run directory next to the log. |
| `packet DRAFT --task-id ID --dir DIR` | Builds `packet-a1.json` from the Planner draft: adds task_id and attempt, embeds the router output, raises a below-floor Worker to the floor, drops risks/route_tags/questions, validates, writes `risks.json`, and prints tiers, questions and criteria ids. Writes nothing when invalid. |
| `next DIR` | Read-only. Prints the single next action: `plan`, `dispatch_worker`, `dispatch_verifier`, `blocked`, `retry`, `done`, `escalate` or `fix_invalid`. |
| `retry PACKET VERDICT_OR_REPORT` | Writes `packet-a<N+1>.json` with identical criteria and `prior_failure` from the verdict corrections (or a blocked report's blocker). Refuses PASS; exits 2 with `escalate` at max attempts. |
| `end ID OUTCOME --runs LOG` | Logs the end event with seconds computed from the task's start event. |
| `doctor` | Checks Python, `routes.json`, the v1 router import, the three agent files and their tool boundaries. Exit 2 on any failure. |
| `route`, `check-packet`, `check-report`, `check-verdict`, `log`, `metrics` | Unchanged. `log` and `metrics` now ignore exact duplicate events, and `metrics` averages `packet_chars` only over dispatches that recorded it. `check-report` and `check-packet` also print non-blocking `warnings` (files outside the packet scope, packets over 12,000 chars). |

`SKILL.md` shrank from 6,585 to about 4,700 characters.

## Status and evidence

**Current (2026-12-01).** A real `claude -p "/councilflow:flow ..."` run in a disposable repository (Claude Code 2.1.332, Lead on Sonnet per the skill frontmatter) went through the full enforced workflow and ended `verified` on attempt 2 after a genuine, owner-staged attempt-1 failure: pinned criteria, classification `backend`, preflight PASS for Headroom MCP, the Aurelio router and Codebase Memory, Planner skipped by the size gate, ADHD not triggered, two fresh Workers (different host agent ids), a failing then passing command check, two nonce-bound Verifier verdicts (FAIL, then PASS), and `end verified` accepted only after every gate. The host debug log shows each Worker and Verifier preloading exactly its bundle and running on `claude-sonnet-5-5`. Evidence, sanitized: [`reports/councilflow-2x-mission/`](../reports/councilflow-2x-mission/README.md). An earlier run on the same day reached a PASS verdict but stopped at a JSON transcription error in the Lead, which led to `cf.py save-json`.

**Live run 3 (same day).** Three more real child sessions ended `verified`: a static frontend page (Planner ran; `flow-worker-frontend`, `flow-verifier-frontend` with six `rendered_evidence` entries from a headless browser), a Tailwind page (`flow-worker-frontend-tailwind` with `tailwind` and `react` preloaded), and a four-file persistence task where the ADHD rule fired and `flow-planner-adhd` ran real parallel nested branches (overlapping in the host log; their agent ids match `parallel_evidence`). Two further runs ended `escalated`: one exposed that a rejected Planner draft could not be replaced (fixed: `packet` moves it to `rejected/`), the other was a fixture whose rendered criterion reused a non-rendering command, which CF correctly refused. Evidence: [`reports/councilflow-2x-mission/live-run-3/`](../reports/councilflow-2x-mission/live-run-3/README.md).

Not proven by these runs: full-stack and pixel bundles (resolved and configured, not yet run live), Headroom compression inside a live run (an MCP round-trip canary was run separately), skill application, and any cost saving. `cf.py` checks that `parallel_evidence` and `rendered_evidence` are present, not where they came from.

*Historical 2.0 status:* one real run, PASS on attempt 1 (Planner Sonnet/high, Worker Sonnet/medium, native Verifier Sonnet/high; 245 s, 102k subagent tokens): [`reports/councilflow-2.0-e2e/`](../reports/councilflow-2.0-e2e/README.md).
