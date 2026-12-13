# 01 — Current State (2.2.0 @ `e0c142f`)

Labels: **[VERIFIED]** read from the repo or observed by running it · **[INFERRED]** a conclusion from verified facts · **[SPECULATION]** plausible, not observed.

Both source plans reviewed the same commit. Where they reported different facts, the merge re-checked the repo (Linux, Python 3.13, 2026-12-13). Corrections are marked **(re-checked)**.

---

## 1. What works

- **Four-role contract** — Lead (main session), Planner (optional), Worker (fresh per attempt), Verifier (independent). Contract: `docs/councilflow-2.0.md`; entry: `plugins/councilflow/skills/flow/SKILL.md`; invocation `/councilflow:flow <task>`. [VERIFIED]
- **Trust gates that earned their place** [VERIFIED]:
  - criteria pin (`baseline.json`, SHA-256) — stops a Worker or retry from silently weakening criteria;
  - `check-aN.json` marked `independent: false` — an exit-0 command is never treated as the Verifier's approval;
  - nonce-bound `dispatch-aN.json` + `verdict-aN.json` — stops stale, hand-written or cross-attempt verdicts;
  - `locked_outcome: "FAIL"` — stops re-dispatching Verifiers to shop for a PASS;
  - scope gate against the real tree, not the Worker's `changed_files` claim;
  - mutation probe (`cfmutation.py`) — catches tautological criterion commands and test-only changes.
- **Deterministic routing** (`routes.json`, tag table + raise-only risk rules) replaced the semantic-router/FastEmbed dependency on 2026-12-12. [VERIFIED per Grok; not re-run]
- **Live evidence** of real `claude -p "/councilflow:flow …"` runs ending `verified` (retry recovery, frontend, Tailwind, ADHD planner) and correctly escalating: `reports/councilflow-2x-mission/live-run-1/2/3`. [VERIFIED]
- **Packaging**: `tools/build_claude_plugin.py` → `dist/councilflow-claude-plugin.zip` + sha256; version source `plugins/councilflow/.claude-plugin/plugin.json` = 2.2.0. [VERIFIED]
- **Offline suite**: 571 tests. [VERIFIED]

## 2. What is broken or limited

**Test results on Linux (re-checked).** With both `python` and `python3` on PATH, `python3 -m unittest discover -s tests` gives **4 failures, 1 skip of 571** [VERIFIED]:

| Failing test | Likely cause |
| :--- | :--- |
| `test_claude_plugin.PackageTests.test_committed_release_artifacts_match_isolated_rebuilds` | ZIP compressed bytes differ from the committed artifact — zlib/Python version–dependent compression [INFERRED] |
| `test_flow_capabilities.AdhdTests` × 3 | `resolve --role planner` exits 2 — the ADHD capability is not installed on this machine, so the hardcoded registry blocks [INFERRED] |

Grok reported **57 failures + 2 errors** in its environment. The bulk came from criteria hardcoded as `python -c …` (`tests/test_flow_integrity.py:26-27`, also line 623) on a machine with only `python3` on PATH. That hardcoding is real [VERIFIED], and the same `python -I` assumption is in `SKILL.md` and `hooks.json` [VERIFIED per Grok]. Grok also reported the POSIX process-tree timeout tests failing; **in the re-check they passed** [VERIFIED], so that failure is environment-dependent, not a confirmed bug. M0 still adds a CI job on Linux so the next regression is seen instead of argued about.

Other limits [VERIFIED]:
- Official support is Windows + Claude Code only (`docs/technical/support.md`); CI runs only `windows-latest` (3 jobs in the release workflow).
- Codex for 2.x: "possible future extension, not implemented or tested".
- Install is per-session (`claude --plugin-dir …` or extracted zip); no marketplace root.
- The 2.x core itself depends on the plugin's skills being installed: a missing third-party skill makes tests (and runs) fail — the ADHD failures above are a small live example of the "mandatory capability blocks everything" problem 3.0 is meant to remove. [INFERRED]

## 3. What is unproven

| Item | Status |
| :--- | :--- |
| Runs of ~2 hours without context rot | No record; longest recorded e2e ≈ 245 s |
| Headroom inside a live run | MCP canary only; "what it compresses is not checked" |
| Skill *application* (vs. presence/preload) | Presence only |
| Cost / quality gain vs. single agent | `experiments/direct-vs-councilflow/`, `verifier-tier/` never run live (D-14 spend deferred) |
| Full-stack / pixel bundles | Configured, never run live |
| Any non-Claude host; Linux/macOS live | None |
| Adaptive execution (ADR-001) | Accepted, not authorized |

## 4. What is over-built for a boring skeleton

| Item | Size (re-checked) | Problem |
| :--- | :--- | :--- |
| Capability registry `capabilities.json` | 574 lines, **21** capabilities (both plans said 19) [VERIFIED] | Hardcodes headroom, codebase-memory, ponytail-ultra, karpathy-guidelines, independent-verification, adhd, frontend-design, impeccable, ui-ux-pro-max, web-design-guidelines, website-stack, tailwind, react, 7× antislop, browser-verification; blocks when any is missing/unpinned |
| Generated agent files | **20** in `plugins/councilflow/agents/` [VERIFIED] | Exist only because Claude Code `skills:` frontmatter is static per agent; each new conditional skill multiplies the matrix |
| Plugin Python surface | 5,511 lines across scripts + hooks [VERIFIED] | 12 completion conditions and dozens of edge-case rules |
| Dashboard `cfdash.py` | 1,020 lines [VERIFIED] | Bundled inside the core skill although it cannot control the workflow |
| Mandatory Headroom gate | `toollog.py` must see a `headroom_compress` by the Lead before Worker dispatch | Couples progress to a hook + `python` on PATH + an unproven MCP |
| Mutation probe | Two fresh repo copies per check | Real value, high cost on every run |
| Corrective-pass history | RELEASE.md shows repeated "second/third review" tightening passes | Matches the Owner's diagnosis: auditing stalled development and burned usage [INFERRED + Owner statement] |

## 5. Status of existing plans

| Document | Status vs 3.0 |
| :--- | :--- |
| `docs/councilflow-2.0.md` | Active 2.x contract. Its invariants (pin, separate Worker/Verifier, evidence before `verified`) carry into 3.0; its hardcoded bundle and Claude-only hooks do not. |
| `docs/CouncilFlow-Full-Plan/` | Historical (v1, five roles). Only anti-self-certification ideas remain relevant. |
| `docs/decisions/ADR-001-*`, `docs/adaptive/`, `CHARTER-AMENDMENT-001.md` | Accepted, not authorized; v1-era. Not in 3.0 core. Its *slice readiness* idea is reused (without SQLite) in M7. Charter files are frozen — never edit. |
| `docs/plans/` (tabsplit, lifegrid) | Superseded bug-fix plans. |
| `docs/gate3/` | Frozen historical record — never edit. |
| `docs/research/Smarter-Extensions-PLAN-2026-12-05` | Phases 0–2 landed in 2.x; later phases (more hardcoded skills) superseded by 3.0. |
| `docs/research/AI-Agent-Token-and-Context-Efficiency-2026-11-15` | Valid, non-normative. Its `CPAT = cost / P_accept` measure is the bar any efficiency claim in 3.0 must meet. |
| `reports/2x-upgrade/OWNER-DECISIONS.md` | D-10 (tamper-evident, not adversarial sandbox) stays. D-09 (Windows-only) and D-12 (mandatory bundle) are revisited by D1/D3. D-13 (no run migration) and D-14 (spend deferred) inform 3.0. |
