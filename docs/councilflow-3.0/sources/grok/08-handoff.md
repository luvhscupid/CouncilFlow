# 08 — Coding Agent Handoff Instructions

Use this document to execute CouncilFlow 3.0 **milestone by milestone**. Do not skip ahead, do not add unrequested features or audits, and verify every milestone's acceptance command before moving to the next.

---

## Global Rules for the Executing Agent

1. **Read first:** `00-README.md`, `02-target-architecture.md`, `03-skills-and-installer.md`, `04-host-portability.md`, `05-roadmap.md`.
2. **Zero external runtime dependencies for `cf`:** Python 3.11+ standard library only (`pip install` must never be required to run `cf`).
3. **Small commits, test-first:** Write or port the milestone's tests first, see them fail, implement the smallest clean change, and verify 0 failures before committing.
4. **Every gate must prevent a named failure:** If you add a check, document which failure in `02-target-architecture.md §4` it prevents.
5. **Preserve historical records:** Never edit `docs/gate3/`, `docs/decisions/CHARTER-AMENDMENT-001.md`, or `archive/v1/`.

---

## Milestone Execution Checklist

### Milestone M0: Cross-Platform Baseline
- **Goal:** Green test suite on Linux, macOS, and Windows; `v2-final` tagged.
- **Steps:**
  1. Replace hardcoded `python` in `tests/test_flow_integrity.py` (`CRITERIA`) with `sys.executable`.
  2. Fix POSIX process-tree kill in `plugins/councilflow/skills/flow/scripts/cfexec.py` (`_run_shell`) so spawned grandchild processes are reliably terminated on timeout on Linux/macOS.
  3. Run `python3 -m unittest discover -s tests -v` and confirm **0 failures, 0 errors**.
  4. Update `.github/workflows/verify-portable-release.yml` to run on `ubuntu-latest`, `macos-latest`, and `windows-latest`.
  5. Create git tag `v2-final` (with Owner approval) and scaffold `councilflow/` for 3.0.

### Milestone M1: Boring Core Skeleton
- **Goal:** Working 4-role `cf` CLI with zero bundled skills.
- **Steps:**
  1. Port core state machine (`cfcore`, `cfexec`, `cfmutation`, `cfgates`, `cfevidence` essentials) into `councilflow/` using `.councilflow/v3/<run-id>/` and `run.json`.
  2. Strip out `capabilities.json`, `capabilities.lock.json`, `toollog.py` Headroom blocker, and the 20-agent generator.
  3. Write minimal neutral templates: `councilflow/templates/SKILL.md` (Lead), `planner.md`, `worker.md`, `verifier.md`.
  4. Port all integrity, mutation, nonce, `locked_outcome`, retry-cause, and `writes` scope-gate tests to `tests/v3/core/`.
  5. **Verify:** Run `python3 -m unittest discover -s tests/v3/core -v` → 0 failures.

### Milestone M2: Pause/Resume & Long-Run Checkpoints
- **Goal:** Mid-run `PAUSED` state and `<2 KB` `checkpoint.md` for 2-hour runs.
- **Steps:**
  1. Implement `cf pause`, `cf resume`, and lightweight `cf preflight` (<2s, checks only active `skills-profile.json` items).
  2. Auto-generate/update `checkpoint.md` on every `cf` state transition; ensure `cf next` returns file paths + short status only.
  3. Write `tests/v3/test_pause_resume.py` covering: preflight pause → skip → complete; mid-run Worker `tool_unavailable` → `cf pause` → `cf resume --decision retry` in a fresh process → `end verified`; `checkpoint.md` size cap (<2 KB).
  4. **Verify:** Run `python3 -m unittest tests/v3/test_pause_resume.py -v` → 0 failures.

### Milestone M3: Installer (`cf init`) & Host Adapters
- **Goal:** Interactive setup, overlap detection, `skills-profile.json`, and Claude Code + Codex + Cursor/Gemini adapters.
- **Steps:**
  1. Implement `cf init` (interactive + `--non-interactive` for CI) scanning `~/.agents/skills/`, `~/.claude/skills/`, `~/.cursor/skills/`, `~/.gemini/skills/`, and repo-local equivalents.
  2. Implement deterministic overlap warnings (duplicate names; overlapping role/category keywords).
  3. Implement host adapters in `councilflow/adapters/` (`claude_code.py`, `codex.py`, `agentskills.py`) generating host-native skill/agent files and a cross-platform `cf` invocation shim.
  4. Bind `skills-snapshot.json` at `cf start` and inject `required_skills` into `packet-aN.json` and `report-aN.json` (`skills_read` check).
  5. **Verify:** Run `python3 -m unittest tests/v3/test_installer.py tests/v3/test_adapters.py -v` → 0 failures, plus 1 live run on Claude Code and 1 on Codex CLI.

### Milestone M4: Sequential Slices
- **Goal:** Multi-slice execution for large tasks without context rot.
- **Steps:**
  1. Add `slices.json` support to `cf packet` and `cf next` (sequential execution, per-slice `writes` isolation, final integration check).
  2. Update `checkpoint.md` between slices.
  3. **Verify:** Run `python3 -m unittest tests/v3/test_slices.py -v` → 0 failures.

### Milestone M5: Optional Extensions (Only After M4 Live Validation)
- **Goal:** Optional `--parallel` disjoint slices and optional context-compression plugins, backed by paired benchmarks.
- **Steps:**
  1. Implement `--parallel` slice dispatch with static `writes` disjointness check.
  2. Run paired benchmark in `experiments/` comparing CPAT (`cost / P_accept`) before enabling any model-tiering or compression defaults.
