# CouncilFlow technical documentation

This is the single index of technical documents in the repository. Start with the
[main README](../../../README.md) if you are new to CouncilFlow.

Everything here describes the CouncilFlow workflow skill. CouncilFlow is not a
standalone AI application. Its roles are workflow responsibilities carried out with
the host's models, tools and native delegation.

## Documents

| Document | What it covers |
| --- | --- |
| [Support, install and upgrade](support.md) | Supported platforms (Windows only), the two documented install paths, the upgrade from an earlier 2.x release, and the limitations. |
| [Codebase Memory in 2.x](codebase-memory.md) | Which roles use the optional Codebase Memory tool, and the Grep and Read fallback. |
| [Evolution helpers](multi-agent-evolution.md) | Offline role capability reporting, diagnostics, graph validation, caller-claimed review metadata, and the experimental run journal. |
| [2.x execution model](execution-model.md) | Every process the plugin starts (command source, trust, shell, directory, environment, timeout, cleanup, evidence), how run states are derived from files, and the failure scenarios with their tests. |
| [Responsibility map](responsibility-map.md) | Every plugin module with its responsibility, state and tests, the generated outputs, and the duplicated schemas. |
| [2.x trust model](trust-model.md) | The threat register, completion contract, evidence classes, capability lifecycle, and what the dispatch nonce does and does not prove. |

## Where authoritative sources live

These technical pages explain the workflow. They do not replace the controlling sources:

- The [Gate 3 Owner Charter](../gate3/CouncilFlow-Gate3-v0.2/01-OWNER-CHARTER.md), existing
  Owner decisions, and frozen specifications keep their authority.
- The 2.x workflow, policy and scripts live in the plugin skill
  [`plugins/councilflow/skills/flow/SKILL.md`](../../archive/v2/plugins/councilflow/skills/flow/SKILL.md).
  The retired v1 skill is described in [archive/v1/README.md](../../archive/v1/README.md).
- [Research proposals](../research/README.md) are non-normative.
- Historical planning material is in [docs/CouncilFlow-Full-Plan](../CouncilFlow-Full-Plan/README.md),
  and the Gate 3 record is in [docs/gate3](../gate3/README.md).

## Release and evidence

- [RELEASE.md](../releases/RELEASE-2.x.md): package contents, portability and release checks.
- [Requirements traceability](https://github.com/luvhscupid/CouncilFlow/blob/9c59bc3d0f98a818b01ad14d0165d92b236105b0/reports/requirements-traceability.md) and
  [final report](https://github.com/luvhscupid/CouncilFlow/blob/9c59bc3d0f98a818b01ad14d0165d92b236105b0/reports/final.md): what has been observed and what remains unverified.
