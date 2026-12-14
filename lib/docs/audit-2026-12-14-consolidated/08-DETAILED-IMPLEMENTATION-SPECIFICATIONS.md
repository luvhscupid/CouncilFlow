# 08 — Detailed Implementation Specifications

Base commit: `744e8b7ad14d0bb04e92fc571d52a9ef61f04e4a`. Every MUST FIX and SHOULD FIX finding in `03` has a task here;
COULD FIX tasks are included too. Line numbers are from the base commit — re-locate by function name if they moved.

**Rules for every task**

1. Write the regression test first, run it, confirm it **fails** on unchanged code. Then implement.
2. Tests go in the named `src/tests/test_*.py` file and use the existing `RepoCase` / `SkillCase` fixtures
   (`src/tests/helpers.py`, `src/tests/test_skills.py`). The reproductions in `evidence/test_repro.py` show working
   setups for every case — copy the setup, invert the assertion.
3. After each task: `python -m unittest discover -s src/tests` must be fully green.
4. Do not weaken or remove an existing gate, test, or `# Prevents:` comment. Do not change artifact schemas unless the
   task says so. Do not touch `lib/archive/`, Gate 3 charter files, or `lib/docs/research/`.
5. Every new refusal raises `Refused` (exit 1) or `Paused` via the existing helpers, never a bare exception.
6. Add a `# Prevents: ...` comment above each new check, matching the codebase convention.

---

## TASK-01 — Gate required Verifier skills (CF-C01) · MUST FIX

**Files:** `src/councilflow/gates.py` (`evidence_problems`), `src/tests/test_skills.py`.

**Current:** `evidence_problems()` loops `packet.get("required_skills", [])` only (two places: evidence keys at
`:195`, assessment list `want` at `:209`).

**Change:**
1. At the top of `evidence_problems()` build
   `bound = _dedupe(packet.get("required_skills", []) + packet.get("verifier_skills", []))` where `_dedupe` keeps one entry
   per `id`, with `required = any(required of duplicates)` and the union of `evidence_keys` (order-preserving).
2. Use `bound` in both loops instead of `packet.get("required_skills", [])`.
3. Do **not** change `acknowledged()`: Worker `skills_read` acknowledges Worker skills only. The Verifier's equivalent is
   the `skill_assessments` check under `skill_verification: verifier`.

**Edge cases:** same skill bound to both roles (dedupe); waived via override (`_waived(run)` still skips);
`verifier_skills` key absent in packets from older runs (default `[]`); optional Verifier skill missing evidence → gap,
not error.

**Tests:**
- `test_verifier_required_evidence_key_blocks_verified`: required Verifier skill with `evidence_keys: ["screenshot_path"]`;
  verdict without it → `cf end --outcome verified` refused, error contains `screenshot_path`. With
  `evidence: {"screenshot_path": "<existing file>"}` in the verdict → verified.
- `test_verifier_skill_needs_assessment`: `--skill-verification verifier`, required Verifier skill, no
  `skill_assessments` entry for it → refused containing `skill_assessments`.
- `test_optional_verifier_skill_only_gaps`: optional Verifier skill with missing evidence → verified, gap recorded.

**Acceptance:** three new tests pass; `R_G001` from `evidence/test_repro.py` would now fail (defect gone); full suite green.

---

## TASK-02 — `rel_path()` refuses paths that name no file (CF-C06, part of CF-C02) · SHOULD FIX (prerequisite of TASK-03)

**Files:** `src/councilflow/artifacts.py` (`rel_path`, packet validator), `src/tests/test_invariants.py`.

**Change:**
1. In `rel_path()` after the segment strip (`q = "/".join(...)`, `:43`), add
   `_need(q != "", f"path {p!r} must name a file inside the repository")`.
2. In the packet validator (`:69-70`), refuse any `writes` entry that ends with `/` **before** normalization, or that is an
   existing directory at packet time: `"packet: writes lists files, not directories: {w!r}"`. Directories are not
   expanded (Owner decision recorded in `03` CF-C06; do not implement expansion).

