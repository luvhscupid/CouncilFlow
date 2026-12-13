# 02 — Target Architecture

## Design principles

1. **Boring council.** The skeleton is a small, predictable state machine. Cleverness lives in skills.
2. **Evidence over claims.** `verified` still needs independent evidence; the machinery to get it is smaller.
3. **Skills are data the workflow delivers**, not hard-wired agents and not something an agent must remember.
4. **Only the Lead speaks to the Owner.** Escalation only on risk or blockage.
5. **Pause, don't die.** A missing or broken tool pauses the run with a fix offer; it never silently degrades and never throws away finished work.
6. **State on disk, not in context.** Long runs survive through files and `cf resume`, not through a bigger Lead window.
7. **No core gate depends on a host hook.** Hooks are optional telemetry (Codex requires hook trust; Cursor has two hook schemas; Gemini differs again).
8. **The Lead dispatches everything.** No nested subagents in the core (Gemini CLI forbids them).
9. **CouncilFlow stays a skill, not a runtime.** `cf` records and checks; the host's own session and subagents do the work. `cf` never calls a model.
10. **Every gate names the failure it prevents** (table in §5). A gate without a named failure is removed.

---

## 1. Roles

| Role | Context | Does | Never |
| :--- | :--- | :--- | :--- |
| **Owner** | Human | Goal, constraints, skill choices, risk decisions, final acceptance | Relays messages between agents |
| **Lead** | Main session (resumable) | Pins criteria, runs `cf` transitions, dispatches roles, passes pointers, decides retry/escalate, talks to Owner, answers routine role questions on the Owner's behalf | Writes Worker code, approves own work, edits `cf`-owned files, invents criteria |
| **Planner** | Fresh subagent, optional | Decomposes, surfaces risks, drafts packet (and `slices.json` from M7) | Talks to Owner, implements, verifies |
| **Worker** | Fresh subagent per attempt | Implements the pinned packet inside its `writes` scope using the delivered skills; runs tests; reports | Edits criteria, issues verdicts |
| **Verifier** | Fresh subagent, independent | Reruns/inspects evidence, judges each criterion, judges whether commands are meaningful, emits nonce-bound verdict | Edits code, sees Planner history, passes against a failing check |

**Planner skip rule:** skip only when every criterion has a command *and* the packet names ≤ 3 files (configurable). The skip is recorded and re-checked at `end`.

**Escalation to the Owner happens only when:**
1. a preflight or mid-run tool/plugin failure pauses the run;
2. a scope violation or wrong-criteria blocker appears;
3. the attempt limit (default 3) is exhausted;
4. an irreversible or high-risk action is needed that the criteria don't already authorize (destructive migration, external publish, auth/security boundary, secrets).

## 2. Lifecycle state machine

```text
 cf start ─► PREFLIGHT ──ok──────────────► PLANNING ──(skip rule)──┐
                 │                            │                    │
                 │ required item missing      ▼ cf packet          │
                 ▼                       DISPATCH_WORKER ◄─────────┘
              PAUSED ◄────────────────────────┤  ▲
   (Owner: retry | skip | abort)  tool fails  │  │ attempt < max
                 │ cf resume                  ▼  │
                 └──────────────────────► CHECK (commands, real tree)
                                              │  [strict: + MUTATION]
                                              ▼
                                       DISPATCH_VERIFIER (nonce)
                                         │            │
                                      PASS          FAIL ─► RETRY ─┘
                                         │            └─► attempt == max ─► ESCALATED
                                         ▼
                                     VERIFIED            (Owner abort anywhere ─► ABANDONED)
```

Terminal: `VERIFIED`, `ESCALATED`, `ABANDONED`. `PAUSED` is not terminal and preserves the attempt number and all evidence.

## 3. Run directory

`.councilflow/v3/<run-id>/` — a new root so 2.x runs (`v2/`) are never mixed or silently revalidated. Exact schemas in `05-spec.md`.

| File | Written by | Purpose |
| :--- | :--- | :--- |
| `run.json` | `cf` only | Status, attempt, current step, pause reason/options, active slice |
| `baseline.json` | `cf start` | Pinned criteria + `max_attempts` + SHA-256 |
| `skills-snapshot.json` | `cf start` | Frozen copy of the resolved skill profile for this run |
| `host.json` | `cf start` | Host capability descriptor from the adapter (what this host can do) |
| `packet-aN.json` | Lead/Planner via `cf packet` | Objective, `writes`, criteria (must match pin), `required_skills` |
| `report-aN.json` | Worker via `cf save-json` | `changed_files`, summary, `skills_read`, blockers — no verdict fields |
| `check-aN.json` | `cf check` | Command results on the real tree, `independent: false` |
| `mutation-aN.json` | `cf mutate` | Strict profile only |
| `dispatch-aN.json` | `cf dispatch` | Verifier nonce + file hashes |
| `verdict-aN.json` | Verifier via `cf save-json` | Per-criterion result + basis, echoes nonce |
| `ledger.jsonl` | `cf` only | Append-only events, `source: cf` |
| `checkpoint.md` | `cf` on every transition | ≤ 2 KB handoff for a fresh Lead |
| `rejected/` | `cf` | Invalid or superseded artifacts, kept for audit |

