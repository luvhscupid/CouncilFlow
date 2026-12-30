# 05 — Spec: Package, CLI, Schemas, Invariants

Normative for the 3.0 implementation once the Owner approves M1. Names may be adjusted during M1 only if the change is recorded here in the same commit.

## 1. Package layout

Repo root target per `12-owner-additions.md` OD-2: `src/ tools/ lib/ bin/ README.md LICENSE`. Core package:

```text
src/councilflow/                # 3.0 core, Python 3.11+ stdlib only
  __init__.py                   # __version__
  cli.py                        # argparse entry: `cf <verb>`
  state.py                      # run.json, transitions, ledger hash chain, checkpoint, atomic write, run lock
  snapshot.py                   # start-snapshot, start-files, changes-since-start, reset-to-start
  artifacts.py                  # schema validation for every JSON artifact
  gates.py                      # pin, scope, check, verdict, completion
  execcmd.py                    # cross-platform command runner + tree kill
  mutation.py                   # only when mutation_probe is on
  skills.py                     # profile load/merge, sidecars, resolution, overlap
  preflight.py                  # profile + host checks, < 2 s
  installer.py                  # cf init interview + non-interactive flags
  adapters/{base,claude_code,codex,agentskills}.py
  templates/{lead.SKILL.md,planner.md,worker.md,verifier.md}
  builtin_skills/cf-criteria-discipline/SKILL.md
src/tests/                       # all tests
```

## 2. CLI

All verbs print one compact JSON object to stdout and use exit codes: `0` ok · `1` gate refused / invalid input · `2` environment problem (missing tool, unreadable file) · `3` run is `PAUSED`.

| Verb | Milestone | Effect |
| :--- | :--- | :--- |
| `cf start --task <text> --criteria <file> [--max-attempts 3] [--profile minimal\|standard\|strict] [--mutation-probe on\|off] [--strict-pins on\|off] [--skill-verification evidence\|verifier]` | M1 | Create run dir, take start snapshot, pin criteria, assign **provisional** categories from task text only, snapshot skills, write `host.json`, run preflight → `PLANNING` or `PAUSED`. Refuses a repo with submodules or no git (prints why) |
| `cf packet <run> --from <file>` | M1 | Validate packet (criteria must equal pin); **resolve final categories** (task-text categories from `start` + `writes` paths + Planner/Lead additions); resolve conditional skills; run a packet-scoped preflight for newly selected skills' tools (may pause); bind `required_skills`; apply Planner-skip rule; freeze packet → `DISPATCH_WORKER` |
| `cf save-json <run> --kind report\|verdict\|plan\|slices [--from <file>]` | M1 | `--from` is optional for report and verdict, which are read from `<run>/outbox/<kind>-<attempt>.json`. Validate and store a role output under its attempt name; invalid → `rejected/` |
| `cf check <run>` | M1 | Run criterion commands on the real tree → `check-aN.json` |
| `cf mutate <run>` | M5 | When `mutation_probe` is on: mutation probe → `mutation-aN.json` |
| `cf dispatch <run>` | M1 | Create nonce + file hashes → `dispatch-aN.json`, `DISPATCH_VERIFIER`; prints the raw nonce once and the verifier `outbox` path |
| `cf next <run>` | M1 | Pointer-only status: `{state, attempt, next_action, paths[]}` |
| `cf retry <run>` | M1 | After FAIL, new attempt with `prior_failure` pointer; refuses at limit |
| `cf end <run> --outcome verified\|escalated\|abandoned` | M1 | `verified` only if all completion conditions hold (§4) |
| `cf pause <run> --reason <t> [--item <id>] [--offer <fix>] [--interrupted worker\|verifier]` | M3 | → `PAUSED`, record options; with `--interrupted`, record the in-flight role and `tree_state_id` |
| `cf resume <run> [--decision retry\|skip\|abort] [--reset] [--override] [--extra-attempt] [--side-effects done\|not-done\|unknown] [--break-lock]` | M3 | Restore and print next action. `--override` required to skip a `required` item; `--reset` puts the files in the run's packets back to start-snapshot content (copied first, everything else left alone); `retry` is refused while a required item is still missing; `--side-effects` required when an interrupted packet step had `side_effect: true` |
| `cf preflight [<run>]` | M3 | Run checks; inside a run, may pause it |
| `cf status [<run>]` | M1 | Human-readable summary (Lead may relay to Owner) |
| `cf finalize <run> [--skip]` | M4 | After `verified`: Lead re-index + report-only architecture review → `lead/ARCH-REVIEW-N.md`, proposals to `lib/backlog.md`; rejected if any code changed vs the verified dispatch hashes; gaps recorded, never un-verifies (OD-1) |
| `cf trash <run>` · `cf empty-bin` · `cf tidy` | M5 | Move a closed run to `bin/`; delete `bin/`; propose moving stray files and old abandoned runs to `bin/` (asks first) (OD-2) |
| `cf init [--host h …] [--scope global\|repo] [--non-interactive --yes]` | M4 | Installer |
| `cf doctor` | M4 | Install health, < 2 s |
| `cf skills list\|explain <id>` | M4 | Show resolved skills per role and why |

