# Host packages

The current v1 release scope is the Codex-native CouncilFlow skill. v1 is frozen legacy
functionality. CouncilFlow 2.x is a separate line, native to Claude Code, described under
[CouncilFlow 2.x](#councilflow-2x-claude-code-native).

| Host | Package | Invocation | Status |
| --- | --- | --- | --- |
| Codex | `.agents/skills/council-flow/` and `.codex/agents/*.toml` (`dist/council-flow.zip`) | `$council-flow <goal>` | Supported native skill and role workflow. Run 01: **NATIVE_ROLE_WORKFLOW_PARTIAL**; E1/E2/E4 UNVERIFIED, other seven checks PASS |

Evidence: [Gate 3 Run 01](../../reports/documentation-release-sync/gate3-run-01.md).
Agent Efficiency helpers are offline-tested and opt-in; live adapter and billing compatibility
remain unverified. Package D remains **DRAFT_NOT_AUTHORIZED**.

## Historical Claude Code package

The plugin source and ZIP are retained from earlier work. The recorded
[calc-001 smoke run](../../reports/documentation-release-sync/claude-calc-001.md)
completed `VERIFIED_ACCEPT` for that candidate with four native delegated roles
and an 11-message sequence. Its effective route, cost and quota were unknown.
Claude Code remains a possible extension under the current project contract.
The [historical plugin instructions](claude-code-plugin.md) describe that prototype.

## CouncilFlow 2.x, Claude Code-native

`plugins/councilflow/` also carries the 2.x skill `/councilflow:flow <task>` and the agents
`flow-planner`, `flow-worker` and `flow-verifier`. 2.x has exactly four roles (Lead,
Planner, Worker, Verifier) and imports v1's router from `skills/run/scripts/routing/`, so
that v1 directory must stay. Codex support for 2.x is a possible future extension; it is not
implemented or tested. What is verified, unverified or blocked is recorded in
[docs/councilflow-2.0.md](../councilflow-2.0.md), not here.

## Codex specifics

The Codex skill uses native Codex delegation and inherited account and provider
permissions. It needs no API key, subscription, database, server or custom agent runtime.
Role instructions are expected behavior, not independent OS-enforced isolation.

For installation into another repository, see the
[main README](../../README.md#install-in-another-repository).

## Release verification

Package contents and verification commands are in [RELEASE.md](../../RELEASE.md).