**Edge cases:** `"./"`, `"./."`, `"a/./b.py"` (valid → `a/b.py`), backslashes on Windows, a write naming a file that
does not exist yet (allowed — new file), a write naming an existing directory without trailing slash (refused).

**Tests:** `cf packet` with `writes` of `["."]`, `["./"]`, `["pkg/"]`, `["pkg"]` (existing dir) → exit 1;
`["new/file.py"]` (non-existent) → accepted.

**Acceptance:** tests pass; no existing test changes.

---

## TASK-03 — Evidence existence means an existing **file** (CF-C02) · MUST FIX · depends on TASK-02

**Files:** `src/councilflow/gates.py` (`_ref_exists`, `:86-100`), `src/tests/test_skills.py`, `src/tests/test_invariants.py`.

**Change:** in `_ref_exists`, replace the final fallback `(root / artifacts.rel_path(target)).exists()` with
`(root / artifacts.rel_path(target)).is_file()`. Keep the `except Refused: return False` so `"."` (now refused by
`rel_path`) returns `False`.

**Edge cases:** `#fragment` refs (`check-a1.json#AC1`) still resolve through `LOGICAL`; symlink to a file inside the
repo → `is_file()` follows it (acceptable; scope already covers symlinks); a ref to a directory → False.

**Tests:**
- `test_dot_or_directory_is_not_evidence`: required Worker skill `evidence_keys: ["red_test_path"]` with value `"."` and
  then `"src"` (an existing directory) → `cf end --outcome verified` refused with `does not exist`.
- Verdict whose meaningfulness `evidence_refs` is `["."]` → refused at `save-json --kind verdict` with
  `evidence_refs point at nothing`.

**Acceptance:** `R_IND001` scenario now refused; all existing evidence tests still pass.

---

## TASK-04 — Fingerprint symlinks by target (CF-C03) · MUST FIX

**Files:** `src/councilflow/state.py`, `src/councilflow/gates.py` (`tree_hashes`), `src/councilflow/snapshot.py`
(`repo_state`, `changes_since_start`), `src/tests/test_invariants.py`.

**Change:**
1. Add to `state.py`:
   ```python
   def path_fingerprint(p: Path) -> str | None:
       """Content identity for integrity checks: regular file -> sha of bytes; symlink -> 'link:' + sha of target text."""
       if p.is_symlink():
           return "link:" + sha(os.readlink(p).encode("utf-8", "surrogateescape"))
       return sha(p.read_bytes()) if p.is_file() else None
   ```
2. Use `path_fingerprint` (not `file_sha`) in `gates.tree_hashes`, in `snapshot.repo_state` for `"files"`, and in the
   `file_sha(root / f) != h` comparison of `changes_since_start`.
3. Keep `file_sha` unchanged for artifact hashing, ledger, pins and `start-files/` copies.

**Compatibility:** regular-file hashes are unchanged, so existing snapshots and runs stay valid; a run started before
the upgrade that contains a symlink will report that symlink as changed once (acceptable; note in release notes).

**Tests** (skip with `unittest.skipUnless(_can_symlink())` where `_can_symlink` tries `os.symlink` in a temp dir):
- Retarget a symlink in `writes` after `cf dispatch` → `save-json --kind verdict` refused with `files changed since`.
- Retarget after `cf check`, before dispatch → `cf dispatch` refused.
- Replace a symlink with a regular file of identical bytes as its target → detected.

**Acceptance:** tests pass on Linux/macOS; skipped (not failed) where symlinks are unavailable.

---

## TASK-05 — `strict_pins` covers conditional skills (CF-C04) · SHOULD FIX

**Files:** `src/councilflow/skills.py` (`snapshot`, `:409-410`), `src/tests/test_skills.py`.

**Change:** build pins from both unconditional and conditional skills:
```python
paths = [it["path"] for role in roles.values() for it in role if it.get("path")]
paths += [it["path"] for conds in snap["conditional"].values() for c in conds for it in c["skills"] if it.get("path")]
snap["pins"] = {p: file_sha(Path(p)) for p in sorted(set(paths))}
```
Pin every discovered conditional path at start (deterministic, no `run.json` mutation at packet time).

