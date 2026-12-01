# CouncilFlow

AI coding agents tend to grade their own work. CouncilFlow is an installable **agent
workflow skill** that stops that: every change goes through separate roles, and a change
is only called done when an independent check has real evidence behind it. It uses your
agent's own models, tools and subagents. It is not a standalone AI application, assistant,
runtime, provider, or service.

It has two lines:

- **2.x (current):** a Claude Code plugin. Four roles: **Lead, Planner, Worker, Verifier**.
  Invoke with `/councilflow:flow <task>`. The full contract is
  [docs/councilflow-2.0.md](docs/councilflow-2.0.md).
- **v1 (frozen legacy):** the Codex-native skill `$council-flow`, five roles. Kept
  unchanged. Described further down.

Codex support for 2.x is a possible future extension, not implemented or tested.

## 2.x in two minutes

You ask for a coding change. The **Lead** (your main session) pins the acceptance
criteria, optionally has a **Planner** prepare the work, hands it to a fresh **Worker**,
and has an independent **Verifier** check the result by rerunning the commands and
inspecting the change. The Lead only ends the run `verified` when the run directory
proves every step happened. If a check fails it retries (up to three attempts), then
escalates to you.

```text
/councilflow:flow fix the failing date parser test
```

| Term | Meaning |
| --- | --- |
| Lead | The main session. Pins criteria, dispatches every role, refuses completion without evidence. |
| Planner | Prepares the Worker's task. Skipped only when every criterion is a command and at most 3 files are touched. |
| Worker | A fresh instance per attempt. Implements the pinned criteria; never approves its own work. |
| Verifier | Judges independently with real evidence and a one-time nonce that binds its verdict to that dispatch. |

Gates catch mistakes and stale or mismatched records. They do not stop a malicious Lead.
The trust boundaries are spelled out in the 2.x contract.

**Real evidence, not a claim.** In one real run in a disposable repository, the first
Worker's change genuinely failed. The command check failed, the Verifier returned FAIL, a
second fresh Worker fixed it, and the run ended `verified` on attempt 2 only after every
gate passed. Sanitized records: [reports/councilflow-2x-mission](reports/councilflow-2x-mission/README.md).
What those runs do **not** prove (full-stack and pixel bundles, cost savings, skill
application) is listed in the contract.

### Install 2.x (Claude Code)

```sh
claude --plugin-dir plugins/councilflow        # from this checkout, current session only
```

In another repository: extract `dist/councilflow-claude-plugin.zip`, start Claude Code
there with `claude --plugin-dir <that directory>`, then run `/councilflow:flow <task>`.
Details: [Claude Code plugin](docs/technical/claude-code-plugin.md).

## Start here

