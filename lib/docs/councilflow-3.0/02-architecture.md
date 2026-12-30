# 02 — Target Architecture

## Design principles

1. **Boring council.** The skeleton is a small, predictable state machine. Cleverness lives in skills.
2. **Evidence over claims.** `verified` still needs independent evidence; the machinery to get it is smaller.
3. **Skills are data the workflow delivers**, not hard-wired agents and not something an agent must remember.
4. **Only the Lead speaks to the Owner.** Escalation only on risk or blockage.
5. **Pause, don't die.** A missing or broken tool pauses the run with a fix offer; it never silently degrades and never throws away finished work.
6. **State on disk, not in context.** Long runs survive through files and `cf resume`, not through a bigger Lead window.
7. **No core gate depends on a host hook.** Hooks are optional telemetry (Codex requires hook trust; Cursor has two hook schemas; Gemini differs again).
8. **The Lead dispatches everything.** No nested subagents in the core (Gemini CLI forbids them).
9. **CouncilFlow stays a skill, not a runtime.** `cf` records and checks; the host's own session and subagents do the work. `cf` never calls a model.
10. **Every gate names the failure it prevents** (table in §5). A gate without a named failure is removed.
11. **CouncilFlow controls the guarantees, not the methods.** Three layers:

| Layer | Owned by | Contents |
| :--- | :--- | :--- |
| 1 · Workflow integrity | CouncilFlow core | Criteria, state transitions, authority boundaries, evidence, verification, recovery |
| 2 · Intelligence | Replaceable (user/community) | Role implementations, skills, model choice, methodology |
| 3 · Host integration | Adapters | Claude Code, Codex, Cursor, Gemini CLI, OpenCode, future hosts |

A different Worker implementation, a new skill or a new host must never require changing Layer 1, and nothing in Layers 2–3 can gain authority that Layer 1 withholds (e.g. a custom Worker still cannot produce a verdict `cf` will accept).

---

## 1. Roles

| Role | Context | Does | Never |
| :--- | :--- | :--- | :--- |
| **Owner** | Human | Goal, constraints, skill choices, risk decisions, final acceptance | Relays messages between agents |
| **Lead** | Main session (resumable) | Pins criteria, runs `cf` transitions, dispatches roles, passes pointers, decides retry/escalate, talks to Owner, answers routine role questions on the Owner's behalf (see boundary below) | Writes Worker code, approves own work, edits `cf`-owned files, invents criteria, invents Owner decisions |
| **Planner** | Fresh subagent, optional | Decomposes, surfaces risks, drafts packet (and `slices.json` from M7) | Talks to Owner, implements, verifies |
| **Worker** | Fresh subagent per attempt | Implements the pinned packet inside its `writes` scope using the delivered skills; runs tests; reports | Edits criteria, issues verdicts |
| **Verifier** | Fresh subagent, independent | Reruns/inspects evidence, judges each criterion, judges whether commands are meaningful, emits nonce-bound verdict | Edits code, sees Planner history, passes against a failing check |

**Planner skip rule:** skip only when every criterion has a command *and* the packet names ≤ 3 files (configurable). The skip is recorded and re-checked at `end`.

**Boundary for the Lead answering on the Owner's behalf.** The Lead may answer a role's question only from what is already on record: the task text, pinned criteria, the packet, the skill profile, or an earlier Owner answer in this run's ledger. Every such answer is written to `ledger.jsonl` as `lead_answer` with the source it relied on. If no recorded source covers the question, it is an Owner decision and the Lead escalates — it never fills the gap with its own preference.

**Escalation to the Owner happens only when:**
1. a preflight or mid-run tool/plugin failure pauses the run;
2. a scope violation or wrong-criteria blocker appears;
3. the attempt limit (default 3) is exhausted;
4. an irreversible or high-risk action is needed that the criteria don't already authorize (destructive migration, external publish, auth/security boundary, secrets).

## 2. Lifecycle state machine

```text
 cf start ─► PREFLIGHT ──ok──────────────► PLANNING ──(skip rule)──┐
                 │                            │                    │
                 │ required item missing      ▼ cf packet          │
                 ▼                       DISPATCH_WORKER ◄─────────┘
              PAUSED ◄────────────────────────┤  ▲
   (Owner: retry | skip | abort)  tool fails  │  │ attempt < max
                 │ cf resume                  ▼  │
                 └──────────────────────► CHECK (commands, real tree)
                                              │  [mutation_probe: + MUTATION]
                                              ▼
                                       DISPATCH_VERIFIER (nonce)
                                         │            │
                                      PASS          FAIL ─► RETRY ─┘
                                         │            └─► attempt == max ─► ESCALATED
                                         ▼
                                     VERIFIED            (Owner abort anywhere ─► ABANDONED)
```

