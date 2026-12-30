# 03 — Validated Findings

Validated against `main @ 744e8b7ad14d0bb04e92fc571d52a9ef61f04e4a` (package `3.1.0.dev0`), Linux, Python 3.13.18,
git on PATH. "Reproduced" means a test in `evidence/test_repro.py` was executed and the logged output in
`evidence/repro-run.log` shows the defective behaviour. Line numbers refer to that commit.

## Severity scale (used for every finding)

| Severity | Definition |
|---|---|
| Critical | A normal, unprivileged run path produces a false `VERIFIED` or destroys user data, with no special setup. |
| High | A documented gate or guarantee can be bypassed and a run reaches `VERIFIED` (or `PASSED`) that the spec says must be refused, in a configuration the product offers. |
| Medium | Wrong behaviour that weakens a security/scope boundary on a narrower path, breaks the one-JSON-object CLI contract, leaves a partial write, or causes a recoverable workflow failure. |
| Low | Audit-record inaccuracy, cosmetic or rare edge case with an easy workaround. |

**Priority score (0–100)** = `0.40·Impact + 0.30·Likelihood + 0.30·Trust`, each scored 0–100 by this validator.
Classification uses: CONFIRMED (reproduced here), PROBABLE (code read, not reproduced), POTENTIAL, UNVERIFIED,
FALSE POSITIVE, RESOLVED.

Recommendation buckets: **MUST FIX** (High), **SHOULD FIX** (Medium), **COULD FIX** (Low).

---

## CF-C01 — Required Verifier skills are never gated

| | |
|---|---|
| Original IDs | Gemini CF-AUDIT-001 |
| Classification | **CONFIRMED** (test `R_G001_VerifierSkillsNotEnforced`) |
| Severity / Confidence / Priority | High / High / **88** |
| Bucket | MUST FIX |

**Files:** `src/councilflow/gates.py:184-188` (`acknowledged`), `:191-215` (`evidence_problems`);
`src/councilflow/cli.py:433` (packet binds `verifier_skills`), `:539` (dispatch forwards them).

**Evidence:** With a required Verifier skill declaring `evidence_keys: ["screenshot_path"]` and
`--skill-verification verifier`, a verdict with no `screenshot_path` and no `skill_assessments` was saved and
`cf end --outcome verified` exited 0.

**Root cause:** `evidence_problems()` iterates only `packet["required_skills"]` (Worker skills) for both the
evidence-key loop and the `skill_verification == "verifier"` assessment loop. `packet["verifier_skills"]` was added
without extending the gate.

**Consequence:** Any Verifier-role skill (the installer assigns `browser-verification` to the Verifier for frontend
work, `installer.py:19`) is delivered but never enforced. A run can be VERIFIED with zero Verifier skill evidence.

**Remediation:** see `08` TASK-01. **Regression:** `test_verifier_required_evidence_key_blocks_verified`,
`test_verifier_skill_needs_assessment`.

**Challenge to Gemini:** Gemini proposes also validating assessments in `gates.verdict()`. That would change when the
refusal happens (save-json instead of end). Not necessary for correctness; keep the gate in `evidence_problems()` so the
existing end-time contract is preserved. The Verifier's own evidence comes from the verdict only, so for Verifier skills
evidence keys must be looked up in `v["evidence"]` (the merged `have` dict already covers this).

---

## CF-C02 — Any directory (including `.`) satisfies a file-evidence requirement  *(new — missed by all auditors)*

| | |
|---|---|
| Original IDs | none (independent); shares a root cause with Gemini CF-AUDIT-007 |
| Classification | **CONFIRMED** (test `R_IND001_DotSatisfiesEvidence`) |
| Severity / Confidence / Priority | High / High / **84** |
| Bucket | MUST FIX |

**Files:** `src/councilflow/gates.py:86-100` (`_ref_exists`), used by `evidence_problems()` (`:203`) and by the
meaningfulness check in `verdict()`; `src/councilflow/artifacts.py:38-46` (`rel_path`).

