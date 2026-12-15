# Phase 6 live chain run: /councilflow on one session

Date: 2026-12-15. Host: Claude Code. Each role (Planner, Worker, Verifier, review Verifier) ran as a fresh
subagent using its rendered role prompt. The Lead was the main session and followed `lead.SKILL.md`. The Owner's
words were scripted.

Scratch repo: `calc.py` at base commit `52d0717`, where `add` was broken.
Owner: "calc's add is broken, fix it. and add a sub function while you're at it". Autonomy level 1.

## Event log (`events.jsonl`)

| E | kind | by | note |
|---|------|----|------|
| 1 | owner | | Owner words recorded verbatim |
| 2 | autonomy | | level 1 |
| 3 | proposal (explore) | Planner | I1 fix add, I2 add sub (core build, held); I3 test file (optional) |
| 4 | accept | lead-assumed | E3 core items: these are the Planner's reading of the Owner's own words |
| 5 | proposal (converge) | Planner | 4 defaults, **all marked risky** (finding 1) |
| 6 | proposal (converge) | Planner | re-converge after the fix: D1–D4, none risky |
| 7 | accept defaults | lead-assumed | D1–D4 |
| 8 | approval execute | lead-assumed | allowed: every default was accepted and none was risky |
| 9 | proposal (final) | Planner | `cf3-spec-1`, stamped `think_session` + `base_commit` |

`cf think save` wrote `spec.md`, `cf start --spec` raised no staleness question, the Worker changed `calc.py`
(`calc.diff`), `cf check` reported nothing failed and no scope problems, the Verifier returned PASS and the run ended
**VERIFIED**. `cf review start --run` found no judgment calls, and a fresh review Verifier returned PASS.

**Acceptance (no risky defaults means zero Owner input until the report):** met. After E1 every event is either the
Planner's or the Lead's `lead-assumed`. The report lists the assumed items from `cf think status` (`assumed`):
the E4 accept, D1–D4 and the E8 execute approval.

## Findings

1. **Fixed: every default was risky.** The rule "risky when any of its items is core" caught every default,
   because every default names a core item. Even "use `python` on PATH" stopped the chain. Defaults now carry
   `outcome: bool`. A default is risky iff it names a `guarded` item, or it has `outcome: true` and names a `core` item.
   `planner.md` tells the Planner never to set `outcome: false` to avoid the stop. Tests cover a safe default, a
   core-outcome default, a guarded default and a context-only default.
2. **Fixed (cosmetic):** `cf think record` reported final-mode proposals as `mode: explore` along with held items and
   budget. It now reports `mode: final` and the final kind.
3. **Open:** `cf check` and `cf review start` run the criteria commands without `PYTHONDONTWRITEBYTECODE`, so Python
   criteria leave an untracked `__pycache__/` in the workdir. Both Verifiers flagged it. The Lead deleted it.
4. **Open:** saving is not an event, so after `cf think save` the `next_action` from `cf think status` still says to
   save. The lead-assumed approval also records `workdir: ""`.
