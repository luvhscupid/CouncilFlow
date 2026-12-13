# 06 — Roadmap

Rules: working foundation → test → verify → add. A milestone starts only when the previous one's acceptance is recorded in `reports/3.0/mN-acceptance.md` and the Owner says go. Acceptance is **product capability**, never "one more fail-closed rule". No milestone depends on an unproven multi-hour or multi-host claim.

| ID | Name | Release | Depends on | Decisions needed |
| :--- | :--- | :--- | :--- | :--- |
| M0 | Baseline & decisions | 2.2.x | — | D1–D12 + ED1–ED5 recorded |
| M1 | Boring core skeleton (offline) | 2.6 | M0 | D2, D8 |
| M2 | Claude Code adapter + first live run | 2.7 | M1 | D10 |
| M3 | Pause/resume + long-run checkpoints | 2.8 | M2 | D5 |
| M4 | Skills profile + `cf init` + enforcement + role implementations | 2.9 | M3 | D3, D4, D11 |
| M5 | Hardening & 3.0.0 release | 3.0.0 | M4 | D9 |
| M6 | Codex adapter | 3.1 | M5 | D7 |
| M7 | Sequential slices for large changes | 3.2 | M5 | — |
| M8 | Benchmarked extensions (parallel, compression, model split) | experiments | M7 | D6 |

---

## M0 — Baseline & decisions
**Timebox:** M0 establishes a reliable baseline; it is **not** a corrective-audit phase. Only the listed fixes are in scope. Any other 2.x issue found goes to `reports/3.0/open-issues.md` and is not fixed in M0 unless it blocks CI. Target: one short session.

**Tasks**
1. Owner answers D1–D12 and confirms ED1–ED5 (OD-1, OD-2 already decided) (`07-risks-and-decisions.md`), recorded in `docs/decisions/ADR-002-councilflow-3.0.md`.
2. Replace bare `python` in tests with `sys.executable` (`tests/test_flow_integrity.py` and any other hits from `grep -rn '"python ' tests`).
3. Make the release-zip test tolerant of zlib differences or pin the compressor settings (currently fails on Linux/Py3.13).
4. Make the ADHD capability tests skip (not fail) when the capability isn't installed, or provide a fixture.
5. Add `ubuntu-latest` and `macos-latest` to the offline test job (packaging job may stay Windows).
6. Tag `v2-final` on the commit that will remain the 2.x reference.

**Acceptance:** `python3 -m unittest discover -s tests` → 0 failures on Linux, macOS and Windows CI; tag exists; ADR-002 committed.
**Test:** CI matrix green.
**Prevents:** building 3.0 on a moving, platform-dependent baseline.

## M1 — Boring core skeleton (offline)
**Tasks**
1. Create `councilflow/` per `05-spec.md §1`; port the verified essentials of `cfcore/cfgates/cfexec/cfevidence` — not the 2.x edge-case surface. Port the 2.x **start snapshot** (`cfexec.start_snapshot`, `store_start_files`, `scope_changes`) in trimmed form: keep the property (pre-existing work is never attributed to the Worker), drop case-alias handling.
1b. Run lock + ledger hash chain + **write-ahead commit protocol with recovery** (`05-spec.md §5, §5a`), and the crash-injection test harness (`CF_CRASH_AT`).
1c. Index-entry and HEAD/current-branch snapshot; `index_changed` / `head_moved`.
2. Implement verbs `start, packet, save-json, check, dispatch, next, retry, end, status` and the run directory.
3. Write 4 neutral templates (Lead `SKILL.md`, planner, worker, verifier) and the `cf-criteria-discipline` built-in skill.
4. Port the 2.x red-team cases as v3 tests: re-rolled PASS after FAIL, edited criteria, stale verdict, out-of-scope write, completion without verdict, attempt limit. Add: pre-existing dirty/staged/untracked files not attributed to the Worker; Worker edit to an already-dirty file detected; verdict missing / duplicating / inventing a meaningfulness entry refused; PASS with a meaningless command refused; hand-edited `run.json` detected.
5. Every gate carries a `# Prevents: …` comment matching `02-architecture.md §5`.

**Acceptance:** full offline lifecycle (start → packet → report → check → dispatch → PASS → end verified) and FAIL → retry → PASS both succeed with an **empty skill profile**; `05-spec.md §4` invariants 1–6, 10, 11b, 12, 12b, 13 and 14 have passing tests, including a stage-only mutation and every crash-injection point; zero imports from `plugins/`.
**Test:** `python3 -m unittest discover -s src/tests -v` on the CI matrix.
**Prevents:** reintroducing host or skill complexity before the skeleton is solid.

## M2 — Claude Code adapter + first live run
**Tasks**
1. `adapters/base.py` + `adapters/claude_code.py` (`detect, capabilities, install, uninstall, doctor`) and the `cf` shim.
2. Lead `SKILL.md` drives `cf` and dispatches `cf-planner/worker/verifier` agents with per-role `model:` from profile.
3. On a throwaway repo: one trivial task to `verified`; one deliberate FAIL → retry → `verified` (or correct escalation).
4. Sanitized records in `reports/3.0/m2-live/`.

**Acceptance:** a real `claude` session ends `verified` on the new core; only the Lead addressed the Owner; artifacts match spec; M1 tests still green.
**Test:** adapter unit tests with a fake home dir; the two live runs.
**Prevents:** claiming a host path that cannot actually complete a task.