After `VERIFIED` the run enters `FINALIZE` (Lead re-indexes the project and runs the architecture review in report-only mode — `12-owner-additions.md` OD-1), then `CLOSED`. Terminal: `CLOSED` (verified), `ESCALATED`, `ABANDONED`. `PAUSED` is not terminal and preserves the attempt number and all evidence.

## 3. Run directory

`.councilflow/lib/runs/NNN_YYYY-MM-DD_HHMM_<slug>/` with one sub-folder per role (`cf/`, `lead/`, `planner/`, `worker/`, `verifier/`) — layout and naming in `12-owner-additions.md` OD-2. The table below uses **logical names** (`packet-aN.json` …); their physical paths follow the OD-2 mapping (`packet-aN` → `lead/PACKET-N.json`, `report-aN` → `worker/REPORT-N.json`, `verdict-aN` → `verifier/VERDICT-N.json`, `check/dispatch/mutation-aN` and the start/host/skills snapshots → `cf/…`). Exact schemas in `05-spec.md`.

| File | Written by | Purpose |
| :--- | :--- | :--- |
| `run.json` | `cf` only | Status, attempt, current step, pause reason/options, active slice |
| `baseline.json` | `cf start` | Pinned criteria + `max_attempts` + SHA-256 |
| `start-snapshot.json` | `cf start` | Repo state before any role ran: root, HEAD, branch, index fingerprint + differing index entries, every file already differing from HEAD (tracked-modified, staged, untracked) with its hash, ignored paths by name. Scope boundary in `05-spec.md §3` |
| `start-files/` | `cf start` | Content of the already-dirty files, named by hash (size-capped), so the Owner's own uncommitted work can be told apart and, if ever needed, restored |
| `skills-snapshot.json` | `cf start` | Frozen copy of the resolved skill profile for this run |
| `host.json` | `cf start` | Host capability descriptor from the adapter (what this host can do) |
| `packet-aN.json` | Lead/Planner via `cf packet` | Objective, `writes`, criteria (must match pin), `required_skills` |
| `report-aN.json` | Worker via `cf save-json` | `changed_files`, summary, `skills_read`, blockers — no verdict fields |
| `check-aN.json` | `cf check` | Command results on the real tree, `independent: false` |
| `mutation-aN.json` | `cf mutate` | Only when `mutation_probe` is on |
| `dispatch-aN.json` | `cf dispatch` | Verifier nonce hash + file hashes |
| `verdict-aN.json` | Verifier via `cf save-json` | Per-criterion result + basis, echoes nonce |
| `outbox/` | Worker and Verifier | JSON they write for `cf save-json`; never hashed, consumed and deleted on save. From 3.1, `cf verify` flags any PACKET/REPORT/VERDICT-like file in a role folder that `cf` did not write (orphan check) |
| `ledger.jsonl` | `cf` only | Append-only events, `source: cf` |
| `checkpoint.md` | `cf` on every transition | ≤ 2 KB handoff for a fresh Lead |
| `rejected/` | `cf` | Invalid or superseded artifacts, kept for audit |
| `.lock` | `cf` | Run lock held during every state-changing verb |

**Writes are transactional and serialized.** Single-file writes go to a temp file, are fsynced and renamed (`os.replace`); a transition that changes several files plus the ledger uses the write-ahead commit protocol in `05-spec.md §5a`, so a crash at any point recovers to either the old or the new state, never a mix. Every state-changing verb takes the run lock first (`O_CREAT|O_EXCL` lock file with PID + timestamp; a lock whose PID is gone is reported, not silently stolen — `cf status` shows it and `cf resume --break-lock` clears it). Read-only verbs (`next`, `status`) don't lock. This prevents two Lead sessions, or a crashed half-write, from corrupting `run.json`.

## 4. Pause, resume, and mid-run failure

