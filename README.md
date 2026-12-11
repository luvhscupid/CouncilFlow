# CouncilFlow

AI coding agents tend to grade their own work. CouncilFlow is an installable **agent
workflow skill** that stops that: every change goes through separate roles, and a change
is only called done when an independent check has real evidence behind it. It uses your
agent's own models, tools and subagents. It is not a standalone AI application, assistant,
runtime, provider, or service.

The active product is **2.x**, a Claude Code plugin with four roles: **Lead, Planner,
Worker, Verifier**. Invoke it with `/councilflow:flow <task>`. The full contract is
[docs/councilflow-2.0.md](docs/councilflow-2.0.md).

Codex support for 2.x is a possible future extension, not implemented or tested.

**v1 archive.** The earlier Codex-native skill `$council-flow` is archived and
unmaintained. Its source is at git tag `v1-final`; see [archive/v1/README.md](archive/v1/README.md).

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
Details: [Support, install and upgrade](docs/technical/support.md).

## Start here

| If you want to... | Read |
| --- | --- |
| Use or understand 2.x | [docs/councilflow-2.0.md](docs/councilflow-2.0.md) |
| Try a small, offline example | [Demonstrations](#demonstrations) below |
| Find every technical document and its authority | [Documentation index](docs/technical/README.md) |
| Check release contents and verification commands | [RELEASE.md](RELEASE.md) |
| Find the retired v1 skill | [archive/v1/README.md](archive/v1/README.md) (git tag `v1-final`) |
| Look up an internal term (Gate 3, Pin, Nonce, ...) | [Glossary](#glossary) below |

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

Static product checks use only Python 3.11 or newer with the standard library, plus the
`semantic-router` and `fastembed` packages pinned in the CI workflow for the routing tests:

```sh
python3 -m unittest discover -s tests -v
```

This suite covers the 2.x plugin: `cf.py` and its gates, the capability registry, the
dashboard, the release contract and the plugin archive. It does not establish live host
behaviour or real role independence; the contract in
[docs/councilflow-2.0.md](docs/councilflow-2.0.md) records what live runs showed.

The offline experiment prototypes have their own tests beside them (`python3 -m unittest discover -s experiments/multi-agent-evolution -v`). In CI the committed plugin
archive is checked in a job of its own, so a source edit without a rebuilt ZIP does not hide other failures.

Release packaging and portability checks are described in [RELEASE.md](RELEASE.md).

## Glossary

| Term | Plain meaning |
| --- | --- |
| Owner | You: the person who gives the task and makes the decisions. |
| Gate 3 | An archived v1 experiment that checked whether the role workflow really runs natively. Its records are kept unchanged. |
| Run 01 / NATIVE_ROLE_WORKFLOW_PARTIAL | The recorded Gate 3 result: ten checks (E1-E10), seven passed, E1, E2 and E4 could not be verified. Partly proven, not failed. |
| UNVERIFIED | No evidence either way. It is not a pass. |
| Package D / DRAFT_NOT_AUTHORIZED | A v1-era drafted extension (live efficiency adapters) the Owner has not approved. Nothing in it is implemented. |
| Pin | The SHA-256 of the canonical criteria; every 2.x packet and retry must match it. |
| Nonce | A one-time value the Verifier echoes, binding its verdict to that dispatch. |

## Authority and status

The [Gate 3 Owner Charter](docs/gate3/CouncilFlow-Gate3-v0.2/01-OWNER-CHARTER.md),
existing Owner decisions, frozen specifications and role policies keep their authority.
This page clarifies identity only. It does not simplify or change the approved
architecture. [Research proposals](docs/research/README.md) are non-normative and do not
authorize implementation or experiments on their own.

This Git repository contains the current 2.x source, regression tests, and the installable
`dist/councilflow-claude-plugin.zip`. Current host evidence and historical archive navigation are
indexed in [reports/README.md](reports/README.md). Earlier integration and audit records
remain historical in the verified local archive.
Round 6 and Gate 3b reports describe earlier workspaces and are kept unchanged, so they
do not show how this checkout is activated or configured.

## Where to go next

- [Documentation index](docs/technical/README.md): every technical document, with its purpose.
- [Requirements traceability](https://github.com/luvhscupid/CouncilFlow/blob/9c59bc3d0f98a818b01ad14d0165d92b236105b0/reports/requirements-traceability.md) and [final report](https://github.com/luvhscupid/CouncilFlow/blob/9c59bc3d0f98a818b01ad14d0165d92b236105b0/reports/final.md).