**Evidence:** Report with `evidence: {"red_test_path": "."}` for a required Worker skill, and a verdict whose every
`command_meaningfulness[].evidence_refs` is `["."]`: verdict accepted, `cf end --outcome verified` → `VERIFIED`.

**Root cause:** two defects combine. (1) `rel_path(".")` returns `""` instead of refusing. (2) `_ref_exists` falls back to
`(root / rel_path(target)).exists()`, and `.exists()` is true for directories, so `root / ""` (the repository root) or
any directory such as `src` passes.

**Consequence:** The "evidence file must exist" guarantee for `*_path` / `*_file` evidence keys and for evidence refs is
satisfied by naming any directory. This is exactly the self-reported-evidence shortcut the gate is meant to stop.

**Remediation:** `08` TASK-02 (`rel_path` refuses empty) + TASK-03 (`_ref_exists` requires `is_file()`).

---

## CF-C03 — Retargeting a symlink inside `writes` after dispatch is not detected

| | |
|---|---|
| Original IDs | Gemini CF-AUDIT-002 |
| Classification | **CONFIRMED** for post-dispatch retarget (test `R_G002_SymlinkRetarget`); the broader claim that `changes_since_start()` misses symlinks is **partly wrong** (see below) |
| Severity / Confidence / Priority | High / High / **76** |
| Bucket | MUST FIX |

**Files:** `src/councilflow/state.py:39-40` (`file_sha`), `src/councilflow/gates.py:69-79` (`tree_hashes`,
`unchanged_since`), `src/councilflow/snapshot.py:61-70`, `:109-121`.

**Evidence:** tracked `link.txt -> t1.txt`, declared in `writes`; after `cf dispatch`, retargeted to `t2.txt`; the
verdict was accepted and `cf end --outcome verified` succeeded.

**Root cause:** `file_sha()` returns `None` for every symlink, so its recorded and current hashes are both `None`.

**Correction to Gemini:** a *new* symlink created outside `writes` **is** caught by the scope gate (test
`R_G002b`: `scope_problems: ["changed outside the declared writes: sneaky.py"]`), because git reports it as untracked.
The real exposure is the post-dispatch / post-check integrity comparison and symlinks that were already dirty at start.

**Remediation:** `08` TASK-04. Windows: guard tests with a symlink-capability check.

---

## CF-C04 — `strict_pins` does not pin conditional skills

| | |
|---|---|
| Original IDs | Gemini CF-AUDIT-004 |
| Classification | **CONFIRMED** (test `R_G004_StrictPinsSkipConditional`) |
| Severity / Confidence / Priority | Medium (Gemini: High) / High / **66** |
| Bucket | SHOULD FIX |

**Files:** `src/councilflow/skills.py:409-410`; `src/councilflow/gates.py:218-223` (`pin_problems`).

**Evidence:** `strict_pins: on`, Worker conditional skill `fe` fired by `web/App.tsx`; `pins` lacked its path; editing
its `SKILL.md` after the verdict did not block `cf end --outcome verified`.

**Severity rationale:** downgraded from High. `strict_pins` is an opt-in hardening against skill-file drift; the bypass
requires a skill file to change mid-run. It is a broken promise of an opt-in feature, not a bypass of the core
verification chain.

**Remediation:** `08` TASK-05.

---

## CF-C05 — `cf packet` preflight ignores `requires.mcp` of newly fired conditional skills

| | |
|---|---|
| Original IDs | Gemini CF-AUDIT-003 |
| Classification | **CONFIRMED** (test `R_G003_PacketIgnoresMcp`) |
| Severity / Confidence / Priority | Medium (Gemini: High) / High / **62** |
| Bucket | SHOULD FIX |

**Files:** `src/councilflow/cli.py:414-417`; the start-time equivalent is `src/councilflow/skills.py:384-386`.

