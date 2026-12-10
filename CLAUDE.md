# CouncilFlow project contract

CouncilFlow is an installable multi-agent workflow **skill** for existing AI
coding environments. The only active product is the 2.x Claude Code plugin
(`/councilflow:flow <task>`, `plugins/councilflow/`) with exactly four roles:
**Lead, Planner, Worker, Verifier** (Lead -> Planner when required -> Worker ->
Verifier -> Lead). The Lead is the main session and dispatches every role. Codex
support for 2.x is a possible future extension, not implemented or tested.
Mandatory capabilities and independent verification cannot be bypassed by
command-only tasks or by skipping the Planner. Read `docs/councilflow-2.0.md`
before changing 2.x.

v1 (the Codex-native `$council-flow` skill) is archived and unmaintained. Its
source is retrievable from git tag `v1-final` (see `archive/v1/README.md`).

CouncilFlow uses the host's existing models, tools, permissions and native agent
delegation. The Lead, Planner, Worker and Verifier are workflow responsibilities
executed through those capabilities, not independent servers or processes.

CouncilFlow is not a standalone AI agent or coding assistant, an independent
orchestration platform or runtime, a replacement for Codex/Claude Code or native
delegation, or a separate provider, gateway, billing service or SaaS application.
Specifically authorized scripts, deterministic utilities, schemas and optional
adapters may support the skill; a skill/plugin extension must not silently
become a standalone platform.

The Gate 3 Owner Charter (`docs/gate3/CouncilFlow-Gate3-v0.2/01-OWNER-CHARTER.md`)
and `docs/decisions/CHARTER-AMENDMENT-001.md` (ADR-001, accepted 2026-11-26) are
historical records: preserve them, do not edit them. Existing Owner decisions,
frozen specifications and role policies retain their authority. This identity
contract does not authorize simplifying, discarding or changing them.

Treat `docs/research/` as non-normative proposals. Memory, token efficiency,
model selection and xKiro research do not independently authorize implementation,
installation, experiments or spending. Preserve historical research and frozen
Gate 3 records; implement extensions only within explicit Owner authorization.

For structural codebase exploration, use the codebase-memory MCP server (`search_graph`, `trace_path`, `get_code_snippet`, `query_graph`, `get_architecture`).
Verify exact project/root mapping and relevant coverage; project instructions
and direct source checks remain authoritative over graph interpretations.
Preserve unrelated local edits and Git safeguards; report only observed results.
