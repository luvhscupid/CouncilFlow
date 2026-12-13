# 02 — Target Architecture (CouncilFlow 3.0)

## Design principles

1. **Boring core.** The council is a small, predictable state machine. Cleverness lives in optional skills, not in the skeleton.
2. **Evidence over claims.** Completion still requires independent evidence. The *amount* of machinery used to obtain that evidence is reduced.
3. **Skills are data + instructions, not hard-wired agents.** Chosen skills are declared, loaded, and checked by the workflow.
4. **Only the Lead speaks to the Owner.** Escalation only on risk or unrecoverable blockage.
5. **Fail soft when possible.** Missing optional capability → warn and continue or pause for Owner decision. Missing mandatory (for the chosen skill set) → pause with a concrete fix, do not silently degrade or end the run.
6. **Small increments.** Every milestone leaves a working, testable system.

## Roles (unchanged set, clarified responsibilities)

| Role | Who | Responsibilities | May not |
|------|-----|------------------|---------|
| **Owner** | Human | Goal, scope, risk decisions, final acceptance, skill selection at install/run | — |
| **Lead** | Main session | Pin criteria, classify, select/confirm skills for the run, dispatch roles, transport artifacts, decide retry/escalate, talk to Owner | Implement the change, approve its own work, invent criteria, bypass gates |
| **Planner** | Fresh subagent (when required) | Decompose, surface risks, produce packet draft | Talk to Owner, implement, verify |
| **Worker** | Fresh subagent per attempt | Implement the pinned packet under the declared skill set | Approve own work, change criteria, issue verdict |
| **Verifier** | Fresh subagent | Independent judgement against criteria + evidence rules of the active skills | Implement, plan, talk to Owner |

Planner skip rule (kept, simplified): skip only when every criterion has a command *and* the packet names ≤ N files (N configurable, default 3). The skip is still recorded and re-checked at completion.

## High-level flow

```text
Owner
  │  /councilflow:flow <task>   (or host equivalent)
  ▼
Lead
  │  understand → pin criteria → preflight (skills + host caps)
  │  optional: brief skill already ran
  ▼
Planner?  ──yes──► packet draft ──► Lead reviews / accepts
  │ no (size gate)
  ▼
Worker (fresh, attempt N)  ──► report + changed files
  ▼
Command check (if any criteria have commands)   [simple, real tree]
  ▼
Verifier (fresh)  ──► nonce-bound verdict + evidence
  ▼
Lead
  │  PASS + checks green → end verified
  │  FAIL → retry (new Worker) or escalate
  │  blocked / risky → escalate to Owner (pause, do not end)
  ▼
Owner (only on escalate or final result)
```

## State and artifacts (simplified)

Run directory: `.councilflow/v3/<task-id>/` (new major to avoid silent mixing with 2.x).

Minimal required artifacts per attempt:

- `baseline.json` — pinned criteria (id, text, optional command) + SHA-256.
- `packet-aN.json` — objective, files, instructions, criteria (must match pin), declared skills.
- `report-aN.json` — Worker output (changed_files, summary). No self-verdict fields.
- `check-aN.json` — result of running command criteria on the real tree (when present).
- `dispatch-aN.json` — Verifier dispatch record with nonce.
- `verdict-aN.json` — Verifier result; must echo nonce; each criterion has result + basis.
- `runs.jsonl` / ledger — append-only events from the CLI (`source: cf`).

Optional / profile-driven:

- Mutation / discrimination probe results (strict profile only).
- Tool-use log (if host hooks available).
- Skill-application evidence (if a skill requires it).

**Pin and nonce** are retained: they are low-cost and prevent the most common class of "wrong criteria / wrong dispatch" mistakes.

**What is demoted from the default path:** full mutation discrimination, start-snapshot complexity, capability_application lists, category-specific agent files. They may exist behind a `--strict` or skill-activated profile.

## Failure handling

| Situation | Behaviour | Failure prevented |
|-----------|-----------|-------------------|
| Criteria unclear | Lead asks Owner once, then pins | Ambiguous success |
| Mandatory skill/capability missing at preflight | Pause; tell Owner what is missing and how to install/enable; resume on decision | Starting work that cannot be completed under the chosen skill set |
| Optional capability missing | Warn; continue without it; record the gap | Unnecessary hard stop |
| Worker report invalid / tree mismatch | `next` returns invalid; Lead must fix or retry | Stale or invented evidence |
| Verifier FAIL | Fresh Worker with prior_failure context; attempt limit enforced | Infinite loops / silent acceptance of bad work |
| Attempt limit reached | Escalate to Owner with summary | Unbounded spend |
| Mid-task host/plugin failure | Pause; surface error + suggested fix; do not end the run | Lost work / forced restart |
| Risky action (scope expansion, destructive, secrets) | Escalate; Lead does not decide alone | Unauthorized risk |

## Diagrams

### Role and data flow

```text
                    ┌─────────────┐
                    │   Owner     │
                    └──────┬──────┘
                           │ task / decisions
                    ┌──────▼──────┐
              ┌─────┤    Lead     ├─────┐
              │     └──────┬──────┘     │
              │            │            │
         packet draft  dispatch     verdict
              │            │            │
       ┌──────▼──────┐ ┌───▼────┐ ┌─────▼─────┐
       │   Planner   │ │ Worker │ │  Verifier │
       └─────────────┘ └───┬────┘ └─────┬─────┘
                           │            │
                           └──── report ┘
                                 │
                           evidence files
                           (run directory)
```

### Skill enforcement (conceptual)

```text
Installer / run-start interview
        │
        ▼
  skill-set.json  (declared skills + versions/hashes)
        │
        ▼
  Lead preflight ──► resolve each skill for host
        │
        ├── missing mandatory → pause + fix options
        └── ok → inject into Planner/Worker/Verifier contexts
                    │
                    ▼
              workflow gates check
              "required evidence from skill X present?"
```

## Relationship to Owner goals

| Goal | How architecture addresses it |
|------|-------------------------------|
| 1. Boring reliable skeleton | Small role set, simplified artifacts, demoted heavy gates |
| 2. Skills out of core + installer | See 03-skills-and-installer.md |
| 3. Chosen skills enforced by workflow | Declared skill-set + preflight + gate checks, not prompt memory |
| 4. Global plugin / mostly any host | Core + thin adapters (04) |
| 5. Mid-task plugin failure → pause, offer fix | Explicit pause/resume path; preflight reduces incidence |
| 6. Only Lead talks to Owner | Preserved; escalation only on risk/block |
| 7. Long runs without context rot | Explicit state files; short role contexts; compression optional/external |

## What this deliberately does *not* include in core

- Multiple concurrent Workers (see open questions).
- Mandatory context compression.
- Adaptive requirements ledger / multi-domain project state (ADR-001 track).
- Pixel / fullstack / category agent proliferation.
- A second orchestration runtime or dashboard that can control the workflow.