# 06 — Risks and Open Questions

## Risks

| Risk | Likelihood | Impact | Mitigation |
|------|------------|--------|------------|
| Simplification removes a gate that was preventing real false-PASS | Medium | High | Keep pin, nonce, independent Verifier, simple command check, attempt limit. Make mutation/strict available as opt-in. Require live regression of the known 2.x failure modes (genuine FAIL then PASS) under the simplified core. |
| Skills model becomes a new complexity sink | Medium | Medium | Keep skill.json minimal; installer interview short; no skill may add a new *role*. Review any skill that requests new core gates. |
| Host adapter surface grows faster than evidence | High | High | Hard rule: no "supported" claim without live verified run. Prefer one solid adapter over several experimental ones. |
| Pause/resume is implemented but rarely works in practice (host state lost) | Medium | Medium | Design resume around the durable run directory, not around in-memory host session state. Document host-specific resume limits. |
| Development stalls again on integrity polish | High (history) | High | Milestone acceptance is product capability, not additional fail-closed rules. Any new gate must name the failure it prevents and be justified against the "boring" goal. |
| 2.x users are stranded or confused | Medium | Medium | Clear migration guide (07); side-by-side install or explicit supersession message; no silent format mixing (v3 run dir). |
| Long-run context rot still occurs | High (unproven) | Medium–High | Explicit state files; short role contexts; do not promise 2 h until measured. Optional compression skill only. |

## Open questions (evaluate, recommend, do not assume)

### Q1 — Multiple Workers for large changes; cheap vs strong models

**Owner status:** Undecided.

**Evidence today:** 2.x is deliberately single-lane (one Worker per attempt). Live runs used one Worker at a time. Parallelism appears only inside the ADHD planner experiment.

**Recommendation:** **Defer past M4.**  
Reasons:
- Single Worker + per-role model/effort selection already gives cheap-vs-strong control without coordination protocol.
- Multiple Workers re-introduce partitioning, merge, and evidence-attribution problems the single-lane design avoided.
- The boring skeleton goal is better served by finishing M1–M4 first.
- If revisited, start with an experiment that keeps one Verifier and one Lead, and records cost/quality deltas against single-Worker baselines.

### Q2 — Context compression for the Lead (e.g. Headroom)

**Owner status:** Undecided.

**Evidence today:** Headroom is a mandatory infrastructure capability in 2.x for some roles; live workflow proof is only a canary. No multi-hour run evidence exists.

**Recommendation:** **Optional external skill only for 3.0.**  
Reasons:
- Making it mandatory recreates the "unresolved capability blocks the run" failure mode that goal 5 is trying to escape.
- Compression quality and safety (does it drop load-bearing facts?) are unproven for this workflow.
- Prefer durable run-directory state and short role contexts as the primary defence against context rot.
- Authorize a measured experiment (target ≥90 min wall time) after M4; adopt into core only if the experiment shows clear benefit without new failure modes.

### Q3 — Adaptive execution (ADR-001) track

**Status:** Accepted by Owner, implementation not authorized.

**Recommendation:** Keep as research. Do not fold into 3.0 core. The adaptive ledger/plan/evidence separation is interesting but orthogonal to (and larger than) the boring council skeleton. Revisit only with fresh authorization after 3.0 is stable.

### Q4 — How much of the mutation probe to keep

**Recommendation:** Default path = simple command check on the real tree + Verifier judgement. Strict profile (opt-in via skill or flag) may re-enable discrimination probes. This preserves the safety net for users who want it without forcing every run to pay the cost.

### Q5 — Windows-only vs broader offline testing

**Recommendation:** Expand offline CI to Linux early (M1/M2). Keep the *supported live host* claim limited to what has live evidence (Claude Code on Windows initially). Do not claim Linux/macOS live support until a live run is recorded.

## Decision log (to be filled by Owner)

| ID | Question | Owner decision | Date |
|----|----------|----------------|------|
| D1 | Simplified core (demote mutation, category agents, …) | | |
| D2 | External skills + installer + enforcement | | |
| D3 | Host strategy (Claude first, thin adapters) | | |
| D4 | Multiple Workers | Defer (recommended) | |
| D5 | Lead compression | Optional external (recommended) | |
| D6 | Adaptive track in 3.0 | Research only (recommended) | |
| D7 | CI / support matrix expansion | | |