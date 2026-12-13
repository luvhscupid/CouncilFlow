# 08 — Migration from 2.x

> Updated at M5 (3.0.0) to match what shipped; the original plan text differed on run paths and invocation.

## Compatibility stance
- 3.0 writes runs to `.councilflow/lib/runs/` (OD-2 layout); `.councilflow/v2/` runs are left untouched and never migrated (same policy as 2.x D-13).
- `v2-final` is tagged before cutover, mirroring `v1-final`.
- **3.0 supersedes 2.x** (M5 task 4). 2.x stays installable side by side from the `v2-final` tag or its release zip: the 3.0 default install is the *user* layout (`~/.claude/skills/councilflow`, invoked as `/councilflow <task>`), which does not collide with the 2.x plugin (`/councilflow:flow <task>`). Do not load the 3.0 *plugin* layout together with the 2.x plugin: both are named `councilflow`. Rollback = keep invoking `/councilflow:flow`; no data migration either way.

## What is kept, changed, retired

| 2.x | Location | 3.0 |
| :--- | :--- | :--- |
| Lead/Planner/Worker/Verifier, Lead-only Owner contact | contract | **Same** |
| Pin, nonce, locked FAIL, scope gate, retry causes | `cfcore/cfgates/cfevidence` | **Ported** into `councilflow/` (scope gate simplified) |
| Start snapshot + start-files | `cfexec.start_snapshot`, `store_start_files` | **Ported**, trimmed: property kept (pre-existing work never attributed to the Worker), case-alias edge cases dropped |
| Command runner + tree kill | `cfexec.py` | **Ported**, cross-platform |
| Mutation probe + regression_guard | `cfmutation.py` | **Opt-in** `mutation_probe`; default path uses the mandatory meaningfulness assessment |
| Deterministic routing | `routes.json` | **Kept** as optional raise-only risk floor (model/strictness) |
| `/councilflow:brief` | `skills/brief/` | **Optional companion skill**, offered by `cf init` |
| 21 capabilities + lock | `capabilities.json` | **Retired**; offered as an optional "2.x-like" recommended profile |
| 20 generated agent files | `agents/flow-*.md` | **Retired**; 3 role agents + packet injection |
| Mandatory Headroom gate | `hooks/toollog.py` | **Retired**; optional `context` plugin |
| ADHD nested planner | `agents/flow-planner-adhd.md` | **Out of core**; can return as a Claude-only optional skill |
| `capability_application` in verdicts | contract | **Retired**; skills may declare evidence keys |
| Dashboard | `cfdash.py` | **Out of core**; optional viewer later |
| Plugin zip | `dist/` | **Replaced** by `councilflow-<version>.zip`, a GitHub Release asset with a `.sha256` (D12), installed with `install.py` (`cf init`) |
| v1 and historical docs | `archive/v1/`, `docs/gate3/`, charter | **Untouched** |

## User-visible changes
1. **Install:** `cf init` interview instead of `--plugin-dir` every session. Existing skills (karpathy-guidelines, antislop, ponytail…) are discovered and offered, not forced.
2. **Invocation:** `/councilflow <task>` (user layout) or `/councilflow:councilflow <task>` (plugin layout); 2.x keeps `/councilflow:flow <task>`.
3. **Evidence:** fewer files by default; `strict` restores mutation and pinning.
4. **Missing tools:** pause + fix offer instead of hard block or silent skip.
5. **Docs:** new `docs/councilflow-3.0.md` contract; 2.x contract kept for the 2.x line.

## For skill authors and forks
- Move methodology out of agent files into `SKILL.md` (+ optional `councilflow.json` sidecar with roles, category, requires, evidence_keys, conflicts).
- Depend on role + skill injection, never on category agent names.
- Forks that patched 2.x agent files re-express those patches as skills (mapping documented in M4).

## Repo housekeeping (after M1, optional)
Move superseded planning docs (`docs/plans/`, `docs/CouncilFlow-Full-Plan/`, `docs/adaptive/`) under `docs/archive/` with a pointer, leaving `docs/gate3/` and `CHARTER-AMENDMENT-001.md` exactly where and as they are. Update `CLAUDE.md` and `AGENTS.md` to the 3.0 contract once M1 lands.