**Preflight (`cf preflight`, automatic in `cf start`).** Checks only what the active profile and host descriptor declare: skill files present, declared CLIs on PATH, declared MCP servers configured. Local checks only, no model calls, target < 2 s. This is the Owner's "check availability before work" idea at a cost low enough to always run.

- Required item missing → `PAUSED` with options `retry` (after fixing), `skip` (continue without it, recorded as a gap — refused for items marked `required` unless the Owner explicitly overrides), `abort`.
- Optional item missing → recorded gap, continue.

**Mid-run failure.** When a role reports `blocker_kind: "tool_unavailable"` (or the Lead sees an MCP/CLI error):
1. Lead runs `cf pause <run> --reason … --item <id> --offer "<fix>"`. State flips to `PAUSED`; attempt, packet and evidence are untouched.
2. Lead tells the Owner **once**: what failed, the proposed fix, and the choice — retry, continue without it, or abort.
3. `cf resume <run> --decision retry|skip|abort` restores from `run.json` + `checkpoint.md` and prints the exact next action. Completed attempts are never re-run.
4. The run never pretends a skipped skill was applied: `skip` is written into the ledger and shown in the final summary.

### Recovery contract (what happens to work in flight)

An attempt is in exactly one of three conditions when a pause happens:

| Condition | Meaning | On `resume --decision retry` |
| :--- | :--- | :--- |
| **Not started** | Paused in `PREFLIGHT`/`PLANNING`, or before the Worker was dispatched | Continue from the same step; same attempt number |
| **Completed** | The role returned a valid artifact (`report-aN`, `verdict-aN`) | Never re-run; continue to the next step |
| **Interrupted** | A role was dispatched but returned no valid artifact (crash, tool died mid-edit) | See below |

