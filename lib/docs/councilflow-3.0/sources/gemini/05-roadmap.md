# 05 — Roadmap

Principles: small increments; working foundation first; every milestone has tests and acceptance criteria; no milestone depends on an unproven multi-hour or multi-host claim.

Version target: 3.0.0 when M4 completes. Intermediate tags 3.0.0-alpha.N / beta.N as useful.

## Milestone overview

| ID | Name | Goal | Depends on |
|----|------|------|------------|
| M0 | Planning freeze & repo hygiene | This plan accepted; 2.x remains the live product | — |
| M1 | 3.0 core skeleton (offline) | Minimal roles + state machine + pin/nonce + simple check + tests | M0 |
| M2 | Claude Code adapter + one live path | `/councilflow:flow` (or equivalent) runs a trivial task end-to-end on Claude Code | M1 |
| M3 | Skills model + installer | External skills, skill-set.json, preflight, interview, enforcement gates | M2 |
| M4 | Hardening & first 3.0 release | Pause/resume, strict profile optional, docs, migration notes, release package | M3 |
| M5+ | Stretch (not required for 3.0) | Secondary host adapter, multi-Worker experiment, long-run compression proof | M4 |

---

## M0 — Planning freeze & repo hygiene

**Tasks**
- Owner reviews and accepts/rejects the decisions in 00-README.md.
- Tag or note the 2.x baseline commit that remains the supported product until 3.0 ships.
- No code changes required beyond optional plan commit.

**Acceptance**
- Decisions D1–D7 recorded (even if "defer").
- 2.x still installs and runs as today.

**How to test**
- `python -m unittest discover -s tests` still green on the baseline.
- Manual: existing `/councilflow:flow` still works for a known-good task.

**Failure prevented:** Building 3.0 on a moving 2.x target; ambiguity about what is still supported.

---

## M1 — 3.0 core skeleton (offline)

**Tasks**
- New package area (e.g. `core/` or `councilflow_v3/`) with pure-Python state machine.
- Artifacts: baseline, packet, report, check, dispatch, verdict, ledger.
- CLI surface equivalent to the essential `cf.py` verbs: start, packet, next, check, dispatch, retry, end (names can stay or change; keep mental model close).
- Pin (SHA-256 of criteria) and nonce retained.
- Simple command check on the real tree (no mutation probe in default path).
- Planner skip rule (configurable N).
- Unit tests for every transition and invalid-artifact case.
- No host adapter yet; tests drive the CLI directly.

**Dependencies:** M0.

**Acceptance criteria**
- Offline tests cover: pin mismatch refused, nonce mismatch refused, completion only when check + verdict green, retry increments attempt, attempt limit escalates.
- Mutation/strict profile may exist as a stub or separate module but is not required for green tests.
- No Claude Code or network dependency in the test suite.

**How to test**
- `python -m unittest discover -s tests_v3` (or equivalent) → 0 failures.
- Fixture runs that previously exercised 2.x integrity rules have simplified counterparts.

**Failure prevented:** Re-introducing host or skill complexity before the skeleton is solid; silent divergence from the pin/nonce safety properties.

---

## M2 — Claude Code adapter + one live path

**Tasks**
- Thin `claude_code` adapter implementing the interface in 04.
- Plugin or skill entry that makes the Lead the main session and dispatches Planner/Worker/Verifier via host-native fresh contexts.
- One minimal reference skill so a trivial task (e.g. add a pure function + test) can complete without external packs.
- Record at least one sanitized live run under `reports/3.0/`.
- Preflight reports host capabilities (even if incomplete).

**Dependencies:** M1.

**Acceptance criteria**
- A real `claude` invocation ends `verified` on a disposable repo for a trivial task.
- Lead is the only role that talks to the user in that run.
- Run directory contains the minimal artifacts; `end verified` is evidence-derived.
- Offline tests from M1 still pass.

**How to test**
- Live: one successful verified run + one intentional FAIL → retry → verified (or escalate).
- Offline: adapter unit tests with fakes.

**Failure prevented:** Claiming a host path that cannot actually complete a task; losing the "only Lead talks to Owner" property.

---

## M3 — Skills model + installer

**Tasks**
- `skill.json` / `SKILL.md` convention and loader.
- Installer CLI (or slash command) with short interview, overlap detection, skill-set writer.
- Run-start preflight against skill-set + adapter.
- Injection of skill instructions into role contexts at dispatch.
- Gates that require only the evidence keys declared by the active skills.
- At least one external example skill pack (e.g. "command-criterion discipline" or a small TDD pack) living outside the core package.
- Pause behaviour when a mandatory skill capability is missing.

**Dependencies:** M2.

**Acceptance criteria**
- Fresh install → interview → skill-set.json produced.
- Run with a chosen skill injects its instructions and checks its evidence keys.
- Missing mandatory capability → pause with actionable message; run not ended.
- Overlap between two skills is reported by the installer.
- Core package does not contain the category agent files of 2.x.

**How to test**
- Offline: installer unit tests, skill loader tests, gate tests with mock skill-sets.
- Live: one run that uses an external skill and one that pauses on a deliberately missing mandatory tool.

**Failure prevented:** Skills remaining baked into core; agents having to "remember" methodologies; silent start when the chosen skill cannot run.

---

## M4 — Hardening & first 3.0 release

**Tasks**
- Pause / resume path documented and tested (including mid-task adapter failure simulation).
- Optional strict profile that re-enables mutation-style checks for users who want them.
- Docs: README, contract (3.0), support matrix, migration guide (07), release notes.
- Packaging: installable artifact(s) for Claude Code; checksums; version 3.0.0.
- Support matrix updated: Claude Code (Windows) supported with live evidence; other hosts experimental or unsupported.
- Ensure 2.x remains installable side-by-side or clearly superseded with migration notes.

**Dependencies:** M3.

**Acceptance criteria**
- All M1–M3 tests green.
- At least the live evidence required by M2 (and any additional from M3) present.
- Release package builds reproducibly.
- Migration document matches 07.
- No claim of multi-host or multi-hour proof beyond what is recorded.

**How to test**
- Full offline suite.
- Live smoke on Claude Code.
- Fresh clone → install → interview → trivial verified run.

**Failure prevented:** Shipping without pause/resume; documentation drift; accidental multi-host claims.

---

## M5+ — Stretch (explicitly out of 3.0 scope)

- Secondary host adapter (Codex or generic CLI) with its own live evidence.
- Multi-Worker experiment (only after single-Worker 3.0 is stable).
- Long-run (≥90 min) context-management experiment with optional compression skill; record results before any mandatory adoption.
- Adaptive-execution research integration (only with new Owner authorization).

Each stretch item gets its own mini-plan and acceptance bar when prioritized.

## Testing strategy across milestones

- Prefer fast offline tests that exercise the state machine and gates.
- Live runs are expensive; use them for acceptance of host adapters and skill enforcement, not for every commit.
- Every new gate or check must document the failure mode it prevents (constraint from Owner).
- Avoid re-introducing the 2.x pattern of successive "corrective passes" that tighten fail-closed rules without a corresponding product milestone.