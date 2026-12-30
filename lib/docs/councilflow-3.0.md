# CouncilFlow 3.0 contract

CouncilFlow is an installable agent workflow skill. It makes a coding agent prove a change before calling it done. Four
roles do the work: **Lead, Planner, Worker, Verifier**. A small stdlib-Python state machine, `cf`, records every step
and refuses steps that lack evidence. CouncilFlow uses the host's own models, tools, permissions and subagents. It is
not a standalone agent, runtime, provider or service, and `cf` never calls a model.

Exact verbs, schemas and invariants: [`councilflow-3.0/05-spec.md`](councilflow-3.0/05-spec.md). Design and the reason
behind each gate: [`councilflow-3.0/02-architecture.md`](councilflow-3.0/02-architecture.md). Skills and installer:
[`councilflow-3.0/03-skills-and-installer.md`](councilflow-3.0/03-skills-and-installer.md).

## Roles

| Role | Does | Never |
| :--- | :--- | :--- |
| Lead | The main session. Pins the Owner's acceptance criteria, drives `cf`, dispatches every role, talks to the Owner | edits code; calls a run verified without `cf end` accepting it |
| Planner | Turns the task into one Worker packet draft. Optional, except where `cf` requires it (more than 3 files, or a criterion without a command) | implements |
| Worker | A fresh instance per attempt. Implements the packet, runs its tests, returns a JSON report | approves its own work |
| Verifier | A fresh instance per dispatch. Checks the change against the pinned criteria with real evidence. Returns PASS or FAIL with a one-time nonce, plus a meaningfulness judgement for every criterion command | edits code |

## Lifecycle

`cf start` → `PLANNING` → `cf packet` → Worker → `cf save-json --kind report` → `cf check` → [`cf mutate`] →
`cf dispatch` → Verifier → `cf save-json --kind verdict` → `PASSED` or `FAILED` → `cf end --outcome verified`, or
`cf retry` (at most `max_attempts`, default 3) and then `escalated`. A `PASSED` run that `cf end` refuses, for example
because of a file outside the packet's `writes`, can also be retried. After `verified`, an optional report-only
`cf finalize` stage closes the run. Any verb may pause the run (exit code 3) when a required tool, skill or MCP server
is missing. `cf resume --decision retry|skip|abort` continues it; `retry` is refused while the item is still missing.

A run lives in `.councilflow/lib/runs/NNN_YYYY-MM-DD_HHMM_<slug>/`, with one folder per role. `checkpoint.md`
(2 KB or less) lets a fresh Lead session continue from `cf next` alone. `cf` adds `.councilflow/.gitignore`, so run
records stay out of your commits; a repo skills profile stays visible.

## Modes (3.1, [`14-think-exec-read.md`](councilflow-3.0/14-think-exec-read.md))

The names below are the plugin's. `src/install.py` installs them as `/cf-think`, `/cf-exec` and `/cf-read`.

- `/cf:think` (Lead + Planner): brainstorm, then save notes or write an executable `cf3-spec-1`.
- `/cf:exec <spec>` (Lead + Worker + Verifier): runs the spec end to end without asking the Owner anything.
- `/cf:read <spec>` (Lead + Verifier): a read-only review. It ends `reviewed`, never `verified`.

Every role returns `issues` and `findings`. `cf lessons` turns the issues into the Lead's "fix it?" list. Findings feed a
cache that roles read first; it is advice, never evidence. With a `stack` key, the profile requires Headroom + Kompress
and ponytail before any role runs (`cf stack --fix`). `cf skills add` adapts a third-party skill to CouncilFlow and
adds it to the global library, and the Planner puts library skills into a spec.

## What `cf end --outcome verified` requires

- The pinned criteria are unchanged (`baseline.json` SHA-256).
- Files changed since the start snapshot are only those the packet declared in `writes`. Changes come from git and the disk, never from a report.
- Every criterion command passed in `cf check`, on files that did not change while it ran.
- Every file the packet lists can be committed: git doesn't ignore it, and it isn't inside another git repository.
- A PASS verdict for this attempt, bound to its dispatch nonce, with no file changed since dispatch. Every command criterion is judged meaningful, and none would pass without the change.
- No earlier FAIL verdict for this attempt (`locked_outcome`).
- Every required skill is acknowledged in `skills_read`, and every evidence key declared by a required skill is present.
- With `skill_verification: verifier`: one assessment per required skill, none `followed: "no"`.
- With `strict_pins`: skill files unchanged since start.
- With `mutation_probe`: every criterion command fails once the change is reverted (`cf mutate`).
- The decision to skip the Planner still holds.
- The ledger hash chain is intact.

## Settings

| Setting | Default | `strict` preset | Effect |
| :--- | :--- | :--- | :--- |
| `mutation_probe` | off | on | Run each command against a copy of the repo with the change reverted. Every command must fail there |
| `strict_pins` | off | on | Hash skill files at start. A changed skill blocks `verified` |
| `skill_verification` | `evidence` | `evidence` | `verifier`: the Verifier must also assess each required skill |

Profiles: `~/.councilflow/skills-profile.json` (global) and `.councilflow/skills-profile.json` (repo, wins). Written by
`cf init`; inspect with `cf doctor` and `cf skills list|explain`.

## Trust boundaries (what the gates do not prevent)

- The gates catch mistakes, stale or mismatched records, and roles skipping steps. They do **not** stop a malicious Lead or a person who edits files and recomputes hashes. The ledger is tamper-evident between `cf` verbs, not tamper-proof (spec §5).
- `skills_read` means a skill was **delivered and acknowledged**. It does not mean the skill was applied. Only declared evidence keys, or a Verifier assessment, are checked.
- Criterion commands run unsandboxed with the user's permissions, in the repo and, for `cf mutate`, in a temporary copy.
- The nonce binds a verdict to one dispatch; it does not authenticate which agent or process submitted it.
- The meaningfulness judgement is the Verifier's opinion. Only `mutation_probe` checks it mechanically.

## Hosts

| Host | Status | Evidence |
| :--- | :--- | :--- |
| Claude Code (Windows) | Supported | Recorded live runs; unit and crash suites |
| Claude Code (Linux, macOS) | Supported for `cf` and install; no live host run recorded | CI on ubuntu and macOS runs the full suite, including install from the release zip |
| Codex CLI | Experimental (adapter after 3.0.0) | Adapter tests; three live runs reached check/dispatch but none ended `verified`. Limits: no skill preload, no per-agent sandbox (read-only roles are read-only by contract and hash gates) |
| Cursor, Gemini CLI, OpenCode | Not supported | No adapter |
