# 07 — Migration from 2.x

## Compatibility stance

- 3.0 uses a new run directory root (`.councilflow/v3/`) so 2.x runs are never mixed or silently revalidated.
- 2.x remains installable and documented as the previous generation until the Owner decides to archive it.
- No automatic conversion of 2.x run directories into 3.0 format is required for the first 3.0 release.

## Conceptual mapping

| 2.x concept | 3.0 counterpart | Notes |
|-------------|-----------------|-------|
| Lead / Planner / Worker / Verifier | Same names and authority | Planner skip rule retained (configurable) |
| Pin (criteria SHA-256) | Retained | Same safety property |
| Nonce on Verifier dispatch | Retained | Same binding property |
| `cf.py` verbs | Equivalent CLI surface | Names may be stabilized; mental model kept |
| `capabilities.json` + bundles | Skill-set + external skills | Category agents leave the core |
| Mutation probe + regression_guard | Optional strict profile | Default path is simpler |
| ADHD planner | Not in core | Can return later as a skill or experiment |
| `capability_application` in verdicts | Only if a skill declares it | Not a core requirement |
| Headroom mandatory | Optional skill | Preflight warns; does not hard-block unless chosen as mandatory |
| Plugin zip for Claude Code | Continues; version 3.x | Side-by-side or supersede per Owner preference |

## User-visible changes

1. **Install / first run:** Installer interview selects skills; produces `skill-set.json`. Users who want "works like 2.x out of the box" can choose a recommended pack that approximates previous behaviour.
2. **Invocation:** Prefer the same `/councilflow:flow <task>` (or documented equivalent) so muscle memory stays.
3. **Evidence:** Fewer automatic integrity files in the default path; strict profile restores more of them.
4. **Missing tools:** Pause + message instead of immediate block (for optional) or silent degradation.
5. **Docs:** New 3.0 contract; 2.x contract remains for the 2.x line.

## For existing 2.x runs

- Leave them under `.councilflow/v2/`. Dashboard / tooling that only understands v2 continues to read them.
- If a v3-aware dashboard is built later, it may offer a read-only import; not required for 3.0 launch.

## For skill authors / power users

- Extract methodology from current agent files / templates into `SKILL.md` + `skill.json` packs.
- Declare evidence keys the Verifier (or gates) should expect.
- Avoid depending on core category agent names; depend on role + skill injection instead.

## Rollback

If 3.0 misbehaves in production use, users keep the 2.x plugin installed and simply invoke the 2.x entry point. No data migration is required to roll back.

## Risks specific to migration

- Users expecting every 2.x gate to fire by default may be surprised. Mitigate with a "strict" recommended skill-set and clear release notes.
- Custom forks that patched 2.x agent files will need to re-express those patches as skills. Document the mapping early in M3.