## 3. Schemas (abridged; full JSON Schema files live in `councilflow/schemas/` from M1)

**`baseline.json`**
```json
{"schema":"cf3-baseline-1","run_id":"…","criteria":[{"id":"AC1","text":"…","command":"pytest -q tests/test_x.py","timeout":120}],
 "max_attempts":3,"profile":"standard","sha256":"<of canonical criteria+max_attempts>"}
```

**`start-snapshot.json`**
```json
{"schema":"cf3-start-snapshot-1","root":"/abs/repo","head":"<sha or null for unborn>","branch":"<name or null>",
 "index_entries_sha256":"<sha256 of `git ls-files -s -z` output>",
 "index_entries":[["100644","<blob>",0,"src/auth.py"], …],
 "files":{"src/api.py":"<sha256 of content at start>","notes.txt":"<sha256>","old.py":null},
 "ignored":["node_modules/","dist/"],"start_files_kept":["<sha256>",…],"taken_at":"…"}
```
`files` lists every path that differed from HEAD at start — tracked-modified, staged, untracked (value = content hash) or deleted (value = `null`). Any path not listed equalled HEAD. Ignored paths are recorded by name only (directories collapsed). Uses `git status --porcelain=v2 -z --untracked-files=all` + `git ls-files -o -i --exclude-standard --directory -z`.

**Changes since start** (used by the scope gate, `retry --reset` and `partial_state`): a path is changed if its current working-tree content hash ≠ its start value (start value = listed hash, or the content at the **start** HEAD recorded in the snapshot if unlisted — never the current HEAD). A file that was already dirty at start and is untouched is therefore *not* the Worker's change; a Worker edit to an already-dirty file *is* (its hash moved).

**Scope boundary — what the guarantee covers, and what it doesn't:**

| Repository state | In scope? | Rule |
| :--- | :--- | :--- |
| Working-tree content of tracked and untracked (non-ignored) files | **Yes** | Compared by content hash as above |
| Git index **entries** (staging area) | **Yes** | `index_entries` stores the full `git ls-files -s -z` list — `mode, blob, stage, path` for every index entry (blob ids only; blob content is already in the object store) — and `index_entries_sha256` hashes it. At `check` and `end`, a different hash is a scope violation (`index_changed`) listing the differing entries, even if no working-tree byte changed. Roles must not stage. **Covered:** which paths are in the index, with which mode, blob and merge stage. **Not covered:** stat cache, index extensions (split index, untracked cache, sparse-checkout, fsmonitor), skip-worktree/assume-unchanged bits, index format version. Docs call this "index entries", never "the whole index" |
| HEAD and the current branch | **Yes** | The snapshot records `head` (commit id), `branch` (symbolic ref name, or `null` when detached) and that branch's target. Different HEAD, a switch to another branch/detached HEAD, or the current branch pointing elsewhere → scope violation (`head_moved`). Roles must not commit, reset, checkout or rebase. Committing verified work is a separate, Owner-requested Lead action **after** `end verified` |
| **All other refs** (other branches, tags, remotes, notes), stash, reflog, git config, hooks dir | **No** | Not snapshotted or compared — a Worker moving another branch or a tag is **not detected**. Documented limit, chosen to keep the default gate small |
| Ignored paths (e.g. `node_modules/`, `dist/`, caches) | **No, except sensitive patterns** | Recorded by name only; edits inside them are **not attributed or enforced**. Exception: a **new** ignored path matching a sensitive pattern (`.env*`, `*.pem`, `*.key`, `secrets*`, risk-rule paths) is a violation |
| Files outside the repo root | **No** | Documented limit; packets must not authorize them |