## 4. Pause, resume, and mid-run failure

**Preflight (`cf preflight`, automatic in `cf start`).** Checks only what the active profile and host descriptor declare: skill files present, declared CLIs on PATH, declared MCP servers configured. Local checks only, no model calls, target < 2 s. This is the Owner's "check availability before work" idea at a cost low enough to always run.

- Required item missing → `PAUSED` with options `retry` (after fixing), `skip` (continue without it, recorded as a gap — refused for items marked `required` unless the Owner explicitly overrides), `abort`.
- Optional item missing → recorded gap, continue.

**Mid-run failure.** When a role reports `blocker_kind: "tool_unavailable"` (or the Lead sees an MCP/CLI error):
1. Lead runs `cf pause <run> --reason … --item <id> --offer "<fix>"`. State flips to `PAUSED`; attempt, packet and evidence are untouched.
2. Lead tells the Owner **once**: what failed, the proposed fix, and the choice — retry, continue without it, or abort.
3. `cf resume <run> --decision retry|skip|abort` restores from `run.json` + `checkpoint.md` and prints the exact next action. Completed attempts are never re-run.
4. The run never pretends a skipped skill was applied: `skip` is written into the ledger and shown in the final summary.

## 5. Gate table (anti-bloat rule)

| Gate | Failure it prevents | Status |
| :--- | :--- | :--- |
| Criteria pin (`baseline.json` SHA-256) | Worker or retry silently dropping/weakening criteria | Kept from 2.x |
| `check-aN.json` with `independent: false` | Treating exit-0 as Verifier approval | Kept |
| Nonce + file hashes (`dispatch-aN.json`) | Stale, hand-written or cross-attempt verdicts; edits after verification | Kept |
| `locked_outcome: "FAIL"` | Re-dispatching Verifiers to shop for PASS | Kept |
| Scope gate (`writes` vs. real git diff) | Unrequested edits outside scope, caught from the tree not self-report | Kept, simplified (git diff + untracked; no case-alias/submodule special cases in default path) |
| Attempt limit | Unbounded retries and spend | Kept |
| Planner-skip re-check at `end` | Skipping planning on a task that grew | Kept |
| Required-skill delivery (`required_skills` in packet, `skills_read` in report) | Agent "forgetting" a chosen skill; Owner copy-pasting skill names | **New** |
| Skill evidence keys (only if a skill's sidecar declares them) | A skill whose method requires an artifact (e.g. screenshot) silently skipped | **New**, opt-in per skill |
| Preflight + `PAUSED` + `cf resume` | Losing an hour of work, or silent degradation, when a tool breaks | **New** |
| `checkpoint.md` ≤ 2 KB | Lead context rot on long runs; slow recovery after compaction | **New** |
| Mutation probe | Tautological commands; test-only changes | **Demoted** to `strict` profile |
| Skill hash-pinning | Supply-chain drift of skill files | **Demoted** to `strict_pins` |
| 20 category agent files | — | **Removed**: 4 role templates + packet injection |
| Mandatory Headroom hook gate | — | **Removed**: optional `context` plugin |
| `capability_application` in verdicts | — | **Removed** from core; a skill may require evidence keys instead |

## 6. Long runs without context rot

1. **Pointer-only Lead loop.** `cf next` returns paths and a ≤ 5-line status, never diffs, logs or file bodies.
2. **Fresh role contexts.** Planner, Worker and Verifier start clean with only the packet and evidence paths.
3. **Rolling `checkpoint.md`.** Rewritten on every transition (and at least every ~20 minutes). A compacted or restarted Lead runs `cf resume <run>` and continues without re-reading old attempts.
4. **Model per role.** The adapter lets the profile set models: e.g. Lead on a strong model (Opus) because it lives longest; Planner/Worker on a cheaper standard model (Sonnet) because their jobs are deliberately simple; Verifier strong. These are profile defaults, not core rules.
5. **Optional `context` plugin slot.** Headroom (or any compressor) registers as a `context` plugin for the Lead. The core never blocks on it. An Owner who wants it on every run marks it `required` in their own profile — then preflight enforces it *for that user only*. It becomes a recommended default only after the M8 benchmark shows a CPAT win.

## 7. Deliberately not in core

Parallel Workers · mandatory compression · ADR-001 adaptive ledger · category/pixel/fullstack agents · ADHD nested-subagent planner · dashboard · any process that can control or run the workflow on its own · any model call from `cf`.
