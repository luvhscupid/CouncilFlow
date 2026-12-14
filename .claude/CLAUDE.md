# CouncilFlow project contract

CouncilFlow is an installable multi-agent workflow **skill** for existing AI
coding environments. The active product is 3.0: the `cf` state machine and
host skill in `src/councilflow/` (installed with `src/install.py`, invoked as
`/councilflow`), with exactly four roles: **Lead, Planner, Worker, Verifier**
(Lead -> Planner when required -> Worker -> Verifier -> Lead). The Lead is the
main session and dispatches every role. Mandatory capabilities and independent
verification cannot be bypassed. Read `lib/docs/councilflow-3.0.md` before
changing 3.0. Tests: `python -m unittest discover -s src/tests`.

Layout: `src/` (product + tests), `tools/` (release build), `lib/` (docs,
reports, demos, experiments, archives). The live website is the React single page whose source is `web/`, built into `site/` and deployed by root `wrangler.jsonc`. The 2.x website was removed; it is retrievable from git tags `v2-final` and `v2-layout-final`.

2.x (the `/councilflow:flow` Claude Code plugin) is superseded and archived in
`lib/archive/v2/`, retrievable from git tags `v2-final` and `v2-layout-final`.
v1 (the Codex-native `$council-flow` skill) is archived in `lib/archive/v1/`
and git tag `v1-final`. The Codex adapter
(`src/councilflow/adapters/codex.py`) is experimental: no live run has ended
`verified` yet (`lib/reports/3.0/m6-m8.md`).

CouncilFlow uses the host's existing models, tools, permissions and native agent
delegation. The Lead, Planner, Worker and Verifier are workflow responsibilities
executed through those capabilities, not independent servers or processes.

CouncilFlow is not a standalone AI agent or coding assistant, an independent
orchestration platform or runtime, a replacement for Codex/Claude Code or native
delegation, or a separate provider, gateway, billing service or SaaS application.
Specifically authorized scripts, deterministic utilities, schemas and optional
adapters may support the skill; a skill/plugin extension must not silently
become a standalone platform.

The Gate 3 Owner Charter (`lib/docs/gate3/CouncilFlow-Gate3-v0.2/01-OWNER-CHARTER.md`)
and `lib/docs/decisions/CHARTER-AMENDMENT-001.md` (ADR-001, accepted 2026-11-26) are
historical records: preserve them, do not edit them. Existing Owner decisions,
frozen specifications and role policies retain their authority. This identity
contract does not authorize simplifying, discarding or changing them.

Treat `lib/docs/research/` as non-normative proposals. Memory, token efficiency,
model selection and xKiro research do not independently authorize implementation,
installation, experiments or spending. Preserve historical research and frozen
Gate 3 records; implement extensions only within explicit Owner authorization.

For structural codebase exploration, use the codebase-memory MCP server (`search_graph`, `trace_path`, `get_code_snippet`, `query_graph`, `get_architecture`).
Verify exact project/root mapping and relevant coverage; project instructions
and direct source checks remain authoritative over graph interpretations.
Preserve unrelated local edits and Git safeguards; report only observed results.