**Edge cases:** conditional that never fires — still pinned, so editing it mid-run blocks `verified` under strict pins
(intended: strict means the run's skill set is frozen); conditional whose file is missing (no `path`) — not pinned, and
the packet-time preflight pauses as today.

**Tests:** `strict_pins on` + Worker conditional fired by `web/App.tsx`: path appears in `pins`; editing its
`SKILL.md` after verdict → `cf end --outcome verified` refused containing `strict_pins`.

---

## TASK-06 — Packet preflight checks `requires.mcp` (CF-C05) · SHOULD FIX

**Files:** `src/councilflow/cli.py` (`cmd_packet`, `:414-417`), `src/tests/test_skills.py`.

**Change:** extend `fired["tools"]` with MCP entries, computing configured MCPs once and only if needed:
```python
fired_skills = [s for r in chosen for s in chosen[r] if s.get("fired_by")]
mcps = sk.configured_mcps(gates.root_of(d)) if any(s.get("requires", {}).get("mcp") for s in fired_skills) else set()
tools = [{"id": c, "kind": "tool", "required": s["required"]} for s in fired_skills for c in s.get("requires", {}).get("cli", [])]
tools += [{"id": m, "kind": "mcp", "required": s["required"], "configured": sk.mcp_present(m, mcps)}
          for s in fired_skills for m in s.get("requires", {}).get("mcp", [])]
```
`preflight_findings` already treats non-tool kinds via `configured`.

**Tests:** required conditional skill with `requires.mcp: ["nonexistent_mcp_xyz"]` → `cf packet` exits 3, pause
`state_before == "PLANNING"`, no `PACKET-1.json`; after `resume --decision skip --override` the packet is accepted and
the override has `kind: "mcp"` (needs TASK-12). Optional variant → packet accepted, gap recorded.

---

## TASK-07 — Detect new sensitive files inside ignored directories (CF-C07) · SHOULD FIX

**Files:** `src/councilflow/snapshot.py` (`repo_state`, `changes_since_start`), `src/tests/test_invariants.py`.

**Change:**
1. In `repo_state`, add a second listing that does **not** use `--directory` but is limited to sensitive names:
   `git ls-files --others --ignored --exclude-standard -z -- ":(glob)**/.env*" ":(glob)**/*.pem" ":(glob)**/*.key" ":(glob)**/secrets*"`
   (verified on git 2.43: `**/` also matches root-level files, and files inside an ignored `build/` are listed
   individually). Build the patterns from `SENSITIVE` so the two lists cannot drift. Store as
   `"ignored_sensitive": sorted(names)`.
2. In `changes_since_start`, add `changed |= set(st["ignored_sensitive"]) - set(snap.get("ignored_sensitive", []))`.
   (`snap.get` keeps runs started before the upgrade working: for them every existing ignored sensitive file appears
   new once — document; or treat a missing key as "no baseline, skip" — **choose skip**, safer for in-flight runs.)
3. Keep the existing `--directory` listing and its check unchanged.

**Edge cases:** pathspec magic `:(glob)` must work on git ≥ 2.13 (CI uses current git); Windows path separators (git
returns `/`); a sensitive file in an ignored dir that existed at start → not reported; `node_modules/**/secrets.json`
created by `npm install` during the run → reported (intended: sensitive pattern; the Worker must declare it or the Owner
overrides). `CACHE_DIRS` filtering still applies.

**Tests:** pre-existing ignored `build/` → create `build/.env` → `scope_problems` contains `build/.env`; root `.env`
still caught; a pre-existing `build/.env` at start is not reported.

**Performance check:** on a repo with 50k files in an ignored `node_modules/`, `cf check` time increase < 1 s
(record in the PR description).

---

## TASK-08 — Layout-aware adapters (CF-C08) · SHOULD FIX

**Files:** `src/councilflow/adapters/base.py`, `adapters/claude_code.py`, `adapters/codex.py`, `src/councilflow/installer.py`
(`doctor`, `cmd_init`), `src/councilflow/cli.py` (`cmd_adapter`), `src/tests/test_adapters.py`, `src/tests/test_installer.py`.

**Change:**
1. `Adapter.layouts: tuple[str, ...] = ("user",)`; `ClaudeCode.layouts = ("user", "plugin")`.
2. `installer.doctor()`: skip adapters where `layout not in ad.layouts` (report them under `"skipped"` with reason).
3. `installer.cmd_init()`: before **any** write (including `skills-profile.json`), if an explicitly requested `--host`
   does not support `--layout`, raise `Refused(f"{host} does not support --layout {layout}")`; auto-detected hosts that do
   not support it are skipped and listed.
4. `cmd_adapter`: same explicit check before calling `adapter.install/uninstall/doctor`.

**Tests:** `cf doctor --layout plugin` → exit 0 or 2 with JSON, never an exception; `cf init --layout plugin --host codex
--non-interactive --yes ...` → exit 1 and **no** `.councilflow/skills-profile.json` created; `cf adapter install --host
codex --layout plugin` → exit 1 JSON.

---

## TASK-09 — JSON-only CLI on bad input (CF-C09) · SHOULD FIX

**Files:** `src/councilflow/cli.py` (`cmd_finalize`, `cmd_adapter`, `main`), `src/tests/test_installer.py`,
`src/tests/test_adapters.py`, `src/tests/test_lifecycle.py`.

**Change:**
1. `cmd_adapter`: `need(all("=" in m for m in a.model or []), "--model takes role=model, e.g. worker=sonnet")` before
   building the dict.
2. `cmd_finalize`: wrap both `read_text` calls: `except (OSError, UnicodeDecodeError) as e: raise Refused(f"cannot read
   --review {a.review}: {e}")` (same for `--backlog`).
3. `main()`: after the existing handlers, add a final `except (OSError, ValueError) as e` that prints
   `{"ok": false, "error": "unexpected: <type>: <msg>"}` and returns 2. **Do not** catch `SystemExit` or
   `KeyboardInterrupt`; do not catch inside state-changing commits (the crash hook raises `SystemExit`).

**Tests:** `--model worker` → exit 1 JSON; `finalize --review <missing>` → exit 1 JSON; output parses with `json.loads`.

---

## TASK-10 — Validate slice `writes` (CF-C10) · SHOULD FIX · depends on TASK-02

**Files:** `src/councilflow/gates.py` (`slices_plan`), `src/tests/test_slices.py`.

**Change:** in `slices_plan`, `writes = sorted({artifacts.rel_path(w) for w in s["writes"]})` (raises `Refused` on `..`,
absolute, `.councilflow`, empty); keep a `claimed: dict[path, slice_id]`; refuse
`f"slice {sid} and slice {claimed[w]} both write {w}"` on overlap. Store the normalized list.

**Tests:** `../outside` → refused; two slices sharing `calc.py` → refused; `./a.py` in slice and `a.py` in its packet →
accepted. Existing `test_slices.py` stays green.

---

## TASK-11 — `lead_answer`: implement or retract (CF-C11) · SHOULD FIX · **Owner decision required first**

The coding agent must **stop and ask the Owner** which option to implement.

- **Option A (implement):** add `cf note <run> --kind lead_answer --question <text> --answer <text> --source
  <task|criteria|packet|profile|ledger:<txn>>`; appends a ledger entry via the normal commit protocol (no state change);
  refuses unknown `--source`. Update `lead.SKILL.md` to require it. Tests: entry present and hash-chained; bad source refused.
- **Option B (retract):** edit `02-architecture.md:39` to say the boundary is a Lead instruction, not a `cf`-recorded
  event, and change `11-review-response.md:22` status from "Fixed" to "Prompt-level only". No code.

**Acceptance:** docs and code agree; `grep -rn lead_answer src lib/docs/councilflow-3.0` matches the chosen option.

---

## TASK-12 — Record the real kind of overridden items (CF-C12) · COULD FIX

**Files:** `src/councilflow/cli.py` (`paused`, `apply_preflight`, `cmd_resume`), `src/tests/test_pause_resume.py`.

**Change:** `paused(..., kind=None)` stores `pause["kind"]`; `apply_preflight` passes `required[0]["kind"]`;
`cmd_resume` uses `p.get("kind") or next((g["kind"] ...), "skill")`.

**Tests:** override of missing required CLI → `kind: "tool"`; of missing required MCP → `kind: "mcp"`; of missing skill → `"skill"`.

---

## TASK-13 — `cf trash` recovers and moves under the lock (CF-C13) · COULD FIX

**Files:** `src/councilflow/cli.py` (`cmd_trash`), `src/tests/test_bin.py`.

**Change:** inside `with run_lock(d):` call `recover(d)` (same helper `state_changing` uses) before `verify(d)`. Moving
the directory while holding its own lock is not possible on Windows (open handle on `.lock`), so: compute the
destination and status under the lock, release, then re-check that the run folder still has no `.lock` and the same
`run.json` sha before `_to_bin`; refuse with `EnvProblem` if it changed.

**Tests:** crash `cf end` at `after_prepare` (`CF_TEST=1 CF_CRASH_AT=after_prepare`), then `cf trash` → exit 0 and the run
is in `.councilflow/bin/`.

---

## TASK-14 — Exact MCP matching (CF-C14) · COULD FIX

**File:** `src/councilflow/skills.py:259-260`, `src/tests/test_skills.py`.

**Change:** `return any(mcp_id == n or mcp_id in re.split(r"[:@/]", n) for n in names)`.

**Tests:** `("git", {"git-helper"})` → False; `("git", {"plugin:x:git"})`, `("git", {"git@market"})` → True; existing MCP tests green.

---

## TASK-15 — Run numbering past 999 (CF-C15) · COULD FIX

**File:** `src/councilflow/cli.py:184-190`, `src/tests/test_lifecycle.py`.

**Change:**
```python
nums = [int(p.name.split("_", 1)[0]) for p in runs.iterdir() if p.is_dir() and p.name.split("_", 1)[0].isdigit()]
n = 1 + max(nums or [0])
```
and bound the retry loop (`for _ in range(1000)`, then `raise EnvProblem("could not allocate a run folder")`). Keep the
`{n:03d}` format (4+ digits print naturally).

**Tests:** seed `999_x`, `1000_x` → next is `1001_`; seed `1000_<now>_<slug>` → `cf start` returns within 5 s.

---

## TASK-16 — Documentation sync (CF-C16) · COULD FIX (do `lib/docs/AGENTS.md` first)

**Files:** `lib/docs/AGENTS.md`, `README.md`, `lib/docs/councilflow-3.0/02-architecture.md` (only if TASK-11 option B),
`03-skills-and-installer.md`, `04-host-portability.md`, `05-spec.md`.

1. `lib/docs/AGENTS.md`: replace its body with a pointer to the root contract, e.g. "This folder holds documentation.
   The project contract is `/.claude/CLAUDE.md`; the active product is 3.0 (`src/councilflow/`)." Keep no 2.x-as-active text.
2. README: replace the 2.x test command with `python3 -m unittest discover -s lib/archive/v2/tests -v` **only if** it runs
   from the root; otherwise say it is path-bound (as `lib/reports/3.0/open-issues.md` does). Fix the experiments path.
3. `05-spec.md`: mark `preflight.py` and `adapters/agentskills.py` as not built (or remove), and the POSIX PID sweep as
   not implemented.
4. `04-host-portability.md:56`: describe the actual shim (`sys.executable` only), or implement the fallback (separate task).
5. `03-skills-and-installer.md:76`: remove the frontmatter `councilflow:` block claim, or implement it (separate task).

**Acceptance:** every command in README runs from the repo root; `grep -n "only active product is the 2.x" -r lib/docs`
returns nothing.
