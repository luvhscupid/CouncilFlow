# CouncilFlow project contract

CouncilFlow is an installable multi-agent workflow **skill** for existing AI
coding environments: the `cf` state machine and host skill in
`src/councilflow/` (installed with `src/install.py`, invoked as
`/councilflow`), with exactly four roles: **Lead, Planner, Worker, Verifier**
(Lead -> Planner when required -> Worker -> Verifier -> Lead). The Lead is the
main session and dispatches every role. Mandatory capabilities and independent
verification cannot be bypassed. Read `lib/docs/councilflow-3.0.md` before
changing `cf`. Tests: `python -m unittest discover -s src/tests`.

Layout: `src/` (product + tests), `tools/` (release build), `lib/docs/`
(contract, design docs, Owner decisions). The live website is the React single
page whose source is `web/`, built into `site/` and deployed by root
`wrangler.jsonc`.

The Codex adapter (`src/councilflow/adapters/codex.py`) is experimental: no
live run has ended `verified` yet.

CouncilFlow uses the host's existing models, tools, permissions and native agent
delegation. The Lead, Planner, Worker and Verifier are workflow responsibilities
executed through those capabilities, not independent servers or processes.

CouncilFlow is not a standalone AI agent or coding assistant, an independent
orchestration platform or runtime, a replacement for Codex/Claude Code or native
delegation, or a separate provider, gateway, billing service or SaaS application.
Specifically authorized scripts, deterministic utilities, schemas and optional
adapters may support the skill; a skill/plugin extension must not silently
become a standalone platform.

Owner decisions (`lib/docs/decisions/`) and role policies retain their
authority. Implement extensions only within explicit Owner authorization.

For structural codebase exploration, use the Codanna MCP server (`semantic_search_with_context`, `find_symbol`, `search_symbols`, `find_callers`, `analyze_impact`).
Check the index covers the paths you need (`get_index_info`; indexed: `src`, `tools`, `web/src`); project instructions
and direct source checks remain authoritative over index results.
Preserve unrelated local edits and Git safeguards; report only observed results.