## M3 — Pause/resume + long-run checkpoints
**Tasks**
1. `PAUSED` state, `cf pause`, `cf resume` (all flags in `05-spec.md §2`), `cf preflight` (< 2 s; profile + host only).
1b. Recovery contract from `02-architecture.md §4`: not-started / completed / interrupted attempts, `--reset`, `--extra-attempt`, `--override`, side-effect declarations.
2. `checkpoint.md` on every transition; `cf next` pointer-only cap.
3. Lead template: on `tool_unavailable` → pause → tell Owner once → wait → resume.
4. Scripted test: attempt 1 FAIL → simulated tool failure → pause → kill the process → `cf resume --decision retry` in a fresh process → attempt 2 → `verified`.
5. Live: one run where an MCP is stopped mid-run, the Owner picks retry, the run completes.

**Acceptance:** invariants 7, 7b, 8, 9, 11 and 11d pass; an interrupted Worker with 3 half-edited files resumes into a fresh Worker that receives `partial_state`, and `--reset` restores exactly the start content; resume never re-runs a finished attempt; a fresh Lead session continues from `checkpoint.md` alone.
**Test:** `python3 -m unittest src/tests/test_pause_resume.py -v`; one live pause/resume record.
**Prevents:** losing an hour of work to a broken tool; context-rot dead ends.

## M4 — Skills profile, installer, enforcement
**Tasks**
1. `skills.py`: profile load/merge, sidecar parsing, conditional resolution, overlap/conflict detection.
2. `cf init` interactive + `--non-interactive`; `cf doctor`; `cf skills list/explain`.
3. `cf start` snapshot; `cf packet` binding; `skills_read` and evidence-key checks; Verifier receives `required_skills`.
4. Optional "2.x-like" recommended profile built from the old 21 capabilities.
4a. `FINALIZE` stage + `cf finalize` with Lead skills (OD-1): re-index, report-only architecture review, backlog; test that any code change during finalize is rejected and the run stays `VERIFIED`.
4b. Role implementations (`03-skills-and-installer.md §4b`), as finally decided in D11: `implements`, `contract` range check, `trust` labels; one example alternative Worker (e.g. TDD Worker) outside core.
5. One external example pack outside the core (e.g. a tiny TDD pack with a sidecar).
6. Live: one run with Owner-chosen skills (e.g. Owner's own karpathy-guidelines + ponytail-ultra on the Worker); one run that pauses on a deliberately missing required tool.

**Acceptance:** fresh install → interview → profile → run delivers skills with no manual naming; overlap and conflict reported; missing required tool pauses (not ends); core contains no category agent files; an alternative Worker implementation runs through the same gates and cannot produce an accepted verdict; product text says "delivered/acknowledged", never "applied", unless evidence was checked.
**Test:** `src/tests/test_skills.py`, `test_installer.py`, `test_adapters.py`; two live records.
**Prevents:** forgotten skills; copy-paste between chats; contradictory skill sets; skills baked into core.

## M5 — Hardening & 3.0.0
**Tasks**
1. Opt-in `mutation_probe` (port into `mutation.py`) and opt-in `strict_pins`, independently switchable; `strict` preset turns both on.
1b. Repo reorganization to the OD-2 layout in one moves-only commit after `v2-final` (`CLAUDE.md` → `.claude/CLAUDE.md`, frozen records moved byte-identical), then path fixes; `cf trash/empty-bin/tidy`; release zip published per D12.
2. Docs: README, `docs/councilflow-3.0.md` contract, support matrix, migration guide (= `08-migration.md`), release notes.
3. Packaging: Claude Code plugin zip v3.0.0 + checksums; `pipx`-free install path (`cf init` from a cloned repo or zip).
4. Decide 2.x side-by-side vs superseded (both invocations documented).
5. Fresh clone → install → interview → trivial verified run, on Windows and one POSIX OS.

**Acceptance:** all v3 tests green on the matrix; release builds reproducibly; no host or long-run claim beyond recorded evidence.
**Prevents:** shipping without pause/resume, docs drift, accidental support claims.

## M6 — Codex adapter (3.1)
Spike first (re-check Codex docs at that date), then `adapters/codex.py` → `~/.agents/skills/councilflow/` + `.codex/agents/cf-*.toml`. Acceptance: one live `verified` run on Codex, limits documented, listed as supported only after that. Then Cursor, Gemini CLI, OpenCode one at a time with the same bar.

## M7 — Sequential slices (3.2)
Planner may emit `slices.json` (`[{slice_id, goal, writes, depends_on}]`) for tasks touching > 5 files or > ~150 lines. Slices run one after another through Worker → check → Verifier, checkpoint between slices, then a final integration check + verdict. Acceptance: a 3-slice task completes with per-slice scope isolation; a 1–2 h live run in a throwaway repo recorded.

## M8 — Benchmarked extensions
Each only behind a flag and only adopted as a default if paired runs in `experiments/` show a CPAT (`cost / P_accept`) improvement:
- `--parallel` slices with disjoint `writes` (static overlap refusal before dispatch) — the Owner's adaptive Worker Fleet idea;
- cheap-model Worker for low-risk slices, strong model for high-risk (raise-only via `routes.json`);
- Headroom (or other) `context` plugin for the Lead in a ≥ 90 min run;
- optional dashboard reading `.councilflow/lib/runs/` read-only.
