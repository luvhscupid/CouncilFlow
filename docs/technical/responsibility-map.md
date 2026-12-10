# Responsibility map (2.x)

Who owns what in `plugins/councilflow`: each Python module with its responsibility, the state it
owns and the tests that exercise it; each generated output with its source and check; and each schema
that is described in more than one place. This is a map only. Per Owner decision D-15 nothing was
refactored: `cf.py` stays one module unless a later audit finding justifies a split.

## Modules

| Module | Responsibility | State it owns | Tests |
| --- | --- | --- | --- |
| `plugins/councilflow/skills/flow/scripts/cf.py` | The Lead's command line: pins criteria, builds and checks packets and reports, runs criterion commands and the mutation probe, issues the Verifier dispatch and nonce, validates verdicts, derives the next action, refuses `end verified` without proof of completion, routes through the semantic router | The run directory files (`baseline.json`, `packet-aN.json`, `report-aN.json`, `check-aN.json`, `mutation-aN.json`, `dispatch-aN.json`, `verdict-aN.json`, `rejected/`) and the append-only `runs.jsonl`. It keeps nothing in memory between calls | `tests/test_flow_v2.py`, `tests/test_flow_integrity.py`, `tests/test_flow_exec_safety.py`, `tests/test_flow_mutation_isolation.py`, `tests/test_flow_mutation_gate.py`, `tests/test_flow_verdict_integrity.py`, `tests/test_flow_completion_contract.py`, `tests/test_flow_lessons.py`, `tests/test_flow_brief.py`, `tests/test_claude_plugin.py` |
| `plugins/councilflow/skills/flow/scripts/cfcaps.py` | Capability enforcement: loads the registry, classifies a task into categories, resolves each role's mandatory bundle, probes infrastructure, checks agent files against the bundle, renders the agent files, routes with Aurelio semantic-router, parses the host debug log | None of its own. It reads `capabilities.json` and `routes.json`; `cf.py` writes the `bundle-*.json`, `preflight.json` and `classification.json` files it produces | `tests/test_flow_capabilities.py`, `tests/test_flow_capability_evidence.py`, `tests/test_flow_bundle_requirements.py`, `tests/test_flow_v2.py` |
| `plugins/councilflow/skills/flow/scripts/cfdash.py` | Optional read-only terminal dashboard over `runs.jsonl`: folds events into a display state, composes and draws frames | None. It opens files for reading only and never touches the run directory | `tests/test_flow_dashboard.py`, `tests/test_flow_v2.py` |
| `plugins/councilflow/skills/flow/scripts/cfmutation.py` | What mutation evidence means for a packet: validates `mutation-aN.json`, decides which command criteria are unproven and need a regression guard. Pure functions; `cf.py` reads the files and runs the probe | None | `tests/test_flow_mutation_rule.py`, `tests/test_flow_mutation_gate.py` |
| `plugins/councilflow/hooks/toollog.py` | `PostToolUse` and `PostToolUseFailure` hook: appends the name of each tool a `councilflow:flow-*` subagent called to the active run's tool log. Never records inputs or outputs and never blocks a call | `tool-log.jsonl` in the active run directory (append-only, an editable local file) | `tests/test_flow_tool_log.py`, `tests/test_claude_plugin.py` |

## Generated outputs

| Output | Source | Generator | Check |
| --- | --- | --- | --- |
| `dist/councilflow-claude-plugin.zip` and its sidecar `dist/councilflow-claude-plugin.zip.sha256` | `plugins/councilflow` | `tools/build_claude_plugin.py` (`python tools/build_claude_plugin.py build`) | `reports/2x-upgrade/checks/r3_build.py`, `tests/test_claude_plugin.py`, and the `windows-checkout-and-release` job in `.github/workflows/verify-portable-release.yml` (not run remotely for this release) |
| `plugins/councilflow/agents/flow-*.md` (role and category agent files) | `plugins/councilflow/skills/flow/capabilities.json` and `plugins/councilflow/skills/flow/templates/` | `cf.py gen-agents` | `cf.py gen-agents --check` (reports drifted files) and `tests/test_flow_capabilities.py` |

Edit any file under `plugins/councilflow` and the committed zip is stale: rebuild it last.

## Schema duplication

| Schema | Canonical owner | Copies | Status |
| --- | --- | --- | --- |
| Criterion shape (`id`, `text`, `command`, `check`, `timeout`) | `cf.py` `CRITERION_KEYS` and `pin_criteria()`. `check` is advisory and not pinned; `timeout` is an optional integer from 1 to 3600 seconds, pinned with the criterion | Prose and JSON examples in `plugins/councilflow/agents/flow-planner.md`, `plugins/councilflow/agents/flow-planner-adhd.md`, `plugins/councilflow/skills/flow/templates/planner.md` and `plugins/councilflow/skills/brief/SKILL.md`. All four mention the optional `timeout` | Not refactored (D-15). The copies are prompts for models, so they stay text; `tests/test_flow_brief.py` pins the brief example and `cf.py gen-agents --check` keeps the two planner agent files in step with the template |
