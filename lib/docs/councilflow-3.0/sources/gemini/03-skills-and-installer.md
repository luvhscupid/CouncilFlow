# 03 — Skills and Installer

## Problem with 2.x

Skills and methodology are largely baked into the plugin:

- Category-specific agent files (`flow-worker-frontend-tailwind`, etc.).
- Mandatory capabilities in `capabilities.json` (Headroom, etc.) that block roles when unresolved.
- Bundle resolution and preload logic inside `cfcaps.py` / `cf.py`.
- Capability-application tracking in verdicts.

This makes the core heavy, couples methodology to the skeleton, and forces every user into the same (or a small set of) skill bundles. It also makes "user plugs in their own" difficult.

## 3.0 model

### Core vs skill

| Layer | Contents | Who maintains |
|-------|----------|---------------|
| **Core** | Roles, state machine, pin/nonce, simple command check, dispatch, retry/escalate, preflight, pause/resume | CouncilFlow |
| **Skills** | Methodology instructions, domain rules, evidence requirements, optional tools/MCPs, host-specific helpers | User, community, or optional CouncilFlow skill packs |
| **Installer** | Discovers available skills, detects overlaps/conflicts, interviews the user, writes a declared skill-set, checks host readiness | CouncilFlow (shipped with core) |

A skill is a directory (or package) containing at minimum:

- `SKILL.md` (or equivalent) — instructions the role(s) receive.
- `skill.json` — metadata: id, version, roles it applies to, mandatory/optional tools or MCPs, evidence keys it expects, conflicts/overlaps with other skill ids, host constraints.
- Optional: scripts, templates, probes.

Skills are **not** new roles. They decorate Planner, Worker, and/or Verifier.

### Installer flow (short interview)

1. User runs installer (CLI or `/councilflow:install` / host equivalent) against a target project or global config.
2. Installer scans:
   - Built-in recommended skill packs (if any).
   - User-provided skill directories or registry entries.
   - Already-installed host skills/MCPs that match known skill ids.
3. Overlap detection: same evidence key, same tool, conflicting instructions for the same role. Surfaces a short list.
4. Interview (few questions, defaults offered):
   - What kinds of work? (backend / frontend / mixed / infra / docs / other)
   - Strictness preference? (minimal gates / standard / strict profile)
   - Any must-have or must-avoid skills?
   - Allow optional network/MCP skills?
5. Produce `skill-set.json` (or project-local + global merge rules) listing chosen skill ids + versions/hashes.
6. Preflight the set against the current host: report what is ready, what is missing, what to install or skip.
7. Advise: "You asked for X; Y is redundant; Z is unavailable on this host — skip or install?"

The interview is deliberately short. It can be re-run later; the skill-set is data, not a one-time bake.

### Enforcement by the workflow (not by memory)

At run start the Lead (via CLI):

1. Loads the active `skill-set.json`.
2. Resolves each skill for the host (files present, tools/MCPs callable if mandatory).
3. **Mandatory missing** → pause, list concrete fixes, wait for Owner. Does not start work.
4. **Optional missing** → record gap, continue.
5. Injects the skill instructions into the relevant role contexts (Planner / Worker / Verifier) at dispatch time.
6. Gates (at packet accept, at verdict accept, at `end verified`) check only the evidence keys the *active* skills declared as required. No skill → no extra keys required.

This is the key difference from 2.x: enforcement is driven by the declared set for *this* run, not by a global mandatory list baked into the plugin.

### What ships with core

- The installer itself.
- Zero or one minimal "reference" skill (e.g. basic command-criterion discipline) so a fresh install can run a trivial task without external packs.
- Clear extension points documented for third-party skills.

Everything else (TDD methodology, adversarial review, frontend rendering evidence, Headroom, domain packs) is external or optional packs.

### Overlap and conflict policy

- Conflict (two skills claim exclusive control of the same role behaviour or contradictory hard rules) → installer refuses the combination unless the user explicitly overrides and accepts the risk.
- Overlap (same tool, complementary instructions) → installer warns and prefers the higher-priority or user-chosen one; both may be loaded if they declare compatibility.
- Version pins and hashes prevent silent drift between install and run.

## Failure modes the design prevents

| Failure | Prevention |
|---------|------------|
| Agent "forgets" to apply a methodology | Skill instructions injected at dispatch; gates check declared evidence keys |
| User must copy-paste skills between chats | Skill-set is durable project/global state |
| Mandatory tool missing mid-run | Preflight + pause instead of hard fail or silent skip |
| Conflicting methodologies loaded | Installer overlap/conflict detection |
| Core bloat from every possible domain | Skills live outside core |

## Relationship to 2.x capabilities

The existing `capabilities.json` + resolve/pin/lock system is a useful prototype of "declare → resolve → block if missing." 3.0 generalizes it from a fixed infrastructure list to a user-chosen skill set, and moves the heavy category agents out of the plugin. Migration path: treat current bundles as skill packs that can be selected or ignored.