**Evidence:** conditional required skill with `requires.mcp: ["nonexistent_mcp_xyz"]`: `cf start` exits 0 (the
conditional is not active yet), `cf packet` with `writes: ["web/App.tsx"]` exits 0 instead of pausing (exit 3).

**Severity rationale:** downgraded from High. The outcome is a Worker dispatched without a tool it needs; it fails or
the Verifier fails it. It does not produce a false VERIFIED. It violates "pause, don't die".

**Remediation:** `08` TASK-06.

---

## CF-C06 — `rel_path()` accepts paths that name no file (`.`, `./`, directories)

| | |
|---|---|
| Original IDs | Gemini CF-AUDIT-007; DeepSeek CF-AUDIT-001 (re-scoped) |
| Classification | **CONFIRMED** (tests `R_G007_DotWrites`, `R_DS001_DirectoryWrites`) |
| Severity / Confidence / Priority | Medium / High / **60** |
| Bucket | SHOULD FIX |

**Files:** `src/councilflow/artifacts.py:38-46` (`rel_path`), `:69-70` (packet `writes`).

**Evidence:** `writes: ["."]` stored as `writes: [""]`. `writes: ["calc.py", "pkg/"]` accepted, then editing
`pkg/m.py` produced `scope_problems: ["changed outside the declared writes: pkg/m.py"]`.

