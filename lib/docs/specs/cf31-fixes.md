# CF31 fixes — executable spec (3.1 fix spec on current code, branch cf31-fixes @ e1361b7)

All items are `core` (no `added`/`optional`). Classes: 001, 002, 005, 006 `guarded` (never weaken a protection); 003, 004, 007 `build`.

Worker rules:
- Do not edit `lib/docs/councilflow-3.0/05-spec.md` (frozen; the 3.1 addendum is 14-think-exec-read.md).
- Stdlib only. No new dependency. Never edit, skip, or delete an existing test; new tests go in new files.
- Do not commit. Run `git diff --check` at the end.
- Read `lib/docs/councilflow-3.0.md` before editing `cf` code.
- New test methods must have **no docstrings** (use `#` comments): the criteria scripts match `-v` lines `name (...) ... ok`, which a docstring breaks.
- Tests import `from helpers import ...` (src/tests is the discover root). Run one with `python -m unittest discover -s src/tests -p test_x.py`.
- Any test needing a symlink: `os.symlink` in try/except (OSError, NotImplementedError) → `self.skipTest("symlinks unavailable")`. That is the only allowed skip.
- Final: run the full suite once (`python -m unittest discover -s src/tests`, ~280 s, baseline 186 pass) and record the result.

## Status table (Worker fills in final report)

