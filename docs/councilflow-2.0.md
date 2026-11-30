# CouncilFlow 2.0

Four roles, one owner, evidence-gated. Invoke with `/councilflow:flow <task>` (Claude Code plugin).

| Piece | Path |
|---|---|
| Lead instructions (the skill) | `plugins/councilflow/skills/flow/SKILL.md` |
| Planner / Worker / Verifier | `plugins/councilflow/agents/flow-{planner,worker,verifier}.md` |
| Helper (run driver, packet builder, handoff checks, log, metrics; about 465 lines in 2.1) | `plugins/councilflow/skills/flow/scripts/cf.py` |
| Router tiers | `plugins/councilflow/skills/flow/routes.json` |
| Tests | `tests/test_flow_v2.py` |

v1 (`/councilflow:run` and the Codex `$council-flow` skill) is untouched and still works. 2.0 sits next to it until real runs show it is better. See "Status and evidence".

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

The Lead dispatches every role, because Claude Code subagents cannot spawn subagents. "Worker output goes straight to the Verifier" is therefore implemented as: the Lead forwards the report *path* and does not read or summarize the report first.

## 3. Roles and communication

| Role | Gets | Returns | Cannot |
|---|---|---|---|
| **Lead** | the user | the final result to the user | write code when it delegates; play a role; trust the Planner blindly |
| **Planner** | objective, why, scope, criteria verbatim, constraints, known files | one JSON packet draft plus `route_tags`, a tier recommendation and `risks` | edit, run Bash, talk to the user, reword criteria (it may only raise `questions`) |
| **Worker** | one packet path | `{status, changed_files, commands[{cmd,exit}], blocker}` | choose models, change requirements, issue a verdict (`cf.py` rejects `verdict`/`approved`/`self_review` keys), guess when blocked |
| **Verifier** | packet path, report path, Planner `risks` | `{verdict, criteria[{id,result,evidence}], commands, regressions, corrections, optional}` | edit files (no Edit/Write tools), mark a criterion `pass` without evidence |

Tool lists in the frontmatter enforce the boundaries: only the Worker has Edit/Write, the Planner has no Bash, and no role has Agent. `tests/test_flow_v2.py` checks these.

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

Every integration is optional at runtime. When one is missing, the Lead skips that step, uses the fallback (uncompressed context, Grep/Read, the Worker's built-in minimal-diff rule, the Planner recommendation) and names the gap in the final report.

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

One real run so far, PASS on attempt 1 (Planner Sonnet/high, Worker Sonnet/medium, native Verifier Sonnet/high; 245 s, 102k subagent tokens). Details, evidence and what it did **not** exercise: [`reports/councilflow-2.0-e2e/`](../reports/councilflow-2.0-e2e/README.md). The live retry path, a Sonnet-driven Lead and Headroom/Codebase Memory in a live run are still unproven.

The 2.1 commands are tested offline only and have not yet been exercised in a live run. The token and Lead-effort savings are therefore a design goal, not a measurement.
