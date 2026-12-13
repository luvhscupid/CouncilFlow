# 05 — Spec: Package, CLI, Schemas, Invariants

Normative for the 3.0 implementation once the Owner approves M1. Names may be adjusted during M1 only if the change is recorded here in the same commit.

## 1. Package layout

```text
councilflow/                    # 3.0 core, Python 3.11+ stdlib only
  __init__.py                   # __version__
  cli.py                        # argparse entry: `cf <verb>`
  state.py                      # run.json, transitions, ledger, checkpoint
  artifacts.py                  # schema validation for every JSON artifact
  gates.py                      # pin, scope, check, verdict, completion
  execcmd.py                    # cross-platform command runner + tree kill
  mutation.py                   # strict profile only
  skills.py                     # profile load/merge, sidecars, resolution, overlap
  preflight.py                  # profile + host checks, < 2 s
  installer.py                  # cf init interview + non-interactive flags
  adapters/{base,claude_code,codex,agentskills}.py
  templates/{lead.SKILL.md,planner.md,worker.md,verifier.md}
  builtin_skills/cf-criteria-discipline/SKILL.md
tests/v3/                       # all 3.0 tests; never imports plugins/councilflow
plugins/councilflow/            # 2.x, untouched
```

## 2. CLI

All verbs print one compact JSON object to stdout and use exit codes: `0` ok · `1` gate refused / invalid input · `2` environment problem (missing tool, unreadable file) · `3` run is `PAUSED`.

| Verb | Milestone | Effect |
| :--- | :--- | :--- |
| `cf start --task <text> --criteria <file> [--max-attempts 3] [--profile minimal\|standard\|strict]` | M1 | Create run dir, pin criteria, snapshot skills, write `host.json`, run preflight → `PLANNING` or `PAUSED` |
| `cf packet <run> --from <file>` | M1 | Validate packet (criteria must equal pin), bind `required_skills`, apply Planner-skip rule → `DISPATCH_WORKER` |
| `cf save-json <run> --kind report\|verdict\|plan\|slices --from <file>` | M1 | Validate and store a role output under its attempt name; invalid → `rejected/` |
| `cf check <run>` | M1 | Run criterion commands on the real tree → `check-aN.json` |
| `cf mutate <run>` | M5 | Strict profile: mutation probe → `mutation-aN.json` |
| `cf dispatch <run>` | M1 | Create nonce + file hashes → `dispatch-aN.json`, `DISPATCH_VERIFIER` |
| `cf next <run>` | M1 | Pointer-only status: `{state, attempt, next_action, paths[]}` |
| `cf retry <run>` | M1 | After FAIL, new attempt with `prior_failure` pointer; refuses at limit |
| `cf end <run> --outcome verified\|escalated\|abandoned` | M1 | `verified` only if all completion conditions hold (§4) |
| `cf pause <run> --reason <t> [--item <id>] [--offer <fix>]` | M3 | → `PAUSED`, record options |
| `cf resume <run> [--decision retry\|skip\|abort]` | M3 | Restore and print next action |
| `cf preflight [<run>]` | M3 | Run checks; inside a run, may pause it |
| `cf status [<run>]` | M1 | Human-readable summary (Lead may relay to Owner) |
| `cf init [--host h …] [--scope global\|repo] [--non-interactive --yes]` | M4 | Installer |
| `cf doctor` | M4 | Install health, < 2 s |
| `cf skills list\|explain <id>` | M4 | Show resolved skills per role and why |

## 3. Schemas (abridged; full JSON Schema files live in `councilflow/schemas/` from M1)

**`baseline.json`**
```json
{"schema":"cf3-baseline-1","run_id":"…","criteria":[{"id":"AC1","text":"…","command":"pytest -q tests/test_x.py","timeout":120}],
 "max_attempts":3,"profile":"standard","sha256":"<of canonical criteria+max_attempts>"}
```

**`run.json`**
```json
{"schema":"cf3-run-1","run_id":"…","status":"RUNNING|PAUSED|VERIFIED|ESCALATED|ABANDONED",
 "state":"PREFLIGHT|PLANNING|DISPATCH_WORKER|CHECK|DISPATCH_VERIFIER|…","attempt":1,
 "pause":{"reason":"…","item":"…","offer":"…","options":["retry","skip","abort"]},
 "active_slice":null,"gaps":[],"updated_at":"…"}
```

**`packet-aN.json`**
```json
{"schema":"cf3-packet-1","attempt":1,"objective":"…","writes":["src/x.py","tests/test_x.py"],
 "criteria_sha256":"<must equal baseline>","instructions":"…","prior_failure":null,
 "required_skills":[{"id":"karpathy-guidelines","path":"…/SKILL.md","delivery":"preload|path|inline","required":true}],
 "planner":"used|skipped"}
```

**`report-aN.json`** — `{"schema":"cf3-report-1","attempt":1,"changed_files":[…],"summary":"…","skills_read":[…],"evidence":{…},"blocker":null|{"kind":"tool_unavailable|wrong_criteria|scope|other","detail":"…"}}`. Must not contain verdict fields.

**`check-aN.json`** — per criterion `{id, command, exit_code, duration_s, stdout_tail, stderr_tail}`, plus `"independent": false`.

**`dispatch-aN.json`** — `{nonce, attempt, file_hashes:{path:sha256}, criteria_sha256, created_at}`.

**`verdict-aN.json`** — `{nonce, attempt, outcome:"PASS|FAIL", criteria:[{id, result:"pass|fail", basis}], command_meaningfulness:[{id, ok, note}], skill_notes:[…], evidence:{…}}`.

**`checkpoint.md`** — fixed sections: Task · Status/attempt · Last 3 events · Open issue · Next action · Key paths. Hard cap 2048 bytes; older events are dropped, never summarized by a model.

## 4. Invariants (each is a test in `tests/v3/`)

1. Packet `criteria_sha256` ≠ baseline → refused.
2. Verdict nonce ≠ dispatch nonce, or files changed since dispatch (hash mismatch) → refused, moved to `rejected/`.
3. A FAIL verdict sets `locked_outcome: FAIL` for that attempt; a second verdict for the same attempt is refused.
4. `end --outcome verified` requires: valid report; scope gate clean; every command criterion green in `check`; valid PASS verdict for the current attempt; every `required` skill acknowledged; every declared evidence key present; strict profile → mutation discriminates; Planner-skip still valid.
5. Retry at `attempt == max_attempts` → refused; only `end --outcome escalated` allowed.
6. Any write to a `cf`-owned file (`run.json`, `baseline.json`, `ledger.jsonl`, `dispatch-*`) not made by `cf` is detected by hash in the ledger and makes the run invalid (tamper-evident, not tamper-proof — D-10).
7. `PAUSED` preserves attempt, packet and evidence byte-for-byte; `resume --decision skip` on a `required` item is refused without `--override`.
8. `cf next` output never exceeds 1 KB and never includes file contents.
9. `checkpoint.md` ≤ 2048 bytes for any run size.
10. The test suite needs no network, no host, no third-party skill, and passes on Windows, Linux and macOS.

## 5. Cross-platform command execution

- Criterion commands run through the platform shell (`cmd.exe` on Windows, `/bin/sh` elsewhere); docs recommend project test runners or `python3`-free forms (`pytest`, `npm test`).
- Timeouts kill the whole tree: POSIX `start_new_session=True` + `killpg`, then a sweep of recorded descendant PIDs; Windows job object or `taskkill /T /F`.
- Tests use `sys.executable`, never a bare `python`.
