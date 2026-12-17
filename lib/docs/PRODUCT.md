# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

Developers using an AI coding environment who want to coordinate a coding task
through named workflow responsibilities: Lead, Planner, Worker and Verifier, driven by the `cf` state machine.
The website must tell them quickly and accurately what CouncilFlow does and what
it does not prove.

## Product Purpose

CouncilFlow is an installable workflow skill for existing AI coding environments.
It guides native role delegation and evidence handoffs so the Owner can follow a
task without relaying outputs between agents.

## Positioning

CouncilFlow uses the host's existing models, tools, permissions, and native
delegation. Its roles are workflow responsibilities, not independent agents,
servers, or processes.

## Operating Context

CouncilFlow (`/councilflow`, `cf`) runs Owner → Lead → Planner (when required) →
Worker → Verifier → Lead; see `docs/councilflow-3.0.md`. The Lead is the main
session and dispatches every role. JSON packets, reports and verdicts record
assignments, results and acceptance checks. The website (`web/`, built into
`site/`) explains the workflow; it does not control or inspect runs.

## Capabilities and Constraints

The host remains responsible for execution, delegation, and permissions. Packet
structure does not authenticate senders or enforce native transport. The website must
not present run records as proof of host activity or imply a second orchestration
runtime.

## Brand Commitments

The product is named CouncilFlow. No broader visual identity was provided.

## Evidence on Hand

The design and its contract are in `docs/councilflow-3.0.md`. No production
analytics or live host event API is available in the repository.

## Product Principles

- Preserve the approved role order and authority.
- Keep workflow state in the host and its recorded packets.
- Show gaps as gaps; do not imply that a record is authenticated.
- Keep Lead coordination separate from Worker implementation: the Lead never writes the Worker's code.

## Accessibility & Inclusion

The browser surface must work with keyboard navigation, visible focus, readable
contrast, responsive layouts, and reduced-motion preferences.
