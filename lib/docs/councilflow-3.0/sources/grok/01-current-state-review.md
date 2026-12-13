# 01 — Current State Review (`main` @ `e0c142f`)

Every important claim below is labeled:
- **`[VERIFIED]`** — directly read from repository files or observed by running commands/tests in this environment.
- **`[INFERRED]`** — logical conclusion drawn from verified files and test behavior.
- **`[SPECULATION]`** — hypothesis about future runtime or user behavior not directly testable offline.

---

## 1. What Works Today `[VERIFIED]`

- **Core 2.x verification integrity and pinning (`plugins/councilflow/skills/flow/scripts/cfcore.py`, `cfgates.py`, `cfexec.py`, `cfmutation.py`):**
  - Criteria pinning (`baseline.json` SHA-256) prevents Workers or retries from silently dropping or altering acceptance criteria `[VERIFIED]`.
  - Separation of `check-aN.json` (`independent: false`) from Verifier `verdict-aN.json`, plus nonce-bound dispatch (`dispatch-aN.json`) and `locked_outcome: "FAIL"` on rejected FAIL verdicts, closes self-approval and verdict-shopping bypasses `[VERIFIED]`.
  - Mutation probing (`cfmutation.py` / `cfexec.py`) creates two fresh repo copies to test whether criterion commands discriminate between the Worker's change and `HEAD`, and catches test-only changes (`code_only_exit`) `[VERIFIED]`.
  - Scope gate (`scope_changes`) compares actual git/disk state against `start-snapshot.json` rather than trusting the Worker's `changed_files` claim `[VERIFIED]`.
- **Deterministic routing (`plugins/councilflow/skills/flow/routes.json`):**
  - Replaced the Aurelio semantic-router + FastEmbed dependency on 2026-12-12 with a zero-dependency deterministic tag table + raise-only `risk_rules` (`cf2-tiers-v2`) `[VERIFIED]`.
- **Offline test coverage on Windows:**
  - `test_claude_plugin.py` (10), `test_flow_brief.py` (2), `test_flow_dashboard.py` (28), `test_flow_install.py` (15), `test_flow_lead_handlers.py` (7), `test_flow_lessons.py` (9), `test_flow_mutation_gate.py` (6), `test_flow_mutation_isolation.py` (39), `test_flow_mutation_rule.py` (3), `test_flow_retry_causes.py` (19), `test_flow_tool_log.py` (7), `test_flow_v2.py` (52), `test_release_contract.py` (15) all pass on Linux as well `[VERIFIED]`.
- **Live Claude Code 2.x runs (recorded evidence):**
  - `reports/councilflow-2x-mission/live-run-2/` and `live-run-3/` document real `claude -p "/councilflow:flow ..."` runs completing `verified` for backend retry, frontend (`flow-worker-frontend`), Tailwind (`flow-worker-frontend-tailwind`), and ADHD Planner (`flow-planner-adhd` spawning parallel branches) `[VERIFIED]`.

---

## 2. What Is Broken Today `[VERIFIED]`

Running `python3 -m unittest discover -s tests -v` on Linux (`e0c142f`) produced **57 failures and 2 errors out of 571 tests** `[VERIFIED]`:

1. **Hardcoded `python` binary instead of `sys.executable` / `python3`:**
   - `tests/test_flow_integrity.py:24-25` hardcodes `"python -c \"print('OK')\""` in `CRITERIA`. On Linux/macOS environments where only `python3` exists on `PATH`, every criterion command exits 127, causing **55 test failures/errors** across `test_flow_bundle_requirements.py` (3), `test_flow_capabilities.py` (9), `test_flow_capability_evidence.py` (9 fail, 2 err), `test_flow_completion_contract.py` (5), `test_flow_integrity.py` (10), `test_flow_red_team.py` (2), `test_flow_review_fixes.py` (1), `test_flow_single_lane.py` (5), and `test_flow_verdict_integrity.py` (9) `[VERIFIED]`.
   - The same assumption is baked into `plugins/councilflow/skills/flow/SKILL.md:154` (`python -I "${CLAUDE_SKILL_DIR}/scripts/cf.py"`), `plugins/councilflow/hooks/hooks.json:3-4`, and `plugins/councilflow/skills/brief/SKILL.md:35-36` `[VERIFIED]`.
2. **POSIX process-tree timeout kill is broken:**
   - `tests/test_flow_exec_safety.py::LifecycleTests::test_lifecycle_check_timeout_kills_the_process_tree` and `test_lifecycle_mutation_timeout_kills_the_process_tree_and_never_discriminates` **fail on Linux** (`grandchild <pid> survived the timeout`) `[VERIFIED]`. `cfexec.py:90-95` calls `os.killpg(proc.pid, signal.SIGKILL)`, which fails to kill grandchildren if the shell or child detached or did not share the expected PGID `[INFERRED]`.