**Contradiction resolved:** DeepSeek calls directory writes a High "false scope violation" bug and proposes
expanding directories. Gemini only flags `"."`. The spec example (`05-spec.md:100`), the Planner template ("names the
smallest set of `writes`") and the Worker template ("Change only the paths in its `writes`") all treat `writes` as
**file paths**. Exact-match scope is intended. The defect is that the schema silently accepts directory entries and the
empty path, so the Lead gets a late, confusing refusal at `cf end` instead of an early, clear one at `cf packet`.
**Decision: reject, do not expand** (expansion would widen scope and needs an Owner decision). Severity Medium.

**Remediation:** `08` TASK-02 (shared with CF-C02).

---

## CF-C07 — A new sensitive file inside a pre-existing ignored directory escapes the scope gate

| | |
|---|---|
| Original IDs | Gemini CF-AUDIT-006 |
| Classification | **CONFIRMED** (test `R_G006_IgnoredDirSensitive`; control test shows root `.env` *is* caught) |
| Severity / Confidence / Priority | Medium / High / **64** |
| Bucket | SHOULD FIX |

**Files:** `src/councilflow/snapshot.py:18` (`SENSITIVE`), `:69` (`--directory`), `:119-120`.

**Root cause:** `git ls-files --others --ignored --exclude-standard --directory` collapses an ignored directory to one
entry (`build/`). New files inside it never change the ignored set.

**Challenge to Gemini's fix:** Gemini lists several half-specified options. The spec chosen in `08` TASK-07 is a second
git call **without** `--directory`, restricted by pathspec to the sensitive patterns at any depth, so cost stays bounded
on large `node_modules/`. Its output is compared by name between start and now.

---

## CF-C08 — `cf doctor --layout plugin` and `cf init --layout plugin` crash on the Codex adapter

| | |
|---|---|
| Original IDs | Gemini CF-AUDIT-005 |
| Classification | **CONFIRMED** (test `R_G005_DoctorPluginLayout`; manual `cf init --layout plugin --host codex` run) |
| Severity / Confidence / Priority | Medium / High / **58** |
| Bucket | SHOULD FIX |

**Files:** `src/councilflow/adapters/codex.py:41-43`, `adapters/base.py:79-80`, `installer.py:145-173` (`doctor`),
`installer.py:95` (`cmd_init`).

**Evidence:** `cf doctor --layout plugin` raises raw `ValueError`. `cf init --layout plugin --host codex
--non-interactive --yes ...` raises `ValueError` **after** writing `.councilflow/skills-profile.json` (partial write —
an addition to Gemini's finding).

**Remediation:** `08` TASK-08.

---

## CF-C09 — `cf finalize` and `cf adapter` raise raw exceptions instead of JSON

| | |
|---|---|
| Original IDs | Gemini CF-AUDIT-010 |
| Classification | **CONFIRMED** (test `R_G010_UnhandledExceptions`: `ValueError` for `--model worker`, `FileNotFoundError` for a missing `--review` file) |
| Severity / Confidence / Priority | Medium / High / **55** |
| Bucket | SHOULD FIX |

**Files:** `src/councilflow/cli.py:634`, `:642` (`cmd_finalize`), `:766` (`cmd_adapter`), `:926+` (`main`).

**Remediation:** `08` TASK-09. Add a last-resort guard in `main()` too, so any future unguarded `OSError` still yields
`{"ok": false, ...}`.

---

## CF-C10 — Slice `writes` are not normalized and may overlap

| | |
|---|---|
| Original IDs | Gemini CF-AUDIT-011 |
| Classification | **CONFIRMED** (test `R_G011_Slices`: `["calc.py", "../outside"]` + overlapping `calc.py` accepted) |
| Severity / Confidence / Priority | Medium / High / **52** |
| Bucket | SHOULD FIX |

**Files:** `src/councilflow/gates.py:247-262` (`slices_plan`), `:285` (`slice_writes`); `src/councilflow/artifacts.py:131-133`.

**Consequence:** the Planner template says "Do not give two slices the same file", but `cf` does not check it; a later
slice touching an earlier slice's frozen file is refused mid-run instead of at plan time. Un-normalized entries like
`./a.py` can also make a packet's (normalized) writes appear to fall outside its slice.

**Remediation:** `08` TASK-10.

---

## CF-C11 — `lead_answer` logging is recorded as "Fixed" but is not implemented  *(new emphasis)*

| | |
|---|---|
| Original IDs | Gemini CF-AUDIT-013 (one bullet); elevated here |
| Classification | **CONFIRMED** by search: no `lead_answer` in `src/`; `02-architecture.md:39` requires it; `11-review-response.md:22` marks it **Fixed** |
| Severity / Confidence / Priority | Medium / High / **50** |
| Bucket | SHOULD FIX (Owner decision required) |

**Why separated from doc drift:** a review response claims a safeguard (Lead may answer for the Owner only from
recorded sources, each answer logged) is in place. Nothing records it. This is a claimed control, not a stale path.
**Owner decision:** implement a `cf note --kind lead_answer` ledger event, or amend the docs to say the boundary is a
prompt-level rule only. `08` TASK-11 specifies both options; the coding agent must not choose.

---

## CF-C12 — Overrides of required tools/MCPs are recorded as `kind: "skill"`

| | |
|---|---|
| Original IDs | Gemini CF-AUDIT-009 |
| Classification | **CONFIRMED** (test `R_G009_OverrideKind`) |
| Severity / Confidence / Priority | Low (Gemini: Medium) / High / **40** |
| Bucket | COULD FIX |

**Files:** `src/councilflow/cli.py:255-262` (`paused`), `:263` (`apply_preflight`), `:337` (`cmd_resume`).
Audit-record accuracy only; no gate depends on `kind`. Remediation: `08` TASK-12.

---

## CF-C13 — `cf trash` skips crash recovery

| | |
|---|---|
| Original IDs | Gemini CF-AUDIT-008 |
| Classification | **CONFIRMED** for crash points `after_prepare`, `rename:1`, `commit_torn` of `cf end` (test `R_G008_TrashSkipsRecover`); `cf next` then `cf trash` succeeds |
| Severity / Confidence / Priority | Low (Gemini: Medium) / High / **38** |
| Bucket | COULD FIX |

**Correction to Gemini:** the `.lock` file is not moved into `bin/` — `run_lock` deletes it on exit, before
`_to_bin`. The real secondary issue is a small race window: the lock is released before the move, so another verb can
start on the run while it is being moved. Remediation (`08` TASK-13) moves the `_to_bin` call inside the lock and calls
`recover(d)` first.

---

## CF-C14 — `mcp_present()` prefix match reports unconfigured MCPs as present

| | |
|---|---|
| Original IDs | Gemini CF-AUDIT-012 |
| Classification | **CONFIRMED** (`mcp_present("git", {"git-helper"})` is `True`) |
| Severity / Confidence / Priority | Low / High / **35** |
| Bucket | COULD FIX |

**File:** `src/councilflow/skills.py:259-260`. Remediation: `08` TASK-14. Check first whether any real plugin MCP
naming uses a bare prefix (e.g. `name@marketplace`); keep `@` and `:` delimited matches.

---

## CF-C15 — Run numbering breaks at 1000 and can spin forever

| | |
|---|---|
| Original IDs | Gemini CF-AUDIT-014 |
| Classification | **CONFIRMED**, worse than reported |
| Severity / Confidence / Priority | Low / High / **34** |
| Bucket | COULD FIX |

**File:** `src/councilflow/cli.py:184-190`.

**Evidence:** with `999_*` present, the next run is `1000_*`, and the one after is `1000_*` again. With
`1000_<current minute>_<same slug>` present, `cf start` **never returns** (killed by a 15 s timeout, exit 124): the glob
`[0-9][0-9][0-9]_*` never sees `1000_…`, `n` stays 1000, and the `mkdir` retry loop retries the same name forever.
Gemini said only "collides". Remediation: `08` TASK-15.

---

## CF-C16 — Documentation drift

| | |
|---|---|
| Original IDs | Gemini CF-AUDIT-013 (remaining bullets) |
| Classification | **CONFIRMED** (spot-checked each) |
| Severity / Confidence / Priority | Low / High / **30** |
| Bucket | COULD FIX |

Checked items: README `python3 -m unittest discover -s tests` (no root `tests/`) and
`experiments/multi-agent-evolution` (now `lib/experiments/...`); `05-spec.md:20,22` list `preflight.py` and
`adapters/agentskills.py` (absent); `04-host-portability.md:56` promises a `python3 → python → py -3` fallback
(the shim uses `sys.executable` only); `03-skills-and-installer.md:76` documents a `councilflow:` frontmatter block
(only `councilflow.json` is read). Remediation: `08` TASK-16.

**Added by this validator (missed by all auditors):** `lib/docs/AGENTS.md` is an agent-instruction file that says
"The only active product is the 2.x Claude Code plugin" and points at `docs/councilflow-2.0.md` and `plugins/councilflow/`
(pre-OD-2 paths). The root `.claude/CLAUDE.md` says 3.0 is active. Coding agents that load the nearest `AGENTS.md` when
working under `lib/docs/` (including on this audit package) receive the wrong product contract. This is the
highest-impact drift item; fix it first within TASK-16.

---

## Non-defects kept as capabilities / hardening (not MUST/SHOULD FIX)

| ID | Original | Status | Why it is not a defect |
|---|---|---|---|
| CF-H01 | DeepSeek CF-AUDIT-002 | Accurate description, design choice | Mutation probe is opt-in; `strict` preset enables it (`cli.py:100`). The Verifier's `would_fail_without_change` is trusted by design. Improvement: warn at `cf start` when command criteria exist and the probe is off. |
| CF-H02 | DeepSeek CF-AUDIT-004 | Accurate description, design choice | Evidence refs are existence-checked only. Content relevance needs a schema design (Owner decision). The *existence* check itself is broken — that part is CF-C02. |
| CF-H03 | DeepSeek CF-AUDIT-003 | POTENTIAL, see `10` | Case-alias handling was dropped (`snapshot.py:1`). Not testable on Linux; most plausible effect is fail-closed false refusals, not false PASS. |