| If you want to... | Read |
| --- | --- |
| Use or understand 2.x | [docs/councilflow-2.0.md](docs/councilflow-2.0.md) |
| Install and use v1 in Codex | [v1 in this repository](#v1-use-in-this-repository) below |
| Try a small, offline example | [Demonstrations](#demonstrations) below |
| Understand the internal message format (v1) | [Structured communication](docs/technical/structured-communication.md) |
| Understand the optional efficiency helpers | [Optional efficiency helpers](docs/technical/efficiency-helpers.md) |
| Find every technical document and its authority | [Documentation index](docs/technical/README.md) |
| Check release contents and verification commands | [RELEASE.md](RELEASE.md) |
| Look up an internal term (Gate 3, Package D, ...) | [Glossary](#glossary) below |

## Why it exists

Coding agents are easy to over-trust. CouncilFlow keeps acceptance criteria separate
from the implementation, requires independent verification, and records every step
as structured evidence, so a claimed result can be checked.

## Demonstrations

All demonstrations are offline examples inside this repository. They are not a standalone
application.

- **Receipt calculator (finished):** `demo/receipt/receipt_calculator.py`.

  ```sh
  python3 demo/receipt/receipt_calculator.py --item rice 2 30000 kg --item onions 1 43000 kg
  python3 -m unittest discover -s demo/receipt -p 'test_*.py' -v
  ```

  See [demo instructions](demo/README.md) for limits and error handling.
- **Starter fixture (intentionally incomplete):** `demo/starter/`. Its sample calculation test is
  expected to fail. It is kept as baseline evidence, not as a finished application.
- **CSV summarizer:** [demo/csv-summary/README.md](demo/csv-summary/README.md).

  ```sh
  python3 demo/csv-summary/csv_summarizer.py demo/csv-summary/sample.csv --column amount --column quantity
  python3 -m unittest discover -s demo/csv-summary -v
  ```

  It uses only the standard library, does not modify its input, and works offline.
- **Gate 3 column-sum example:** [demo/gate3-demo/README.md](demo/gate3-demo/README.md).

  ```sh
  python demo/gate3-demo/app.py demo/gate3-demo/inputs/amount.csv amount
  python -m unittest discover -s demo/gate3-demo -v
  ```

  Historical Run 01 remains NATIVE_ROLE_WORKFLOW_PARTIAL: seven E-checks passed, and E1, E2 and E4
  remain UNVERIFIED.
- **Structured-flow demo:** [demo/structured-flow/README.md](demo/structured-flow/README.md). It
  shows a mandatory failure and rework path.

Running a demo does not prove that the skill was activated natively. Host evidence is reported
separately.

## Testing

Static product checks use only Python 3.11 or newer with the standard library:

```sh
python3 -m unittest discover -s tests -v
```

This suite covers static metadata, references and native TOML checks, plus deterministic
JSON/YAML/JSONL validator tests, including synthetic C1/C2 controls. It does not establish native
skill invocation or real role independence. The V01–V14 definitions are in
`tests/validation_cases.json`. T01–T24 are synthetic regression definitions, not evidence of real
native-agent execution.

Release packaging and portability checks are described in [RELEASE.md](RELEASE.md).

## Glossary

| Term | Plain meaning |
| --- | --- |
| Owner | You: the person who gives the task and makes the decisions. |
| Gate 3 | A frozen v1 experiment that checked whether the role workflow really runs natively. Its records are kept unchanged. |
| Run 01 / NATIVE_ROLE_WORKFLOW_PARTIAL | The recorded Gate 3 result: ten checks (E1-E10), seven passed, E1, E2 and E4 could not be verified. Partly proven, not failed. |
| UNVERIFIED | No evidence either way. It is not a pass. |
| Package D / DRAFT_NOT_AUTHORIZED | A drafted extension (live efficiency adapters) the Owner has not approved. Nothing in it is implemented. |
| Pin | The SHA-256 of the canonical criteria; every 2.x packet and retry must match it. |
| Nonce | A one-time value the Verifier echoes, binding its verdict to that dispatch. |

## Authority and status

The [Gate 3 Owner Charter](docs/gate3/CouncilFlow-Gate3-v0.2/01-OWNER-CHARTER.md),
existing Owner decisions, frozen specifications and role policies keep their authority.
This page clarifies identity only. It does not simplify or change the approved
architecture. [Research proposals](docs/research/README.md) are non-normative and do not
authorize implementation or experiments on their own.

This Git repository contains the current source, regression tests, and the installable
`dist/council-flow.zip` release candidate. Current host evidence and historical archive navigation are indexed in
[reports/README.md](reports/README.md). Earlier integration and audit records
remain historical in the verified local archive.
Round 6 and Gate 3b reports describe earlier workspaces and are kept unchanged, so they
do not show how this checkout is activated or configured. Software release verification is
separate from the frozen Gate 3 experiment, and no new Gate 3 experiment is included.

## Where to go next

- [Documentation index](docs/technical/README.md): every technical document, with its purpose.
- [Requirements traceability](https://github.com/luvhscupid/CouncilFlow/blob/9c59bc3d0f98a818b01ad14d0165d92b236105b0/reports/requirements-traceability.md) and [final report](https://github.com/luvhscupid/CouncilFlow/blob/9c59bc3d0f98a818b01ad14d0165d92b236105b0/reports/final.md).

---

> **Legacy reference.** Everything below describes **v1**, the frozen Codex-native
> skill. If you are using 2.x, you do not need it.

## v1 (frozen legacy): what it is

This section describes **v1**, the Codex-native skill. It is frozen and unchanged; 2.x
imports only its semantic router.

When you ask for a coding change, v1 organizes the work into roles, so the
change is planned, implemented, tested and reviewed by separate steps:

- a **Planner** writes the acceptance criteria,
- the **Manager** (the main session) hands implementation to a fresh **Worker**,
- a separate **Tester** and **Reviewer** check the result independently,
- the Planner makes a final check against the original criteria.

Only the Manager reports progress and results to you, the Owner. These roles are
workflow responsibilities carried out with the host's own models, tools,
permissions and native agent delegation. They are not independent servers or
processes.

CouncilFlow does not replace your coding agent, such as Codex or Claude Code, or its native
delegation. It may be packaged as a plugin where the host supports plugins.

## Host packages

| Host | Package | How to invoke | Status |
| --- | --- | --- | --- |
| Codex (v1) | `.agents/skills/council-flow/` and `.codex/agents/*.toml` (`dist/council-flow.zip`) | `$council-flow <goal>` | Supported native skill and role workflow. Run 01: **NATIVE_ROLE_WORKFLOW_PARTIAL**: ten checks (E1-E10) were made, seven passed and three (E1, E2, E4) could not be verified, so the role workflow is only partly proven |
| Claude Code plugin (2.x) | `plugins/councilflow/` (`dist/councilflow-claude-plugin.zip`) | `/councilflow:flow <task>` | Current line; verification status is stated in [docs/councilflow-2.0.md](docs/councilflow-2.0.md), not here |

See the [Gate 3 Run 01 summary](reports/documentation-release-sync/gate3-run-01.md).
Historical Claude Code work (the v1 `/councilflow:run` prototype) is documented in
[Host packages](docs/technical/host-packages.md). The historical calc-001 smoke run applies
to its recorded candidate. Agent Efficiency helpers are offline-tested and opt-in; live
adapter and billing compatibility remain unverified. Package D remains **DRAFT_NOT_AUTHORIZED**.

## v1: use in this repository

1. Open your coding agent at this repository root. Codex is the currently supported v1 host.
2. The skill is `.agents/skills/council-flow/SKILL.md`. Custom agent definitions are in
   `.codex/agents/` (Codex format).
3. Invoke it with a coding request. Include scope and constraints:

```text
$council-flow Implement a small offline CSV summarizer in this repository.
Accept a local input file, validate its columns, print totals, and add tests.
Stay within demo/csv-summary/ and preserve existing files.
```

The skill creates compact internal contracts. Native Planner mode is the default. To supply
an external plan, say explicitly that it is Owner-approved and include the original plan. The
Manager keeps that plan unchanged and does not claim to call an external ChatGPT.

Frozen criteria you supply are captured from your original input before the Planner runs.
The original bytes and their hash are kept, and their provenance is recorded. Generated
criteria cannot replace them. Missing, stale, substituted or altered input fails closed.
The supported format and exact comparison rules are in
[source fidelity](.agents/skills/council-flow/references/source-fidelity.md). A matching
hash proves integrity, not Owner approval.

The agent should detect skill changes automatically. If the selector does not update, restart
the agent in this repository. In Codex, check `/skills` or type `$` in the CLI or IDE. This does not
guarantee that discovery or activation worked in every host. If native delegation is missing,
the workflow reports the gap instead of simulating role sessions. Observed results for this
build are in `reports/`.

## v1: install in another repository

1. Copy the whole `.agents/skills/council-flow/` folder to the same path in the destination
   repository.
2. Copy the four `.codex/agents/council-*.toml` files to that repository's `.codex/agents/`,
   if its Codex version supports standalone custom agents.
3. Keep existing files. Resolve name collisions first, and do not overwrite another install
   silently. No global configuration registration is needed for the current agent format.
4. Restart the agent if needed, then run `$council-flow <your coding goal>`. If the host supports
   native delegation but cannot select custom agent files, the skill passes role instructions to
   separate native subagents and reports that limitation.

A user-wide install (`~/.agents/skills/council-flow/` and `~/.codex/agents/`) is optional. Check
for conflicts first. This build does not perform that installation or change global settings.

## Codebase Memory context (optional)

Invoke `$council-flow <coding request>` as usual. Before the Planner runs, the Manager uses the
existing DeusData Codebase Memory MCP for existing-project navigation when its tools are
available. An empty directory, or one with only CouncilFlow installation files, makes zero MCP
calls. The full lifecycle is in [Codebase Memory context](docs/technical/codebase-memory.md).

The lifecycle reference, `.agents/skills/council-flow/references/codebase-memory.md`, ships inside the complete skill folder copied during installation. No manual initialization command is required. No additional
skill or registration is needed. Focused static instruction checks run with `python -m unittest discover -s tests -p test_codebase_memory_integration.py -v`. These checks do not establish native invocation or live MCP behavior.