`cf` output, docs and release notes describe this as "scope enforcement for tracked/untracked files, index and HEAD"; they must not claim complete repository-change attribution.

**`run.json`**
```json
{"schema":"cf3-run-1","run_id":"…","status":"RUNNING|PAUSED|VERIFIED|ESCALATED|ABANDONED",
 "state":"PREFLIGHT|PLANNING|DISPATCH_WORKER|CHECK|DISPATCH_VERIFIER|…","attempt":1,
 "pause":{"reason":"…","item":"…","offer":"…","options":["retry","skip","abort"],
          "interrupted":{"role":"worker","attempt":2,"tree_state_id":"…"}},
 "attempts":[{"n":1,"result":"FAIL"},{"n":2,"result":"interrupted"}],
 "settings":{"mutation_probe":false,"strict_pins":false,"skill_verification":"evidence"},
 "active_slice":null,"gaps":[],"overrides":[],"ledger_head":"<sha256 of last ledger entry>","updated_at":"…"}
```

**`packet-aN.json`**
```json
{"schema":"cf3-packet-1","attempt":1,"objective":"…","writes":["src/x.py","tests/test_x.py"],
 "criteria_sha256":"<must equal baseline>","instructions":"…","prior_failure":null,"partial_state":null,
 "categories":[{"id":"frontend","source":"cf|planner|lead","reason":"…"}],
 "steps":[{"id":"S1","text":"…","side_effect":false}],
 "required_skills":[{"id":"karpathy-guidelines","path":"…/SKILL.md","delivery":"preload|path|inline","required":true}],
 "planner":"used|skipped"}
```

**`report-aN.json`** — `{"schema":"cf3-report-1","attempt":1,"changed_files":[…],"summary":"…","skills_read":[…],"evidence":{…},"blocker":null|{"kind":"tool_unavailable|wrong_criteria|scope|other","detail":"…"}}`. Must not contain verdict fields.

**`check-aN.json`** — per criterion `{id, command, exit_code, duration_s, stdout_tail, stderr_tail}`, plus `"independent": false`.

**`dispatch-aN.json`** — `{judge:[criterion ids], slice, nonce_sha256, attempt, file_hashes:{path:sha256}, criteria_sha256, created_at}`. `judge` is what this Verifier judges: every criterion, or the active slice's. The raw nonce is printed once by `cf dispatch`; the file stores only its hash.

**`verdict-aN.json`** — `{nonce, attempt, outcome:"PASS|FAIL", criteria:[{id, result:"pass|fail", basis}], command_meaningfulness:[{id, meaningful:true|false, would_fail_without_change:"yes|no|unclear", basis, evidence_refs:[…]}], skill_assessments:[{id, followed:"yes|no|not_observable", basis, evidence_refs:[…]}], skill_notes:[…], evidence:{…}}`. `skill_assessments` is required only when `skill_verification: verifier` (see `03 §4`).

`command_meaningfulness` rules (enforced by `cf save-json` and again at `end`):
- exactly one entry per criterion that has a `command` — no missing ids, no duplicates, no ids that aren't in the baseline;
- `basis` non-empty and `evidence_refs` non-empty, each ref pointing at an existing artifact or repo path (e.g. `check-a2.json#AC1`, `tests/test_x.py`);
- `outcome: PASS` is refused if any entry has `meaningful: false` or `would_fail_without_change: "no"`; The judgement stands: the attempt counts as failed, so no second Verifier can overrule it. `"unclear"` is allowed only when `mutation_probe` is on and `mutation-aN.json` shows the command discriminates.
`cf` checks presence, consistency and references; whether the reasoning is *good* stays the Verifier's judgement — `cf` cannot grade it.

**`checkpoint.md`** — fixed sections: Task · Status/attempt · Last 3 events · Open issue · Next action · Key paths. Hard cap 2048 bytes; older events are dropped, never summarized by a model.