| ID | Planner reading of the code | Final status (FIXED / NOT REPRODUCED / BLOCKED) | Evidence |
|---|---|---|---|
| CF31-001 | Reproduced by reading: `spec.py:189-191` runs `run_criteria` then hashes `writes`; nothing compares the tree. | | |
| CF31-002 | Reproduced: `adapt.py:120` regex accepts `..` and `.`; `adapt.py:121` joins it to the library dir; writes at 130-132. | | |
| CF31-003 | Reproduced: `cli.py:722-729` commits CLOSED, then appends backlog.md outside the transaction; a crash leaves proposals only in the run folder and nothing ever re-delivers them. | | |
| CF31-004 | Reproduced: `execcmd.py:63` `proc.communicate()` buffers all output; the tail is cut only afterwards (`execcmd.py:99`). (Fix spec's `execmd.py` = `execcmd.py`.) | | |
| CF31-005 | Review path reproduced: `spec.py:215-216` set equality. Run-mode gate already correct: `gates.py:120-122` compares `sorted(got) == sorted(ids)` — no change there, guard test only. | | |
| CF31-006 | Wording only; traced below. | | |
| CF31-007 | Doc contradiction at `14-think-exec-read.md:159`; traced below. | | |

## Decisions already made (do not reopen)

1. **001 reuses `snapshot.py`.** `snapshot.take(root)` + `changes_since_start(root, snap)` + `index_head_problems(root, snap)` already cover tracked / staged / untracked / deleted / HEAD changes, excluding `.councilflow/` and cache dirs (`__pycache__`, `.pytest_cache`, ...). One gap: `state.file_sha` returns `None` for any symlink, so a symlink retarget is invisible once the link is in the baseline. Fix with one helper in `snapshot.py`; do not change `state.file_sha`. Do not use `mutation.py`/`recovery.py` (they reset/restore; review must never clean up).
2. **001 per-criterion re-baselining:** baseline before the first criterion; after each command criterion take a new snapshot, diff against the previous one, record mutations for that criterion id, and make the new snapshot the next baseline (so a later criterion touching the same file again is still caught). Criteria without a command are skipped as today.
3. **002 one authoritative function** in `adapt.py`; `adapt.add` is the only code that creates/adapts library skills (checked: the only `write_text` into the library). The skill id can come from `--name` or untrusted SKILL.md frontmatter `name:`, so the check sits after `sid` is computed (line 119). Library root policy: a symlinked library root is allowed (resolved root is the boundary); a symlinked destination, or symlinked `SKILL.md`/`councilflow.json` inside it, is rejected.
4. **003 durable intent already exists:** `lead/BACKLOG-PROPOSALS.md` is committed in the same transaction as `state=CLOSED` (`cli.py:721-723`). No new persisted field. Delivery is made idempotent with markers inside backlog.md; the stable identity is the run id (`d.name`). Exactly-once is enforced by the existing per-run `run_lock`, not a new lock primitive. Crash seams: use the existing `CF_TEST=1` + `CF_CRASH_AT=<point>` hook (`state._crash`, used by test_crash_consistency.py). No production hook added. There is no seam inside the backlog append, so torn append is tested by pre-writing a torn file.
5. **004 is real.** Bound: `OUTPUT_CAP = 65536` bytes retained (tail), plus at most one 65536-byte read chunk in flight — a byte bound, documented in the code comment. One reader thread per call (bounded; no pool). `run_shell` keeps its signature `(code|None, text, timed_out)`. stdout+stderr stay merged (`stderr=STDOUT`), so ordering semantics are unchanged.
6. **005:** fix only `spec.py:215-216`; leave `gates.py` alone and add a guard test for it.
7. **006: no identity mechanism is added.** Flow traced: `cmd_dispatch` (`cli.py:595-616`) mints a uuid4 nonce, stores only its sha256 in `dispatch-aN.json`, returns the raw nonce to the Lead; the Lead passes it to the Verifier (`exec.SKILL.md:27`, `lead.SKILL.md:19`); the Verifier echoes it into a file under the outbox path; the Lead runs `cf save-json --kind verdict`; `gates.nonce_ok` (`gates.py:102-104`) compares hashes. Adapters (`adapters/base.py:28`, `claude_code.py:65`) only say "echo the nonce the Lead gave you". `skills.py:416-417` ("same implementation cannot be both Worker and Verifier") compares configured implementation paths in the profile, not runtime identity. So the nonce proves possession of a value issued for this dispatch, not which agent/process wrote the verdict. README already says gates "do not stop a malicious Lead". Pinned wording to use: "The nonce binds a verdict to one dispatch; it does not authenticate which agent or process submitted it."
8. **007 global-config writers found in code:**
   - `cf init` (`installer.cmd_init`): `~/.councilflow/skills-profile.json` (or `<repo>/.councilflow/skills-profile.json` with `--scope repo`), keeps a `.bak` copy then plain overwrite (not atomic); also installs host adapter files (Claude Code: under `~/.claude/`) via `adapter.install`.
   - `cf skills add <skill> --take ...` (`adapt.add`): creates `~/.councilflow/skills/<id>/` and read-merge-writes the global profile `library` list (adds id, removes `--replace`); no backup, not atomic.
   - `cf adapter install|uninstall` (`cli.cmd_adapter`): host files under `--target`, default real `Path.home()` (note: `cmd_adapter` ignores `CF_HOME`, unlike `cmd_init`).
   - Every other verb writes only inside the repository's `.councilflow/` or the Owner-named path (`think save --to`); `cf stack --fix` may open a new terminal window but writes no config; offers (e.g. enabling ponytail in `~/.claude/settings.json`) are never applied.
   - Preserve backup/overwrite behaviour; make no command read-only.
   - Boundary caveat to document: criterion commands run by `cf check`, `cf review start` and `cf think save` are unsandboxed shell commands and can write anywhere. `cf think save` runs its commands with no mutation check — a documented blind spot, not fixed here.

## CF31-001 — `/cf:read` genuinely read-only

Files: `src/councilflow/snapshot.py`, `src/councilflow/spec.py`, `src/councilflow/templates/read.SKILL.md`, docs.

1. `snapshot.py`: add `import os` and
   ```python
   def path_sha(p: Path) -> str | None:
       # a symlink hashes its link text, never its target (nothing outside the repo is read)
       return sha(b"symlink\0" + os.fsencode(os.readlink(p))) if p.is_symlink() else file_sha(p)
   ```
   Use it in place of `file_sha(root / n)` in `repo_state` (line 70) and `file_sha(root / f)` in `changes_since_start` (line 118). Leave all other callers on `file_sha`. Known compat edge: an in-flight run whose start snapshot recorded a dirty symlink as `None` now sees a changed hash — note in the report.
2. `spec.review_start`:
   - Right after `crit = script_criteria(...)` and before any command runs: `snap, _ = snapshot.take(root)`.
   - Replace `results = run_criteria(crit, root)` with a loop over `[c for c in crit if c.get("command")]`: run `run_criteria([c], root)` and append its result; `after, _ = snapshot.take(root)`; `paths = snapshot.changes_since_start(root, snap)`, `ih = snapshot.index_head_problems(root, snap)`; if either is non-empty append `{"id": c["id"], "paths": paths, "index_head": ih}` to `mutations`; `snap = after`.
   - Add `"mutations": mutations` to the REVIEW.json dict (schema stays `cf3-review-1`; additive key; old REVIEW.json without it counts as `[]`).
   - Return `"mutated": [m["id"] for m in mutations]`; when non-empty, `next_action` says the criterion commands changed the repository (list ids), nothing was reverted, a PASS verdict will be refused, review the changes yourself.
   - Keep `file_hashes` (the post-run check in `review_verdict`) unchanged.
   - Import `snapshot` in spec.py; check no circular import (snapshot imports only `state`).
3. `spec.review_verdict`: after the existing `red` check add `_need(v["outcome"] == "FAIL" or not disp.get("mutations"), "a PASS cannot rest on a review whose commands changed the repository (<ids>); review the changes, nothing was reverted")`. A FAIL verdict is still accepted. Never reset/restore/checkout/delete anything.
4. Docs — in 14-think-exec-read.md new subsection "### Read-only boundary" (inside the new §8, see Docs):
   - Detected: working-tree content of tracked and untracked non-ignored files; deletions; symlink retargets (link text); index entries; HEAD/branch; new ignored files with sensitive names; per command criterion, attributed to its id.
   - Blind spots, stated plainly: `.councilflow/`, `__pycache__`, `.pytest_cache`, `.mypy_cache`, `.ruff_cache` excluded; other ignored paths not compared (except new sensitive-named ones); empty directories, git config/hooks/refs/stash, and anything outside the repository are not observed; commands are not sandboxed and can write anywhere; file timestamps are not compared; `git diff` may refresh index stat data (not an entry change).
   - Nothing is reverted; a detected mutation blocks PASS only; a FAIL verdict is still recorded.
   - `cf think save` also runs commands unsandboxed with no mutation check.
   - Edit `read.SKILL.md` line 8 "Read mode changes nothing" → "Read mode never edits code itself. If a spec command changes the repository, `cf review start` reports it, a PASS is refused, and nothing is reverted." Keep it short; run test_skills / test_ceremony_text / test_ceremony after template edits.
5. Tests — new `src/tests/test_review_readonly.py`, class `ReviewMutationTests(RepoCase)`. Pattern: write a spec with `spec_md(...)` (copy the small helper from test_spec.py), `cf think save`, then `review start`, with criteria whose commands use `PY -c` to mutate; assert the result's `mutated` and REVIEW.json `mutations`; assert `review verdict` with a PASS verdict is refused (`contains="changed the repository"`) and a FAIL verdict is accepted. Required names:
   - test_criterion_editing_declared_write_blocks_pass (edits calc.py, which is in `writes`)
   - test_criterion_editing_undeclared_tracked_file_blocks_pass
   - test_criterion_staging_a_file_blocks_pass (`git add`)
   - test_criterion_creating_untracked_file_blocks_pass
   - test_criterion_deleting_tracked_file_blocks_pass
   - test_criterion_retargeting_symlink_blocks_pass (symlink; skip allowed)
   - test_mutation_is_attributed_to_the_offending_criterion (3 criteria, only the 2nd mutates; `mutations` names only it)
   - test_user_changes_before_review_are_not_a_mutation (uncommitted edit before review; otherwise clean)
   - test_failing_and_timed_out_commands_keep_their_semantics (non-zero exit → `failed` as today; `"timeout": 1` with a sleeping child → `timed_out` and returns promptly)
   - test_clean_review_still_passes (same benign command as the existing review test)
   - test_nothing_is_reverted (the mutated file still has the criterion's content afterwards)
   - test_symlink_to_outside_is_not_followed (symlink in repo pointing outside; the criterion changes the outside file; no crash, no mutation reported; skip allowed)
   The first five fail on today's code (PASS accepted).

## CF31-002 — skill id path boundary

Files: `src/councilflow/adapt.py`, new `src/tests/test_skill_id_boundary.py`.

1. In `adapt.py` add `skill_dir(sid) -> Path`, the single authority:
   - `_need(re.fullmatch(r"[A-Za-z0-9_.-]{1,64}", sid) and sid.strip(".") != "", f"skill id {sid!r} is invalid")` — rejects `.`, `..`, `...` and any all-dot id; keeps every currently valid id (including ones with dots, underscores, leading `.`/`-`).
   - `root = library_dir().resolve()`; `dst = root / sid`.
   - `_need(not dst.is_symlink() and dst.resolve().parent == root, ...)`.
   - `_need(not any((dst / f).is_symlink() for f in ("SKILL.md", "councilflow.json")), ...)`.
2. In `add`, replace lines 120-121 with `dst = skill_dir(sid)`. This runs before `dst.mkdir` (line 130), so a rejection writes nothing, including the global profile. Do not change analyze-only behaviour (no `--take`).
3. Tests — class `SkillIdBoundaryTests(RepoCase)`; reuse the `skill()` helper pattern from test_adapt.py. Snapshot `self.home` as a `{path: sha}` map before/after and assert identical for every rejected case. Required names:
   - test_dotdot_id_rejected_before_any_write (`skills add <dir> --take auto --name ..` → refused `invalid`; on old code SKILL.md lands in `home/.councilflow`)
   - test_dot_id_rejected (`--name .`)
   - test_frontmatter_name_dotdot_rejected (SKILL.md with `name: ..`, no `--name`)
   - test_invalid_forms_rejected (`a/b`, `a\b`, empty, 65 chars, `...`)
   - test_valid_ids_still_accepted (`tidy-ui`, `a.b_c-1`, `Skill_2`)
   - test_symlinked_destination_rejected (pre-created `skills/<id>` symlink to an outside dir; outside dir untouched; skip allowed)
   - test_symlinked_library_root_is_the_boundary (library root is a symlink to another dir; add succeeds inside it; skip allowed)

## CF31-003 — backlog delivery survives a crash, exactly once

Files: new `src/councilflow/backlog.py`, `src/councilflow/cli.py`, new `src/tests/test_backlog_delivery.py`.

1. `backlog.py` (stdlib + `state.run_lock`, `state.recover`, `state.load`, `state.Refused`/`EnvProblem`). Constants: `PROPOSALS = "lead/BACKLOG-PROPOSALS.md"`, `BACKLOG = Path(".councilflow")/"lib"/"backlog.md"`. Entry bytes (one write, prefix newline):
   ```
   \n<!-- cf-backlog:begin {run_id} -->\n## From {run_id}\n\n{text}\n\n<!-- cf-backlog:end {run_id} -->\n
   ```
   - `delivered(text, run_id)`: `lines = text.splitlines()`; True if the end marker line is in `lines`, or if line `## From {run_id}` is in `lines` and the begin marker is NOT (legacy-format entry written by earlier versions). So a torn new entry counts as undelivered.
   - `deliver(root, d) -> bool`: caller holds `run_lock(d)`. Read `d/PROPOSALS` (the committed durable intent; `run_id = d.name`). Read backlog.md with `errors="replace"` for scanning only — never rewrite or truncate it. If delivered → return False. Else `mkdir(parents=True)`, open `"ab"`, write the whole entry in one call, flush, fsync, return True. Malformed/torn/non-UTF8 prior content is kept byte-for-byte; a complete entry is appended after it.
   - `deliver_pending(root, only=None) -> dict` with `{"delivered": [run ids], "skipped": [{"run":..., "why":...}]}`: for each run dir under `.councilflow/lib/runs` whose `lead/BACKLOG-PROPOSALS.md` (or its `.pending`) exists: take `run_lock(r)` (on `EnvProblem`/locked → record in `skipped`, continue); `recover(r)` (catch `Refused` incl. `Tampered` and `OSError` → `skipped`, never raise); if the proposals file exists and `run.json` state is `CLOSED` → `deliver`.
2. `cli.py`:
   - `cmd_finalize`: replace lines 724-729 with a call to `backlog.deliver(root, d)` (inside the existing lock; wrapped in try/except OSError → `delivery = "pending"`), so the run stays committed and pending is explicit. Add `"backlog": "delivered"|"pending"` to the return dict only when a backlog was given.
   - `cmd_start`: after `refuse_reason(root)` and before the snapshot, call `backlog.deliver_pending(root)`; it must never block or fail `start`.
   - `write_index` untouched.
3. Document the policy in `backlog.py`'s docstring: delivery identity is the run id; torn entries are kept and a full entry is appended; no separate ack step because the end marker is part of the single append; `backlog.md` stays append-only.
4. Tests — new file, class `BacklogDeliveryTests(RepoCase)`; use `verified_run()` then `end --outcome verified` as FinalizeTests in test_installer.py does, then `finalize ... --review f --backlog b --reindexed done`. Required names:
   - test_crash_after_run_commit_is_delivered_on_next_start: `CF_TEST=1 CF_CRASH_AT=after_commit` around finalize, catch SystemExit; assert run.json `CLOSED` and backlog.md absent (on today's code nothing ever delivers afterwards — this fails); then `self.ok("start", ...)` a new run and assert the proposal text appears exactly once. Variant: seed backlog.md with prior text without a trailing newline; assert prior text intact.
   - test_every_commit_boundary_delivers_exactly_once: loop `POINTS` from test_crash_consistency (copy the tuple and the `reset_repo` approach); after the crash call `deliver_pending`; count occurrences of the proposal: 1 if run.json is `CLOSED`, else 0 (rolled back); when rolled back, re-run finalize and assert exactly 1.
   - test_repeated_delivery_is_idempotent
   - test_torn_entry_keeps_prior_records_and_is_completed (pre-written partial entry with no end marker)
   - test_legacy_entry_counts_as_delivered (old `\n## From <id>\n\ntext\n` entry; no duplicate)
   - test_locked_run_is_skipped_then_delivered (hold `run_lock(d)`; `deliver_pending` returns it in `skipped`, writes nothing; after release delivers)
   - test_concurrent_recovery_delivers_once (two threads, `threading.Barrier`; exactly one entry)
   - test_normal_finalize_reports_delivered (`backlog == "delivered"`, existing text still `## From <id>` + the proposal)

## CF31-004 — bounded subprocess output

Files: `src/councilflow/execcmd.py`, new `src/tests/test_execcmd_bounded.py`.

1. Module constant `OUTPUT_CAP = 65536  # bytes of output tail kept per command (read at call time so tests can patch it)`.
2. Rewrite `run_shell` internals; signature and return contract unchanged:
   - `Popen(..., stdout=PIPE, stderr=STDOUT)` in binary mode (drop `text=True/encoding/errors`; keep `shell`, `cwd`, `env`, platform kwargs).
   - One daemon reader thread loops `chunk = proc.stdout.read1(65536)`, appends to a `bytearray`, and whenever `len(buf) > OUTPUT_CAP` does `del buf[:len(buf) - OUTPUT_CAP]` and sets `truncated = True`; stops at EOF.
   - Wait `proc.wait(timeout)` then `thread.join(remaining)`; if either runs out → existing timeout branch unchanged (taskkill `/T` on Windows / `os.killpg` on POSIX, then `proc.wait(5)` to reap), then `thread.join(5)`; if the reader is still alive (detached grandchild holds the pipe) return without blocking, and on POSIX close `proc.stdout` as today. Never call `proc.stdout.close()` on Windows while the reader is alive.
   - Normal exit returns `(proc.returncode, text, False)`; timeout returns `(None, text, True)`.
   - Close `proc.stdout` on clean EOF.
   - `text` = buffer with up to 3 leading UTF-8 continuation bytes (`0x80-0xBF`) dropped when truncated (no U+FFFD at the cut), decoded `"utf-8", errors="replace"`, prefixed with `"[output truncated: showing last N bytes]\n"` when truncated.
   - Keep `except OSError` for Popen as is.
3. `run_criteria` unchanged (its 2000-character redacted tail). Its tail slice may cut the marker off — note in the report as a known limitation.
4. Tests — class `BoundedOutputTests(unittest.TestCase)` in the new file (import `helpers` only if needed for sys.path). Patch `execcmd.OUTPUT_CAP` with `mock.patch.object` (AttributeError on old code → each test fails there). Children are `sys.executable -c` commands. Required names:
   - test_stdout_flood_is_bounded
   - test_stderr_flood_is_bounded
   - test_both_streams_do_not_deadlock (continuous writes to both with cap 8 bytes and 20 s timeout)
   - test_nonzero_exit_keeps_code_and_tail (exit 7 after large output; tail's last line survives)
   - test_timeout_while_flooding_returns_promptly (`timeout=2`, endless writer; returns `(None, text, True)` within ~10 s and the child is reaped / not left running)
   - test_multibyte_cut_decodes_cleanly (`é`×5000 with cap 1001 → no `\ufffd`, marker present)
   - test_empty_output_unchanged (`(0, "", False)`)
   - test_cap_boundaries (len cap-1, cap, cap+1 → only the last marked truncated)
   - test_retained_memory_is_bounded: `tracemalloc.start()`, child writes 20 MB, cap 4096, traced peak stays < 2 MB (structural bound, not final-string length).

## CF31-005 — verdict criterion ids exactly once

Files: `src/councilflow/spec.py`, new `src/tests/test_verdict_exactly_once.py`.

1. Replace `spec.py:215-216` with an order-independent exact multiset compare: `ids = [c["id"] for c in disp["criteria"]]`, `got = [c["id"] for c in v["criteria"]]`, `_need(sorted(got) == sorted(ids), f"verdict must judge every criterion exactly once ({', '.join(ids)})")` — same wording as `gates.py:122`. Never deduplicate. `artifacts.verdict` already validates per-entry shape; keep calling it first.
2. No change to `gates.py` (already correct).
3. Tests — class `VerdictExactlyOnceTests(RepoCase)` (reuse the review flow from test_spec.py). Required names:
   - test_review_rejects_duplicate_id (AC1, AC1, AC2 → rejected; old set-compare accepts)
   - test_review_rejects_missing_id
   - test_review_rejects_extra_id
   - test_review_rejects_empty_criteria_list
   - test_review_rejects_duplicate_plus_missing (AC1, AC1)
   - test_review_rejects_malformed_entry
   - test_review_accepts_one_to_one
   - test_run_verdict_rejects_duplicate_id (guard on the existing `gates.py` path: `save_verdict` with a duplicate id refused with "exactly once"; passes before and after — that is fine)

## CF31-006 — nonce wording (no code change)

- Wording only; no identity mechanism, no agent-name strings.
- `README.md` line 28 (Verifier row): "Judges independently of the Worker's reasoning. A one-time nonce binds its verdict to that dispatch; it does not authenticate which agent submitted it."
- `lib/docs/councilflow-3.0/03-skills-and-installer.md` line 171: qualify "must keep independence" — it is a workflow requirement the Lead dispatches by, not something the nonce or `cf` can prove; the "same implementation" refusal is a configuration check on profile paths, not runtime identity. Include the phrase "does not authenticate".
- `lib/docs/councilflow-3.0/02-architecture.md` line 145 (gate table): "Stale, hand-written or cross-attempt verdicts (binds to the dispatch, not to a host identity)".
- `lib/docs/councilflow-3.0.md`: add one short sentence in the trust-boundary/gates section if one exists (grep "trust", "malicious"); if none, skip and say so in the report. Do not edit `05-spec.md`.
- In the new 14 §8 add "Nonce guarantee": the pinned sentence from Decision 7, the trace summary, and "a real Verifier identity mechanism would be a separate Owner decision with host capabilities and a threat model; none is claimed".
- Grep `src/councilflow/cli.py` help strings and `templates/*` for any claim that the nonce proves identity; current ones (base.py:28, claude_code.py:65, exec/lead/read SKILL) are accurate — record that.
- Existing nonce behaviour (stale, wrong-run, replay after verdict lock) is already covered by tests in test_ceremony*.py, test_invariants.py and test_spec.py; cite them in the report rather than adding new ones.

## CF31-007 — global-config documentation + tests

Files: `lib/docs/councilflow-3.0/14-think-exec-read.md`, new `src/tests/test_config_boundary.py`.

1. Docs:
   - Replace line 159 "`cf` never calls a model, never installs software, and never edits global config." with "`cf` never calls a model and never installs software."
   - Add "### Commands that write global configuration" in the new §8 listing exactly the commands from Decision 8 (`cf init`, `cf skills add --take`, `cf adapter install|uninstall`), with paths touched and overwrite/merge/backup behaviour as found; state that every other verb (incl. think/exec/read/review) does not write global configuration; name the caveats (unsandboxed criterion commands; `cmd_adapter` uses the real home, not `CF_HOME`).
   - Do not change line 125 (accurate).
2. Tests — class `GlobalConfigBoundaryTests(RepoCase)`; hermetic `CF_HOME` is already `self.home`. Helper `tree(p)` → `{relpath: sha}` of a directory. Required names:
   - test_passive_commands_leave_global_home_untouched: `think save`, `start --spec`, `review start`, `review verdict`, `doctor`, `skills list`, `skills library`, and analyze-only `skills add` (no `--take`) leave `tree(self.home)` identical.
   - test_init_writes_documented_global_paths (as in test_installer.py: `init --non-interactive --yes --host claude-code --work backend` with `mock.patch.object(ClaudeCode, "detect", return_value=True)`): `~/.councilflow/skills-profile.json` exists; a re-run keeps a `.bak`.
   - test_skills_add_take_writes_documented_global_paths (`~/.councilflow/skills/<id>/` + profile `library` gains the id; existing library entries preserved).
   - test_adapter_install_writes_only_target (always pass `--target <tmp dir>`, never the real home; `tree(self.home)` unchanged).

## Docs — single home for new text

Add one new section at the end of `lib/docs/councilflow-3.0/14-think-exec-read.md`: "## 8. 3.1 integrity fixes (2026-12-17)" with subsections "Read-only boundary" (001), "Skill ids" (002; one line: `skill_dir` is the boundary, symlinked destination rejected, symlinked library root allowed), "Backlog delivery" (003; markers, run id identity, torn policy, `cf start`/finalize as recovery points, `backlog: pending`), "Bounded command output" (004; 64 KiB tail, byte bound, marker), "Review verdicts" (005), "Nonce guarantee" (006), "Commands that write global configuration" (007). Factual and short. Fix the §1 table row for `/cf:read` only if it overclaims after your edit. Edit nothing else in the repo docs.

## What the prompt missed

- `cf think save` runs the spec's commands in the repo with no mutation check.
- `cmd_adapter` defaults to `Path.home()` rather than `CF_HOME`.
- Spec `skills` ids are not a creation path (no change).
- Run-mode already rejects duplicate verdict ids.
- CF31-006 is documentation-only.

## Risks

- Per-criterion snapshots cost one extra `git` run each plus file reads (≤ 20 MB).
- Symlink tests may skip on Windows without privilege (the asserted tests still run).
- `path_sha` changes the hash recorded for dirty symlinks (see above).
- CRLF: `core.autocrlf=false` is set in the helper repo.

## Prose criteria for the Verifier (not commands)

- No existing test was edited, weakened, skipped, or removed (`git diff` shows only additions in `src/tests/`).
- The full suite was run and its result recorded.
- `git diff --check` is clean.
- Docs claim no more than the code proves.
- No file outside `writes` changed.
- No code path reverts, restores or deletes user files during review.

```json cf-spec
{"schema": "cf3-spec-1", "task": "Fix CF31-001..007 on the current code: /cf:read mutation detection, skill id path boundary, crash-safe exactly-once backlog delivery, bounded subprocess output, exactly-once review verdict ids, nonce wording, global-config docs; each with regression tests and an evidence status table.", "workdir": ".", "criteria": [
 {"id": "AC1", "text": "CF31-001: review criteria that edit, stage, create, delete or retarget repository files are detected, attributed to the criterion, and block PASS without reverting; regression tests exist and pass", "script": "AC1.py", "timeout": 115},
 {"id": "AC2", "text": "CF31-002: skill ids '.', '..', all-dot, slash forms and symlinked destinations are rejected before any write; valid ids still work", "script": "AC2.py", "timeout": 115},
 {"id": "AC3", "text": "CF31-003: backlog proposals committed before a crash are delivered exactly once on the next start; torn, legacy, locked and concurrent cases are tested", "script": "AC3.py", "timeout": 115},
 {"id": "AC4", "text": "CF31-004: run_shell keeps a fixed byte-bounded output tail without pipe deadlock, preserving exit code, timeout and a clean truncated tail", "script": "AC4.py", "timeout": 115},
 {"id": "AC5", "text": "CF31-005: a review verdict must judge each criterion exactly once; duplicate, missing, extra and empty ids are rejected", "script": "AC5.py", "timeout": 115},
 {"id": "AC6", "text": "CF31-007 behaviour: passive commands leave global home untouched and the documented global writers write only the documented paths", "script": "AC6.py", "timeout": 115},
 {"id": "AC7", "text": "CF31-006/007/001 docs: the nonce does not authenticate agent identity, the global-config writers are listed, the read-only boundary is stated, and the absolute 'never edits global config' claim is gone", "script": "AC7.py"},
 {"id": "AC8", "text": "All required regression test names exist in the new test files and none is decorated with a skip or expectedFailure", "script": "AC8.py"}
], "writes": [
 "src/councilflow/spec.py", "src/councilflow/snapshot.py", "src/councilflow/adapt.py", "src/councilflow/execcmd.py", "src/councilflow/cli.py", "src/councilflow/backlog.py",
 "src/councilflow/templates/read.SKILL.md",
 "README.md", "lib/docs/councilflow-3.0.md", "lib/docs/councilflow-3.0/02-architecture.md", "lib/docs/councilflow-3.0/03-skills-and-installer.md", "lib/docs/councilflow-3.0/14-think-exec-read.md",
 "src/tests/test_review_readonly.py", "src/tests/test_skill_id_boundary.py", "src/tests/test_backlog_delivery.py", "src/tests/test_execcmd_bounded.py", "src/tests/test_verdict_exactly_once.py", "src/tests/test_config_boundary.py"
], "skills": []}
```

```python cf-check AC1
import re, subprocess, sys
FILE, MIN = "test_review_readonly.py", 11
NAMES = ["test_criterion_editing_declared_write_blocks_pass", "test_criterion_editing_undeclared_tracked_file_blocks_pass",
         "test_criterion_staging_a_file_blocks_pass", "test_criterion_creating_untracked_file_blocks_pass",
         "test_criterion_deleting_tracked_file_blocks_pass", "test_mutation_is_attributed_to_the_offending_criterion",
         "test_user_changes_before_review_are_not_a_mutation", "test_failing_and_timed_out_commands_keep_their_semantics",
         "test_clean_review_still_passes", "test_nothing_is_reverted"]
r = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "src/tests", "-p", FILE, "-v"], capture_output=True, text=True, timeout=110)
out = r.stderr
bad = [n for n in NAMES if not re.search(re.escape(n) + r" .*\.\.\. ok", out)]
m = re.search(r"Ran (\d+) test", out)
ok = r.returncode == 0 and not bad and m and int(m.group(1)) >= MIN
print("ok" if ok else f"FAIL missing/not-ok={bad}\n{out[-1500:]}")
sys.exit(0 if ok else 1)
```

```python cf-check AC2
import re, subprocess, sys
FILE, MIN = "test_skill_id_boundary.py", 7
NAMES = ["test_dotdot_id_rejected_before_any_write", "test_dot_id_rejected", "test_frontmatter_name_dotdot_rejected",
         "test_invalid_forms_rejected", "test_valid_ids_still_accepted"]
r = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "src/tests", "-p", FILE, "-v"], capture_output=True, text=True, timeout=110)
out = r.stderr
bad = [n for n in NAMES if not re.search(re.escape(n) + r" .*\.\.\. ok", out)]
m = re.search(r"Ran (\d+) test", out)
ok = r.returncode == 0 and not bad and m and int(m.group(1)) >= MIN
print("ok" if ok else f"FAIL missing/not-ok={bad}\n{out[-1500:]}")
sys.exit(0 if ok else 1)
```

```python cf-check AC3
import re, subprocess, sys
FILE, MIN = "test_backlog_delivery.py", 8
NAMES = ["test_crash_after_run_commit_is_delivered_on_next_start", "test_every_commit_boundary_delivers_exactly_once",
         "test_repeated_delivery_is_idempotent", "test_torn_entry_keeps_prior_records_and_is_completed",
         "test_legacy_entry_counts_as_delivered", "test_locked_run_is_skipped_then_delivered",
         "test_concurrent_recovery_delivers_once", "test_normal_finalize_reports_delivered"]
r = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "src/tests", "-p", FILE, "-v"], capture_output=True, text=True, timeout=110)
out = r.stderr
bad = [n for n in NAMES if not re.search(re.escape(n) + r" .*\.\.\. ok", out)]
m = re.search(r"Ran (\d+) test", out)
ok = r.returncode == 0 and not bad and m and int(m.group(1)) >= MIN
print("ok" if ok else f"FAIL missing/not-ok={bad}\n{out[-1500:]}")
sys.exit(0 if ok else 1)
```

```python cf-check AC4
import re, subprocess, sys
FILE, MIN = "test_execcmd_bounded.py", 9
NAMES = ["test_stdout_flood_is_bounded", "test_stderr_flood_is_bounded", "test_both_streams_do_not_deadlock",
         "test_nonzero_exit_keeps_code_and_tail", "test_timeout_while_flooding_returns_promptly",
         "test_multibyte_cut_decodes_cleanly", "test_empty_output_unchanged", "test_cap_boundaries",
         "test_retained_memory_is_bounded"]
r = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "src/tests", "-p", FILE, "-v"], capture_output=True, text=True, timeout=110)
out = r.stderr
bad = [n for n in NAMES if not re.search(re.escape(n) + r" .*\.\.\. ok", out)]
m = re.search(r"Ran (\d+) test", out)
ok = r.returncode == 0 and not bad and m and int(m.group(1)) >= MIN
print("ok" if ok else f"FAIL missing/not-ok={bad}\n{out[-1500:]}")
sys.exit(0 if ok else 1)
```

```python cf-check AC5
import re, subprocess, sys
FILE, MIN = "test_verdict_exactly_once.py", 8
NAMES = ["test_review_rejects_duplicate_id", "test_review_rejects_missing_id", "test_review_rejects_extra_id",
         "test_review_rejects_empty_criteria_list", "test_review_rejects_duplicate_plus_missing",
         "test_review_rejects_malformed_entry", "test_review_accepts_one_to_one", "test_run_verdict_rejects_duplicate_id"]
r = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "src/tests", "-p", FILE, "-v"], capture_output=True, text=True, timeout=110)
out = r.stderr
bad = [n for n in NAMES if not re.search(re.escape(n) + r" .*\.\.\. ok", out)]
m = re.search(r"Ran (\d+) test", out)
ok = r.returncode == 0 and not bad and m and int(m.group(1)) >= MIN
print("ok" if ok else f"FAIL missing/not-ok={bad}\n{out[-1500:]}")
sys.exit(0 if ok else 1)
```

```python cf-check AC6
import re, subprocess, sys
FILE, MIN = "test_config_boundary.py", 4
NAMES = ["test_passive_commands_leave_global_home_untouched", "test_init_writes_documented_global_paths",
         "test_skills_add_take_writes_documented_global_paths", "test_adapter_install_writes_only_target"]
r = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "src/tests", "-p", FILE, "-v"], capture_output=True, text=True, timeout=110)
out = r.stderr
bad = [n for n in NAMES if not re.search(re.escape(n) + r" .*\.\.\. ok", out)]
m = re.search(r"Ran (\d+) test", out)
ok = r.returncode == 0 and not bad and m and int(m.group(1)) >= MIN
print("ok" if ok else f"FAIL missing/not-ok={bad}\n{out[-1500:]}")
sys.exit(0 if ok else 1)
```

```python cf-check AC7
import sys
from pathlib import Path
d14 = Path("lib/docs/councilflow-3.0/14-think-exec-read.md").read_text(encoding="utf-8")
readme = Path("README.md").read_text(encoding="utf-8")
d03 = Path("lib/docs/councilflow-3.0/03-skills-and-installer.md").read_text(encoding="utf-8")
errs = []
if "never edits global config" in d14:
    errs.append("14 still claims cf never edits global config")
for name, text in (("14", d14), ("README", readme), ("03", d03)):
    if "does not authenticate" not in text:
        errs.append(f"{name}: missing 'does not authenticate' nonce wording")
h = "Commands that write global configuration"
if h not in d14:
    errs.append("14: missing heading '" + h + "'")
else:
    sec = d14.split(h, 1)[1]
    for need in ("cf init", "cf skills add", "cf adapter install"):
        if need not in sec:
            errs.append(f"14: global-config section does not name `{need}`")
if "Read-only boundary" not in d14 or "nothing is reverted" not in d14.lower():
    errs.append("14: read-only boundary section (with 'nothing is reverted') missing")
print("\n".join(errs) or "ok")
sys.exit(1 if errs else 0)
```

```python cf-check AC8
import re, sys
from pathlib import Path
REQ = {
 "test_review_readonly.py": ["test_criterion_editing_declared_write_blocks_pass", "test_criterion_editing_undeclared_tracked_file_blocks_pass", "test_criterion_staging_a_file_blocks_pass", "test_criterion_creating_untracked_file_blocks_pass", "test_criterion_deleting_tracked_file_blocks_pass", "test_criterion_retargeting_symlink_blocks_pass", "test_mutation_is_attributed_to_the_offending_criterion", "test_user_changes_before_review_are_not_a_mutation", "test_failing_and_timed_out_commands_keep_their_semantics", "test_clean_review_still_passes", "test_nothing_is_reverted", "test_symlink_to_outside_is_not_followed"],
 "test_skill_id_boundary.py": ["test_dotdot_id_rejected_before_any_write", "test_dot_id_rejected", "test_frontmatter_name_dotdot_rejected", "test_invalid_forms_rejected", "test_valid_ids_still_accepted", "test_symlinked_destination_rejected", "test_symlinked_library_root_is_the_boundary"],
 "test_backlog_delivery.py": ["test_crash_after_run_commit_is_delivered_on_next_start", "test_every_commit_boundary_delivers_exactly_once", "test_repeated_delivery_is_idempotent", "test_torn_entry_keeps_prior_records_and_is_completed", "test_legacy_entry_counts_as_delivered", "test_locked_run_is_skipped_then_delivered", "test_concurrent_recovery_delivers_once", "test_normal_finalize_reports_delivered"],
 "test_execcmd_bounded.py": ["test_stdout_flood_is_bounded", "test_stderr_flood_is_bounded", "test_both_streams_do_not_deadlock", "test_nonzero_exit_keeps_code_and_tail", "test_timeout_while_flooding_returns_promptly", "test_multibyte_cut_decodes_cleanly", "test_empty_output_unchanged", "test_cap_boundaries", "test_retained_memory_is_bounded"],
 "test_verdict_exactly_once.py": ["test_review_rejects_duplicate_id", "test_review_rejects_missing_id", "test_review_rejects_extra_id", "test_review_rejects_empty_criteria_list", "test_review_rejects_duplicate_plus_missing", "test_review_rejects_malformed_entry", "test_review_accepts_one_to_one", "test_run_verdict_rejects_duplicate_id"],
 "test_config_boundary.py": ["test_passive_commands_leave_global_home_untouched", "test_init_writes_documented_global_paths", "test_skills_add_take_writes_documented_global_paths", "test_adapter_install_writes_only_target"],
}
errs = []
for f, names in REQ.items():
    p = Path("src/tests") / f
    if not p.is_file():
        errs.append(f"missing file {f}")
        continue
    t = p.read_text(encoding="utf-8")
    errs += [f"{f}: missing {n}" for n in names if not re.search(r"def " + re.escape(n) + r"\(", t)]
    if re.search(r"unittest\.skip|expectedFailure|skipIf|skipUnless", t):
        errs.append(f"{f}: uses a skip decorator")
print("\n".join(errs) or "ok")
sys.exit(1 if errs else 0)
```