**Interrupted Worker.** `cf pause` records `interrupted: {role, attempt, tree_state_id}` where `tree_state_id` hashes the tree relative to `start-snapshot.json`. The half-finished edits stay on disk; nothing is reset automatically (resetting could destroy useful work or the Owner's own edits). On resume the Owner chooses:
- `retry` (default) — the interrupted attempt is closed as `interrupted` and a **fresh Worker** starts the next attempt number, with a `partial_state` pointer listing the files changed since start. The same Worker is never "continued": host sessions can't be relied on to survive.
- `retry --reset` — `cf` puts back only the files listed in the run's packets, then a fresh Worker starts. The Owner may work in the same folder, so everything else stays as it is, in the tree and in the index:
  1. **copy:** every file about to change, and the index, goes to `<run>/reset/<n>/` first;
  2. **working tree:** each of those files goes back to its start content (start-HEAD content, or the stored `start-files/` copy for files that were already dirty). A listed file that git ignored at the start is left alone: `cf` holds no start content for it;
  3. **index entries:** the start entries of those files are fed to `git update-index --index-info` and compared again; other staged files stay staged;
  4. **HEAD/branch:** if `head_moved`, refuse — `cf` does not rewrite history; it prints the exact commands (`git switch <branch>` / `git reset --soft <start head>`) for the Owner to run, then `--reset` again.
  The result lists `restored`, `copy` and `left_alone`. Refused, with the paths/entries listed, if any start content or saved blob is unavailable. Never partially applied: a failure halfway puts the tree and the index back. `cf end --outcome escalated|abandoned --reset` does the same when the run is given up.

An interrupted attempt **counts** toward `max_attempts` (it consumed a Worker), but the Owner may raise the limit by one at resume with `--extra-attempt`, recorded in the ledger. **Interrupted Verifier:** the dispatch nonce is voided and a new dispatch is created; the Worker's report stands.

**External side effects** (deploys, API calls, migrations, emails) cannot be undone by `cf`. Packets mark such steps `side_effect: true`; the report must say whether each one ran. If a role is interrupted after a side-effecting step might have started, resume is refused until the Owner states what actually happened (`--side-effects done|not-done|unknown`); `unknown` escalates instead of retrying.

**Skipping a required item** needs `cf resume --decision skip --override`; without `--override` the skip is refused. What an override authorizes, exactly:
- the original profile and `skills-snapshot.json` stay **unchanged** — the run never rewrites its own configuration;
- `run.json.overrides` records `{item, kind: skill|tool|mcp, status: "skipped_with_owner_override", reason, at, attempt}`;
- **only that item's** requirements are waived — its acknowledgement, its evidence keys, its tool presence. Nothing else is;
- **never waivable:** criteria pin, start snapshot and scope gate, command checks, independent Verifier PASS with meaningfulness assessment, nonce, attempt limit, ledger integrity;
- the final summary and `cf status` lead with a **"Degraded guarantees"** list naming each override and what it removed (e.g. "browser-verification skipped: no rendered-UI evidence checked").
An override is per run; the next run starts from the unchanged profile.

## 5. Gate table (anti-bloat rule)

| Gate | Failure it prevents | Status |
| :--- | :--- | :--- |
| Criteria pin (`baseline.json` SHA-256) | Worker or retry silently dropping/weakening criteria | Kept |
| `check-aN.json` with `independent: false` | Treating exit-0 as Verifier approval | Kept |
| Nonce + file hashes (`dispatch-aN.json`) | Stale, hand-written or cross-attempt verdicts (binds to the dispatch, not to a host identity); edits after verification | Kept |
| `locked_outcome: "FAIL"` | Re-dispatching Verifiers to shop for PASS | Kept |
| Start snapshot (`start-snapshot.json`) | Misattributing the Owner's pre-existing uncommitted, staged or untracked work to the Worker (or hiding the Worker's edit inside an already-dirty file) | Kept |
| Scope gate (`writes` vs. changes **since the start snapshot**) | Unrequested edits outside scope, caught from the tree not self-report | Kept; compares the current tree to `start-snapshot.json`, not to HEAD. Already-dirty files count only if their hash changed. Case-alias and submodule special cases leave the default path (submodules: refuse to start) |
| Command-meaningfulness assessment | Tautological criterion commands passing without proving anything — the cheap default defence now that the mutation probe is opt-in | **New** in default path |
| Attempt limit | Unbounded retries and spend | Kept |
| Planner-skip re-check at `end` | Skipping planning on a task that grew | Kept |
| Required-skill delivery (`required_skills` in packet, `skills_read` in report) | Agent "forgetting" a chosen skill; Owner copy-pasting skill names | **New** |
| Skill evidence keys (only if a skill's sidecar declares them) | A skill whose method requires an artifact (e.g. screenshot) silently skipped | **New**, opt-in per skill |
| Preflight + `PAUSED` + `cf resume` | Losing an hour of work, or silent degradation, when a tool breaks | **New** |
| `checkpoint.md` ≤ 2 KB | Lead context rot on long runs; slow recovery after compaction | **New** |
| Mutation probe | Tautological commands; test-only changes | **Demoted** to opt-in `mutation_probe` (independent of pinning) |
| Skill hash-pinning | Supply-chain drift of skill files | **Demoted** to opt-in `strict_pins` (independent of mutation) |
| Ledger hash chain | Silent edits to `cf`-owned files between verbs | **New**; tamper-evident only (see `05-spec.md §5`) |
| Atomic writes + run lock | Corrupted state from a crash mid-write or two Lead sessions on one run | **New** |
| 20 category agent files | — | **Removed**: 4 role templates + packet injection |
| Mandatory Headroom hook gate | — | **Removed**: optional `context` plugin |
| `capability_application` in verdicts | — | **Removed** from core; a skill may require evidence keys instead |

## 6. Long runs without context rot

1. **Pointer-only Lead loop.** `cf next` returns paths and a ≤ 5-line status, never diffs, logs or file bodies.
2. **Fresh role contexts.** Planner, Worker and Verifier start clean with only the packet and evidence paths.
3. **Rolling `checkpoint.md`.** Rewritten on every transition (and at least every ~20 minutes). A compacted or restarted Lead runs `cf resume <run>` and continues without re-reading old attempts.
4. **Model per role.** The adapter lets the profile set models: e.g. Lead on a strong model (Opus) because it lives longest; Planner/Worker on a cheaper standard model (Sonnet) because their jobs are deliberately simple; Verifier strong. These are profile defaults, not core rules.
5. **Optional `context` plugin slot.** Headroom (or any compressor) registers as a `context` plugin for the Lead. The core never blocks on it. An Owner who wants it on every run marks it `required` in their own profile — then preflight enforces it *for that user only*. It becomes a recommended default only after the M8 benchmark shows a CPAT win.

## 7. Deliberately not in core

Parallel Workers · mandatory compression · category/pixel/fullstack agents · ADHD nested-subagent planner · dashboard · any process that can control or run the workflow on its own · any model call from `cf`.