## 4. Invariants (each is a test in `src/tests/`)

1. Packet `criteria_sha256` ≠ baseline → refused.
2. Verdict nonce ≠ dispatch nonce, or files changed since dispatch (hash mismatch) → refused, moved to `rejected/`.
3. A FAIL verdict sets `locked_outcome: FAIL` for that attempt; a second verdict for the same attempt is refused.
4. `end --outcome verified` requires **all** of:
   - a valid report for the current attempt;
   - scope gate clean against **changes since `start-snapshot.json`** (not against HEAD);
   - every command criterion green in `check`;
   - a valid PASS verdict for the current attempt, whose `command_meaningfulness` covers every command criterion exactly once, references existing evidence, and marks none meaningless (§3 rules);
   - every `required` skill acknowledged in `skills_read`;
   - every evidence key declared by a **required** skill present (and, for file keys, the file exists and its hash is recorded); optional-skill keys only produce recorded gaps;
   - `skill_verification: verifier` → one `skill_assessments` entry per required (non-overridden) skill, none `followed: "no"`; `not_observable` is allowed but listed in the summary;
   - `mutation_probe` on → mutation shows each command discriminates;
   - Planner-skip still valid;
   - ledger hash chain intact (§5).
5. Retry at `attempt == max_attempts` → refused; only `end --outcome escalated` allowed (unless `resume --extra-attempt` raised the limit, which is recorded).
6. A file already dirty at start and not touched by the Worker is never counted as the Worker's change; a Worker edit to that file is.
7. `PAUSED` preserves attempt, packet and evidence byte-for-byte; `resume --decision skip` on a `required` item is refused without `--override`.
7b. After `skip --override`, the waived item is marked `skipped_with_owner_override` in `run.json.overrides`; invariant 4 checks for that item (acknowledgement, evidence keys, tool presence) are waived **for that item only**; every other requirement, including core integrity and independent verification, still applies; the final summary lists each override and the guarantee it removed. `skills-snapshot.json` is not edited.
8. A completed attempt is never re-run; an interrupted attempt is closed as `interrupted` and the next attempt uses a fresh Worker; `--reset` restores exactly the start-snapshot content of the files in the run's packets, after copying them, or refuses and lists unrecoverable paths; it never touches another file.
9. Resume after an interrupted step with `side_effect: true` is refused without `--side-effects`; `unknown` forces escalation.
10. `cf next` output never exceeds 1 KB and never includes file contents.
11. `checkpoint.md` ≤ 2048 bytes for any run size.
11b. Any change to index entries, HEAD or the current branch relative to `start-snapshot.json` blocks `end verified` (`index_changed` / `head_moved`); changes to other refs, and edits inside ignored paths (except new sensitive-pattern paths), do not.
11d. A stage-only change (`git add` with no working-tree change) is detected as `index_changed`; `retry --reset` then restores the index entries of the packets' files to exactly their `index_entries` (compared again), or refuses with the manual recovery steps.
11c. Any hashed artifact (§5 inventory) whose bytes change after it was recorded marks the run `tampered`; editing `checkpoint.md` has no effect on any decision.
12. A state-changing verb on a locked run fails with exit 2 and names the lock holder.
12b. **Crash consistency:** for a crash injected at each boundary of the commit protocol (§5a) — before prepare, during prepare append, after prepare, after each temp write, after each rename, during commit append, after commit — the next verb's recovery ends in exactly one of: the old state (rolled back, `abort` entry) or the new state (rolled forward, `commit` entry), never a mix, and never `tampered` unless bytes match neither.
13. Artifacts whose `schema` major version is not the one this `cf` supports are refused with a message naming both versions; role implementations whose `contract` range excludes it are refused at `cf start`.
14. The test suite needs no network, no host, no third-party skill, and passes on Windows, Linux and macOS.

## 5. Tamper evidence (what it is and isn't)

- Every `ledger.jsonl` entry includes `prev` = SHA-256 of the previous entry's bytes and `files` = SHA-256 of each artifact it just created or accepted. `run.json.ledger_head` holds the latest entry hash.
- **Artifact inventory** — every file in the run directory falls in exactly one class; a file not in this table is ignored by `cf` and can never influence a transition:

| Artifact | Class | Integrity rule |
| :--- | :--- | :--- |
| `baseline.json`, `start-snapshot.json`, `start-files/*`, `skills-snapshot.json`, `host.json` | Immutable after `cf start` | Hashed in the `start` entry; re-verified on every verb |
| `packet-aN.json`, `dispatch-aN.json`, `check-aN.json`, `mutation-aN.json` | Immutable once written by `cf` | Hashed in the entry that wrote them; re-verified on every verb |
| `report-aN.json`, `verdict-aN.json`, `plan-aN.json`, `slices.json` | Immutable once accepted by `save-json` | Hashed at acceptance; re-verified on every verb |
| `run.json` | Mutable by `cf` only | Its hash after each write is in that verb's ledger entry; must equal the latest entry |
| `ledger.jsonl` | Append-only | Hash chain via `prev`; `ledger_head` in `run.json` |
| `checkpoint.md` | **Derived, untrusted** | Regenerated from `run.json` + ledger on every transition; never read by `cf` as evidence. `cf resume` ignores its contents for decisions and rewrites it. A Lead reading it gets a summary, not authority |
| `rejected/*` | Audit only | Hashed when moved there; never input to a gate |
| `.lock` | Operational | Not hashed |

- Every verb first runs recovery (§5a), then re-hashes every hashed artifact and walks the chain; any mismatch → exit 1, run marked `tampered`, `end verified` impossible. The Owner can inspect and `cf end --outcome abandoned`.

### 5a. Commit protocol (write-ahead ledger)

Atomic rename protects one file; a transition changes several (`run.json` plus new artifacts) and the ledger. The **ledger is the commit point**: a state exists only once its `commit` entry is durably in the ledger.

1. Take the run lock.
2. Write every new/changed file to `<name>.pending` in the run dir; fsync each.
3. Append a `prepare` entry: `{txn, verb, prev, targets:{name: {old_sha, new_sha}}}`; fsync the ledger.
4. Rename each `.pending` over its target (`os.replace`); fsync the directory.
5. Append a `commit` entry `{txn, prev}`; fsync; update nothing else. (`run.json.ledger_head` is checked against the last **commit** entry, so `run.json` never has to be rewritten after the commit.)
6. Release the lock.

**Ledger append rule:** each entry is one JSON line written with a single `write` + fsync. On read, a final line that is not valid JSON or lacks a newline is a torn append and is truncated — only the final line, only in that case; an invalid line anywhere else is tampering.

**Recovery** (start of every verb, under the lock), looking at the last entry:
- `commit` or `abort` → nothing to do; delete stray `*.pending`.
- `prepare` without `commit`: for each target compare disk to `old_sha`/`new_sha`, and `.pending` to `new_sha`.
  - all targets at `new_sha` (or their `.pending` is intact at `new_sha` → finish the rename) → append `commit` (**roll forward**);
  - all targets still at `old_sha` → delete `.pending`, append `abort` (**roll back**);
  - any target matching neither → run `tampered`.
- no `prepare` and `*.pending` present → crash before step 3: delete them (**roll back**, nothing was authorized).

**Test hook:** `CF_CRASH_AT=<point>` (test builds only, ignored unless `CF_TEST=1`) raises `SystemExit` at each named boundary in steps 2–5; `src/tests/test_crash_consistency.py` runs every verb × every point and asserts invariant 12b.
- Every verb first re-hashes the `cf`-owned files and walks the chain; any mismatch → exit 1, run marked `tampered`, `end verified` impossible. The Owner can inspect and `cf end --outcome abandoned`.
- **Limits (accepted, D-10):** anything with write access to `.councilflow/` can rewrite the whole chain consistently; there is no secret key. This detects accidental edits, stale copies and a role that hand-edits a state file — not a deliberate attacker with filesystem access. Docs must say so in these words.

## 6. Cross-platform command execution

- Criterion commands run through the platform shell (`cmd.exe` on Windows, `/bin/sh` elsewhere); docs recommend project test runners or `python3`-free forms (`pytest`, `npm test`).
- Timeouts kill the whole tree: POSIX `start_new_session=True` + `killpg`, then a sweep of recorded descendant PIDs; Windows job object or `taskkill /T /F`.
- Tests use `sys.executable`, never a bare `python`.