3. **Test module import fragility:**
   - Running `python3 -m unittest tests/test_flow_completion_contract.py` directly fails with `ModuleNotFoundError: No module named 'test_flow_integrity'` unless run from `tests/` or via `discover -s tests` `[VERIFIED]`.
4. **Windows-only support (`docs/technical/support.md:10`, `.github/workflows/verify-portable-release.yml:17`):**
   - CI only runs on `windows-latest`; Linux and macOS are explicitly unsupported `[VERIFIED]`.
5. **No `claude plugin install` marketplace support:**
   - `docs/technical/support.md:29-31` confirms there is no root `.claude-plugin/marketplace.json`, forcing users into session-only `claude --plugin-dir ...` `[VERIFIED]`.

---

## 3. What Is Unproven `[VERIFIED]`

Per `docs/councilflow-2.0.md`, `reports/councilflow-2x-mission/README.md`, `reports/2x-upgrade/OWNER-DECISIONS.md`, and `reports/single-lane-trust-upgrade/CHANGE-LOG.md`:

- **Full-stack and pixel agent bundles:** Configured in `capabilities.json`, never executed in a live run `[VERIFIED]`.
- **Headroom compression inside a live CouncilFlow run:** Only MCP connectivity and a standalone canary were tested; no live run has demonstrated token savings or quality preservation from Headroom `[VERIFIED]`.
- **Skill *application* (`APPLIED` / `VALIDATED`):** `cf.py` only checks that a skill is in `skills:` frontmatter (`PRELOADED`) or seen in `--debug-file` (`OBSERVED`). Whether the Worker actually followed `karpathy-guidelines` or `antislop` remains unverified `[VERIFIED]`.
- **Efficiency, cost, or quality gains vs. single-agent:** `experiments/direct-vs-councilflow/` and `experiments/verifier-tier/` were never run with live models due to `D-14` (spend deferred) `[VERIFIED]`.
- **Long-running stability (~2-hour runs):** No recorded run exceeds a few minutes (e.g., `reports/councilflow-2.0-e2e/` was 245s) `[VERIFIED]`.
- **Non-Claude hosts:** Codex 2.x support is explicitly "not implemented or tested" (`README.md:13`), and Cursor/Gemini/OpenCode are unaddressed `[VERIFIED]`.

---

## 4. What Is Over-Built (and Stalled Development) `[VERIFIED]` / `[INFERRED]`

1. **Combinatorial agent proliferation (`plugins/councilflow/agents/flow-*.md`):**
   - **20 generated agent files** exist solely because Claude Code subagent `skills:` frontmatter is static per agent (`flow-worker-frontend-pixel-tailwind.md`, `flow-verifier-fullstack-pixel.md`, etc.) `[VERIFIED]`. Adding one more conditional skill doubles the matrix `[INFERRED]`.
2. **Rigid, hardcoded capability registry (`plugins/councilflow/skills/flow/capabilities.json` — 575 lines, 19 capabilities):**
   - Hardcodes 19 specific external skills/plugins (`ponytail`, `karpathy-guidelines`, `antislop-*`, `impeccable`, `ui-ux-pro-max`, `website-stack`, `tailwind`, `react`, `adhd`, `headroom`, `codebase-memory`) and blocks Worker dispatch if *any* is missing or unpinned `[VERIFIED]`.
   - Forces every machine to run `cf.py capabilities --pin` and maintain `capabilities.lock.json` `[VERIFIED]`.
3. **Mandatory Headroom gate (`SKILL.md:33`, `toollog.py:46-47`):**
   - `cf.py resolve --role worker` blocks until `tool-log.jsonl` records a successful `mcp__headroom__headroom_compress` call by `lead`, even though `docs/councilflow-2.0.md` admits *"what it compresses is not checked"* `[VERIFIED]`. This couples workflow progress to a fragile hook + `python` on PATH + an unproven MCP server `[INFERRED]`.
4. **Excessive plugin script surface (5,511 lines) & dashboard (`cfdash.py` — 1,020 lines):**
   - `cfdash.py` is 1,020 lines of local HTTP server/UI code bundled inside the plugin skill `[VERIFIED]`, despite `PRODUCT.md` noting it cannot control the workflow `[VERIFIED]`.
   - `cf.py` + `cfcore` + `cfexec` + `cfevidence` + `cfgates` + `cflessons` + `cfmutation` + `cfcaps` enforce 12 completion conditions and dozens of edge-case audit rules, which drove heavy auditing and burned usage limits `[VERIFIED]` / `[INFERRED]`.
5. **Dual-mode / stale documentation sprawl:**
   - The repo contains 50+ planning/audit/research Markdown files across `docs/CouncilFlow-Full-Plan/`, `docs/adaptive/`, `docs/decisions/`, `docs/plans/`, `docs/research/`, `docs/superpowers/`, and `reports/` `[VERIFIED]`.

