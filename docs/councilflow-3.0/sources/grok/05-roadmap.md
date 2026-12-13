# 05 — Roadmap (Small-Increment Milestones)

**Core Rule:** Build in small increments—working foundation, test, verify, then add. Never start a milestone until the previous milestone's acceptance tests pass.

---

## M0 — Cross-Platform Baseline & Debt Cleanup
- **Depends on:** Owner Decision D1, D6.
- **Tasks:**
  1. Fix hardcoded `python` in `tests/test_flow_integrity.py` (`sys.executable`) and verify `python3 -m unittest discover -s tests` passes on Linux/macOS as well as Windows.
  2. Fix POSIX process-tree timeout termination in `cfexec.py` (track/kill process group + child PIDs cleanly so `test_flow_exec_safety.py` passes on Linux).
  3. Add Linux/macOS matrix jobs (`ubuntu-latest`, `macos-latest`) to `.github/workflows/verify-portable-release.yml`.
  4. Tag `v2-final` on `main` (preserving 2.2.0) and scaffold the clean `councilflow/` 3.0 package directory.
- **Acceptance Criteria:**
  - `python3 -m unittest discover -s tests` exits 0 with 0 failures/errors on both Linux and Windows.
- **How to Test:**
  - `python3 -m unittest discover -s tests -v` (Linux/macOS + Windows CI).

---

## M1 — The "Boring" Core Skeleton (Zero Bundled Skills)
- **Depends on:** M0.
- **Tasks:**
  1. Implement the minimal `cf` CLI (`cf start`, `cf packet`, `cf dispatch`, `cf check`, `cf mutate`, `cf save-json`, `cf next`, `cf end`) in pure Python 3.11+ stdlib, preserving 2.x's verified trust gates (`baseline.json` pin, `check-aN.json` non-independence, `mutation-aN.json`, nonce-bound `dispatch-aN.json`, `locked_outcome: "FAIL"`, and `writes` scope gate).
  2. Remove all 19 hardcoded capabilities, `capabilities.json`, `capabilities.lock.json`, `toollog.py` Headroom blocker, and the 20 generated agent files.
  3. Author 4 neutral role templates (`lead` `SKILL.md`, `planner`, `worker`, `verifier`).
- **Acceptance Criteria:**
  - A full end-to-end offline run (`start` → `packet` → `dispatch` → `check` → `mutate` → `verdict` → `end verified`) and a retry loop (`FAIL` → `retry` → `PASS`) succeed with **zero** third-party skills or MCP servers installed.
  - All 2.x red-team/integrity invariants (re-rolled PASS after FAIL, edited criteria, un-reverted tautological test, out-of-scope write) are still blocked.
- **How to Test:**
  - `python3 -m unittest discover -s tests/v3/core -v` (porting the integrity/mutation/scope regression tests to `cf` 3.0).

---

## M2 — Mid-Run Pause/Resume & 2-Hour Long-Run Resilience
- **Depends on:** M1, Owner Decision D3.
- **Tasks:**
  1. Add `PAUSED` state to `run.json`, plus `cf pause <run-id> --reason ... --plugin ... --offer ...` and `cf resume <run-id> [--decision retry|skip|abort]`.
  2. Implement lightweight (<2s) `cf preflight` checking only the user's configured `skills-profile.json` tools.
  3. Implement rolling `checkpoint.md` (<2 KB) written at every stage transition, and ensure `cf next` returns compact pointers only (never raw diffs/logs).
  4. Simulate a mid-run Lead compaction/restart: start a run, complete Attempt 1 (FAIL), pause on a simulated plugin failure, resume in a **fresh process**, and finish Attempt 2 (`VERIFIED`).
- **Acceptance Criteria:**
  - `cf pause` preserves attempt number, pinned criteria, and prior evidence; `cf resume` restores exact state in one command.
  - `checkpoint.md` stays under 2 KB regardless of diff/log size.
- **How to Test:**
  - `python3 -m unittest tests/v3/test_pause_resume.py -v`
  - Manual/scripted headless test: run a 2-attempt task where the Lead process is killed after Attempt 1 and resumed in a new session.

---

## M3 — Interactive Installer (`cf init`), Overlap Detection & Host Adapters
- **Depends on:** M1, Owner Decision D4, D5.
- **Tasks:**
  1. Build `cf init` (interactive CLI + non-interactive `--yes --host ...` flags for testing): scans `~/.agents/skills/`, `~/.claude/skills/`, `~/.cursor/skills/`, `~/.gemini/skills/`, repo-local skill dirs, and MCP configs.
  2. Implement deterministic overlap detection (duplicate names across paths; overlapping `name`/`description` role-category tags).
  3. Implement the 4-step interview and write `skills-profile.json`.
  4. Build thin adapter generators for **Claude Code** (`~/.claude/skills/councilflow/`, `~/.claude/agents/cf-*.md`), **Codex CLI** (`~/.agents/skills/councilflow/`, `.codex/agents/cf-*.toml`), and **Cursor / Gemini CLI / OpenCode** (`~/.agents/skills/councilflow/` + host agent configs).
  5. Bind `skills-snapshot.json` at `cf start` and inject `required_skills` into `packet-aN.json`.
- **Acceptance Criteria:**
  - `cf init --host claude-code --non-interactive` and `cf init --host codex --non-interactive` produce valid host-native files and pass `cf doctor` in <2 seconds.
  - Duplicate/overlapping skills trigger clear warnings; `required_skills` appear in `packet-aN.json` without manual copy-paste.
- **How to Test:**
  - `python3 -m unittest tests/v3/test_installer.py tests/v3/test_adapters.py -v`
  - Live smoke test: 1 real run on Claude Code and 1 real run on Codex CLI (or second available host) using user-selected skills.

---

## M4 — Sequential Slices for Large Changes
- **Depends on:** M2, M3.
- **Tasks:**
  1. Add optional slice decomposition (`slices.json`: ordered list of `{slice_id, goal, writes, depends_on}`) authored by the Planner for tasks touching >5 files or >150 lines.
  2. Run each slice sequentially through Worker → Check/Mutate → Verifier, updating `checkpoint.md` between slices so each Worker and Lead turn stays small.
  3. Run a final integration check/Verifier pass across all slices before `end verified`.
- **Acceptance Criteria:**
  - A multi-slice task (3 slices) completes end-to-end with per-slice `writes` isolation and a final combined `check`/`verdict`.
- **How to Test:**
  - `python3 -m unittest tests/v3/test_slices.py -v`
  - Live 1–2 hour multi-slice test run in a throwaway repo.

---

## M5 — Optional Extensions (Benchmarked Only)
- **Depends on:** M4, Owner Decision D2.
- **Tasks:**
  1. **Optional parallel Workers (`--parallel`):** Dispatch disjoint-`writes` slices concurrently on hosts supporting parallel subagents (Claude Code, Codex, Cursor).
  2. **Optional context-compression plugin (e.g., Headroom):** Register as a standard `context` plugin in `skills-profile.json`; benchmark CPAT (`cost / P_accept`) against M4's structural `checkpoint.md` baseline before recommending.
- **Acceptance Criteria:**
  - Parallel slice merge conflict check refuses overlapping `writes` before dispatch.
  - Any cost/efficiency claim is backed by paired benchmark runs in `experiments/`.
- **How to Test:**
  - `python3 -m unittest tests/v3/test_parallel_slices.py -v` and paired benchmark script.