## 7. M1 implementation notes

Recorded in the M1 commit, as the header of this spec requires for any adjustment made during M1.

1. **`ledger_head`** is the hash of the ledger entry that precedes the transition's `prepare` entry. `run.json` is written inside the transaction, so it cannot contain its own `prepare` or `commit` hash. Verification checks it against the `prev` of the last committed `prepare`.
2. **States.** `run.json.state` is one of `PLANNING → DISPATCH_WORKER → CHECK → DISPATCH_VERIFIER → VERIFYING → PASSED | FAILED`. `cf end` sets the terminal state to `VERIFIED`, `ESCALATED` or `ABANDONED`, the same as `status`. `PREFLIGHT` and `PAUSED` arrive with M3. `cf retry` moves `FAILED` → `PLANNING` with `attempt + 1`. It also accepts `PASSED` when the completion gates refuse the run, so a PASS that cannot end verified is not a dead end; it refuses when nothing blocks the run.
3. **`check-aN.json`** records `output_tail` (stdout and stderr merged, redacted, last 2000 characters) and `timed_out` per criterion. It also stores the `scope` result and `file_hashes`; `cf dispatch` refuses if the tree changed since the check. The files are fingerprinted before and after the commands: if something `moved`, the commands run once more and that result counts, and if it moves again (`still_moving`) no Verifier is sent. Files the test runs write are named with the line for `.git/info/exclude`. At most `max_attempts` Verifiers are sent for one attempt; one more needs the Owner (`--extra-attempt`).
4. **`schema` fields.** Verdicts carry `"schema": "cf3-verdict-1"`, and dispatch and check files carry their own `schema`. Every role artifact is version-checked (invariant 13).
5. **JSON Schema files** are not shipped in M1: `src/councilflow/artifacts.py` is the executable definition. Publishing JSON Schema documents moves to the M5 docs task.
6. **`tampered`** is reported by every verb (`"tampered": true`, exit 1) rather than persisted in `run.json`. `cf end --outcome abandoned` is still accepted on a tampered run.
7. **Read-only verbs** (`next`, `status`) take the lock briefly only when the ledger ends in an unfinished `prepare`, so that they can recover it. Stray `*.pending` files from a crash before `prepare` are deleted by the next state-changing verb.
8. **A stale lock** (holder gone) is reported with its holder and is never cleared automatically. `cf resume --break-lock` clears it. When the host stops `cf` with SIGTERM or SIGHUP, `cf` stops the running command and releases the lock itself; SIGKILL and Windows cannot be caught.
9. **`cf packet` binds** `prior_failure` (`verifier/VERDICT-<n-1>.json`), `partial_state` (null until M3) and `required_skills` (from `cf/SKILLS-SNAPSHOT.json`, empty until M4), overwriting whatever the author wrote.
10. **`cf start --mutation-probe on`** and `--profile strict` are refused until M5, because a run with the probe on could never verify without it.

## 8. M3 implementation notes

1. **States.** `PAUSED` is both the `status` and the `state` while paused; `run.json.pause.state_before` holds the state to return to. `PREFLIGHT` is not persisted: `cf start` runs preflight in-process and commits either `PLANNING` or `PAUSED`.
2. **Exit 3** is returned by any verb refused because the run is `PAUSED`, and by `cf start` / `cf preflight` when they pause the run. `cf pause` itself exits 0.
3. **`cf retry --reset`** exists (invariant 11d): the same all-or-nothing restore as `cf resume --reset`, run before the next attempt opens.
4. **`partial_state`** is computed at `cf resume` (interrupted Worker, no `--reset`) and stored in `run.json` as `{from_attempt, attempt, changed[]}`; `cf packet` binds it only to that attempt. `prior_failure` is bound only when the previous attempt has a verdict.
5. **`cf end --outcome escalated|abandoned`** is accepted on a `PAUSED` run; `verified` is not.
6. **`--break-lock`** removes the lock file and records the holder in the ledger. It does not check whether the holder is alive; it is an explicit Owner action.
7. **Required items** come from `cf/SKILLS-SNAPSHOT.json` (`roles.*[]` and `tools[]` with `required: true`). Until M4 fills the snapshot from a profile, tests stub `item_required` / `preflight_findings`; `cf preflight` with no run reports the host only. MCP presence is checked from the item's `configured` flag, which the M4 adapter sets.
8. **Interrupted Verifier:** the old `DISPATCH-N.json` is copied to `rejected/DISPATCH-N-voided-<id>.json` and the next `cf dispatch` writes a new nonce over it.

