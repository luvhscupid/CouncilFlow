# CouncilFlow 3.0 Plan

**Reviewed commit:** `e0c142f01b3d8567cdb238d6a6845f84950e66d7` (main, "Record integration/councilflow-corrections-2026-11-11 as merged; keep main's content").  
**Date of review:** 2026-12-13.  
**Status:** Planning only. No code, commits, or pushes were made.

## What this package is

A complete, evidence-based plan for CouncilFlow 3.0. It reviews the current 2.x product against the Owner's stated 3.0 direction, recommends architecture, skills model, host portability approach, a phased roadmap, risks, migration, and handoff instructions that a coding agent can execute milestone by milestone.

## Reading order

1. **00-README.md** (this file) — summary, decisions needed, consistency notes.
2. **01-current-state-review.md** — what works, what is broken, what is unproven, what is over-built. Claims are labeled verified / inferred / speculation. Existing plans are classified.
3. **02-target-architecture.md** — proposed 3.0 roles, flow, state, failure handling, diagrams. Challenges the Owner's goals where evidence supports disagreement.
4. **03-skills-and-installer.md** — how skills leave the core, the installer interview, enforcement by the workflow.
5. **04-host-portability.md** — what each major host actually supports today, with sources; adapter strategy.
6. **05-roadmap.md** — milestones with tasks, dependencies, acceptance criteria, and how to test them. Small increments only.
7. **06-risks-and-open-questions.md** — risks, the undecided items (multi-Worker, Lead compression), recommendations.
8. **07-migration-from-2.x.md** — how existing 2.x runs, plugins, and mental models map forward.
9. **08-handoff.md** — executable instructions for a coding agent, one milestone at a time.

## Executive summary of recommendations

**Keep:** The four-role skeleton (Lead, Planner, Worker, Verifier), the principle that only the Lead talks to the Owner, evidence-gated completion, fresh Worker per attempt, independent Verifier, and the pin/nonce ideas in simplified form.

**Simplify aggressively:** Remove or demote the mutation-probe machinery, specialized category agent files, capability-application tracking in verdicts, ADHD parallel branches, and most of the fail-closed tree/snapshot/redaction complexity from the *core* path. These solved real integrity problems but have demonstrably stalled development and burned usage limits (Owner statement + multiple corrective passes visible in RELEASE.md and reports). Every remaining gate must name the concrete failure it prevents.

**Make skills external:** Core ships a boring, reliable council that knows how to load and enforce a declared skill set. Skills (methodology, domain, host-specific) live outside the core and are selected at install or run-start via a short interview. The workflow state machine, not prompt memory, enforces that chosen skills were applied.

**Portability first-class but thin:** Ship as a host-agnostic core + thin host adapters (Claude Code first, then Codex / others). Do not claim multi-host support until each adapter has its own live evidence. Preflight checks capability availability before work; mid-task failure pauses and offers a fix rather than ending the run.

**Long-run resilience:** Treat context rot as a first-class risk. Prefer explicit state files and short role contexts over ever-growing Lead context. Headroom-style compression remains optional and external until proven inside a live multi-hour run.

**Build order:** Working foundation → test → verify → add. No big-bang rewrite.

## Decisions the Owner must make

These appear throughout the documents; they are collected here for convenience.

| ID | Decision | Recommendation | Where discussed |
|----|----------|----------------|-----------------|
| D1 | Accept or reject the simplified core (demote mutation probe, category agents, capability-application from the default path)? | Accept. Keep the machinery available as an optional "strict" profile if desired. | 01, 02, 05 |
| D2 | Skills model: external + installer interview + workflow enforcement? | Accept as stated. | 03, 05 |
| D3 | Host strategy: Claude Code first, thin adapters, no multi-host claim until evidenced? | Accept. | 04, 05 |
| D4 | Multiple Workers (cheap for simple parts, strong for complex)? | Defer past M3. Single Worker + tiered model selection is sufficient for the boring skeleton. | 06 |
| D5 | Lead context compression (e.g. Headroom)? | Optional external skill; do not make it mandatory for 3.0 core. Prove inside a live ≥90 min run before requiring it. | 06 |
| D6 | Keep or retire the adaptive-execution ADR track? | Keep as research; do not implement in 3.0 core. The boring skeleton is higher priority. | 01, 06 |
| D7 | Windows-only support claim continues, or expand test matrix? | Expand offline tests to Linux in CI early; keep live-host claim Windows/Claude Code until other hosts are proven. | 04, 05 |

## Consistency check performed before packaging

- Role names and flow order are identical across 02, 03, 05, 07, 08.
- Milestone IDs and acceptance criteria in 05 match the handoff steps in 08.
- Risks in 06 reference the same open items as the decisions table.
- Migration notes in 07 do not assume features that 05 places later than M1–M2.
- No document claims live multi-host or long-run evidence that 01 shows is missing.

## How to use this plan

Read 01 first if you want the evidence base. Read 02 + 03 for the proposed product. Use 05 + 08 to drive implementation. Revisit 06 when an undecided item becomes blocking.