---

## 5. Status of Existing Plans & Documents

| Document / Folder | Status | Rationale |
| :--- | :--- | :--- |
| **`docs/councilflow-2.0.md`** | **Active 2.x Contract (Superseded by 3.0 plan)** | Governs 2.2.0 today. Its core invariants (pinned criteria, separate Worker/Verifier, mutation check) remain **valid** for 3.0; its hardcoded capability bundle and Claude-only hooks are **superseded** `[VERIFIED]`. |
| **`docs/CouncilFlow-Full-Plan/`** | **Archived / Superseded (v1)** | Written for the retired Codex v1 5-role skill (`Planner, Manager, Worker, Tester, Reviewer`) `[VERIFIED]`. Only its anti-self-certification principles remain relevant `[INFERRED]`. |
| **`docs/adaptive/` & `docs/decisions/ADR-001-*` & `CHARTER-AMENDMENT-001.md`** | **Contradictory / Superseded (v1-era)** | Written 2026-11-26/27 for v1 (`experiments/adaptive-execution/`, which no longer exists in `experiments/`), referencing SQLite (`ADR-001 §7`), 5 roles, and `.agents/skills/council-flow/` `[VERIFIED]`. **Contradicts** 2.x's 4-role model (`AGENTS.md`). However, ADR-001's **slice readiness** and **unconfirmed default budget** ideas are useful if adapted cleanly to 3.0 `[INFERRED]`. |
| **`docs/plans/tabsplit-bug-fixes.md` & `lifegrid-findings.md`** | **Superseded (v1-era)** | Address v1 `contracts.py` / `planner_contract.py` bugs from 2026-11-25 `[VERIFIED]`. |
| **`docs/research/CouncilFlow-Smarter-Extensions-PLAN-2026-12-05.md`** | **Partially Implemented / Partially Superseded** | Phase 0 (hook verification), Phase 1 (`toollog.py`), and Phase 2 (`brief` skill) were implemented in 2.x `[VERIFIED]`. Phases 3–10 (hardcoding more skills, coverage, slash commands) are **superseded** by 3.0's plugin-agnostic direction `[INFERRED]`. |
| **`docs/research/AI-Agent-Token-and-Context-Efficiency-2026-11-15.md`** | **Valid (Non-normative)** | Its core formula (`CPAT = cost / P_accept`) and "measure before optimizing" principle directly inform our pushback on premature multi-model/Headroom complexity `[VERIFIED]`. |
| **`reports/2x-upgrade/OWNER-DECISIONS.md`** | **Active for 2.x; D-09/D-11/D-12 Revisited in 3.0** | `D-10` (tamper-evident, not adversarial sandbox) stays **valid**. `D-09` (Windows-only) and `D-12` (mandatory third-party skill bundle) are **superseded** by 3.0 Goals 2 & 4 `[VERIFIED]`. |

---

## 6. Where This Plan Disagrees With Your 3.0 Direction

1. **"Ships as a global plugin that runs on mostly any host" (Goal 4):** There is **no universal plugin format** across Claude Code, Codex CLI, Cursor, Gemini CLI, and OpenCode `[VERIFIED]` (see `04-host-portability.md`). Trying to ship one monolithic plugin will fail. **Counter-proposal:** Ship a **portable core** (`cf` CLI + `SKILL.md` open standard) plus **thin host adapters** generated by `cf init`.
2. **"Chosen skills are enforced by the workflow" (Goal 3):** Only Claude Code supports `skills:` frontmatter preloading on subagents, and even there, *preloading* does not prove *application* `[VERIFIED]`. On Codex/Cursor/Gemini, subagents cannot preload skills via frontmatter `[VERIFIED]`. **Counter-proposal:** Distinguish **packet-injected** (guaranteed in prompt/context) from **host-preloaded** (Claude Code only) and **verifier-checked** (advisory), and never claim cross-host enforcement that hosts cannot deliver.
3. **"An installer checks for overlaps... through a short interview" (Goal 2):** Over-engineering the installer risks recreating `capabilities.json` complexity. **Counter-proposal:** Keep `cf init` to a 3–5 question interview writing a tiny `skills-profile.json` with deterministic overlap warnings (same role + same category/purpose), no LLM-based semantic matching.
4. **"Context compression for the Lead (for example Headroom)" (Undecided):** Headroom is unproven in live runs and currently a brittle blocker `[VERIFIED]`. **Counter-proposal:** Solve 2-hour context rot **structurally** (disk checkpoints + `cf resume` + compact pointers) first; make Headroom an optional plugin.
5. **"Multiple Workers for large changes, cheap models for simple parts" (Undecided):** Unproven (`D-14`) and high risk of burning quota on failed cheap-model attempts `[VERIFIED]`. **Counter-proposal:** Defer parallel Workers to M5; use simple per-role model defaults first, and add sequential slices in M4 before any parallelism.