## 9. M5 implementation notes

1. **`cf mutate <run>`** runs in `DISPATCH_VERIFIER` when `mutation_probe` is on, and `cf dispatch` refuses until it has run for the attempt. The probe copies the repository (tracked and untracked-not-ignored files) to a temporary folder, runs each command criterion there (control), then reverts every path changed since `START-SNAPSHOT.json` to its start content in a fresh copy and runs it again. The changed paths come from git and the disk, never from the Worker report. A row discriminates when the control run exits 0 and the reverted run exits non-zero; a failed or timed-out control run or a timed-out reverted run is inconclusive (`discriminates: null`).
2. **`cf/MUTATION-N.json`** (`cf3-mutation-1`) records `status: ran|unavailable`, `reverted`, per-criterion rows and the `file_hashes` of the tree it ran on. `unavailable` covers a moved HEAD, start content too large to keep, or no change since start.
3. **Completion** with `mutation_probe` on needs a mutation result whose `file_hashes` equal the dispatch's, `status: ran`, and `discriminates: true` for every command criterion. There is no per-criterion waiver: the probe is the Owner's opt-in, and a run that cannot satisfy it ends `escalated` or is restarted with the probe off.
4. Note 10 of §7 no longer applies: `--mutation-probe on` and `--profile strict` are accepted.
5. **`bin/`** is `.councilflow/bin/`. `cf trash <run>` moves a closed run there (refused for a `RUNNING` or `PAUSED` run). `cf tidy [--days 30]` only lists stray entries in the runs folder and `ABANDONED` runs whose ledger is older than `--days`; `--yes` moves them. `cf empty-bin` lists, and `--yes` deletes. The `--yes` flags are the Owner's answer: the Lead asks first.

## 10. M7 implementation notes (sequential slices)

1. `cf save-json --kind slices` is accepted once, on attempt 1 before the first packet. `cf` checks slice ids (unique; `integration` is reserved), that `depends_on` names only earlier slices, and that each slice names one or more pinned criteria ids (`criteria`, an addition to `[{slice_id, goal, writes, depends_on}]`).
2. Per slice: the packet's `writes` must stay inside the slice's `writes`; `cf check`, `cf mutate`, the verdict and the completion gates use only the slice's criteria (the pinned `sha256` is unchanged). The attempt limit counts per slice (`slice_base`).
3. Scope isolation: when a slice opens, `cf` records the hashes of every file changed since start (`slice_frozen`). A later slice that changes one of those files, or restores it to its start content, fails scope.
4. `cf advance <run>` (state PASSED) runs the full completion gates for the slice, then opens the next slice as a new attempt. After the last slice it opens `integration`: every criterion, writes = union of the slices. `cf end --outcome verified` is refused until integration passes.
5. `--reset` (retry/resume) is refused after the first slice passed, because it restores the run's start state.
6. Not built: parallel slices (M8, flagged), per-slice Verifier models.


## 11. M8 implementation notes

1. `cf runs`: read-only overview of every run (status, state, attempt, active slice, gaps, degraded guarantees, ledger integrity). It never recovers, locks or writes; a run whose ledger does not verify is listed as `not verified`, not repaired. This is the "optional dashboard" item, as a verb rather than a server.
2. Not built, by the roadmap's own bar: `--parallel` slices, cheap-model routing (`routes.json`) and a Lead context plugin. Each needs paired benchmark runs showing a CPAT improvement before it may exist even behind a flag as a candidate default; those live runs are outside the approved budget.
3. From the M6 live run: `cf check` may run again in DISPATCH_VERIFIER (before the Verifier is dispatched); the superseded check is kept in `rejected/`. `cf dispatch` refuses a moved tree with that hint.
