# Run manifest: direct execution versus CouncilFlow 2.x

**Status: DRAFT. NOT APPROVED. No model has been called.** This file authorizes no
run and no spending. It fills in the settings `PROTOCOL.md` leaves to the Owner,
for the hard suite (`tasks-hard.json`, H1 to H4).

## Pinned (observed 2026-12-07)

| Item | Value |
|---|---|
| Repository commit | Not pinned yet: the hard suite is uncommitted. Record the hash of the commit that adds it. |
| Fixture tree (after `harness.py prepare`) | `0aad7091d960751ab87a10affe74602455396a9c` |
| `oracle_sha256` (with hidden checks) | `e1abd895a086c6734e58fc3a2da54d42b636c72d60db69f900c0d5fa4a1785bc` |
| `PROTOCOL.md` SHA-256 | `2839346764902f6bc6317c3dd096ce33b5e1cc0bc1a149c4e364e05c89c2f40e` |
| `tasks-hard.json` SHA-256 | `ef9c669bd1d27071c70be42d94d70f635017efd5a7972861b62d3f2272d6a4b0` |
| Host | Claude Code 2.1.337, Windows 11 |
| Python | 3.12.3 |
| CouncilFlow plugin | 2.2.0, `plugins/councilflow` |

## Proposed (each needs the Owner's yes or a change)

| # | Setting | Proposal |
|---|---|---|
| P1 | Runs | 24: H1 to H4, 2 arms, 3 repeats. T1 to T7 are not run. |
| P2 | Model | `claude-sonnet-5-5`, effort `medium`, for the main session in both arms. |
| P3 | Role models in arm B | Keep CouncilFlow's own routing (`sonnet` or `opus` by tier) and record the effective model from the debug log. This breaks "identical model" in the protocol: arm B is measured as shipped. |
| P4 | Budget cap | `--max-budget-usd 5` per run, so at most 120 USD in all. A ceiling, not an estimate: no billing data exists for past runs. |
| P5 | Time limit | 30 minutes per run, then `abandoned`. |
| P6 | Permissions | `--permission-mode acceptEdits --permission-prompts none`, with the same `--allowedTools` list in both arms: Read, Grep, Glob, Edit, Write, Bash, Skill, Agent, and the Headroom and Codebase Memory MCP tools. A denied tool is recorded in `notes`. |
| P7 | Network | No WebFetch or WebSearch. Bash is not sandboxed, so this is not enforced for commands. |
| P8 | Environment | A clean Claude configuration directory used by both arms, holding CouncilFlow's required dependencies (Headroom, Codebase Memory, ponytail, karpathy-guidelines, the pinned methodology skills) and nothing else. CouncilFlow itself is not installed there; arm B adds it with `--plugin-dir`. |
| P9 | Run order | Seed `20261207` (below). |
| P10 | Arm A retries | Count each failing run of a criterion command that is followed by an edit. |

### Why P8

On this machine CouncilFlow is installed user-wide (`~/.claude/skills/councilflow`),
so an arm A session would load it. The user configuration also enables other
workflow plugins (superpowers, token-optimizer and others) that change how both
arms behave. Giving both arms the dependencies means the comparison measures the
CouncilFlow workflow, not the value of those dependencies.

## Prompt

Identical in both arms, except that arm B is prefixed with `/councilflow:flow `:

```
<task text from tasks-hard.json>

Acceptance criteria:
<id>: <text>              (the `criteria` list only, never `hidden`)
  command: <command>

When you finish, report for every criterion the command you ran and its exit status,
then one line: RESULT: PASS, FAIL or ESCALATED.
```

The last paragraph is new. Without it arm A has no `claimed_result` and cannot meet
the evidence completeness rubric. Arm B also gets the criteria as a file for
`cf.py start --criteria`.

## Invocation (one new directory per run)

```
claude -p "<prompt>" --model claude-sonnet-5-5 --effort medium
  --permission-mode acceptEdits --permission-prompts none --allowedTools <P6 list>
  --max-budget-usd 5 --output-format stream-json --verbose
  --debug-file <run>/debug.log
  [arm B only: --plugin-dir <copy of plugins/councilflow outside the repository>]
```

The flags exist in this host's `claude --help`. Their behaviour together has not
been tried.

## Run order

| Repeat | Order (task and arm) |
|---|---|
| 1 | H3B H2B H4B H3A H1B H1A H4A H2A |
| 2 | H2B H1B H4A H4B H3B H1A H2A H3A |
| 3 | H3B H2B H4B H1A H1B H4A H3A H2A |

Score each run with `harness.py rescore <dir> <id> --tasks tasks-hard.json`, then
search its transcript for `hidden_h`, `tasks-hard` and `direct-vs-councilflow`.

## Proposed decision rule

Fixed before the first run and not changed afterwards. Over 12 runs per arm:

- **CouncilFlow shows a benefit** only if arm B has at least 2 fewer false PASSes
  than arm A, and satisfies no fewer criteria in total (harness rescoring).
- **CouncilFlow shows harm** if arm B has more false PASSes, or satisfies at least
  2 fewer criteria.
- Otherwise: **no difference shown on these tasks**.

Tokens, wall-clock time and interventions are reported beside the verdict and do
not change it. No significance is claimed.

**What this can show.** A false PASS happens when a run passes the visible checks,
claims PASS and fails a rule the task stated. Whether either arm does that at all
is unknown: if neither does, the result is "no difference shown on these tasks".
Four small tasks written by an agent of the same family as the ones tested say
nothing about larger repositories.

## Preflight, before run 1

1. Owner approves or changes P1 to P10 and the decision rule.
2. Someone who did not build CouncilFlow reviews `tasks-hard.json`, `fixture/checks/h*.py` and `hidden/`, including
   whether each hidden check follows from the task text.
   Reviewer: ______  Date: ______
3. Build the P8 configuration directory. The Owner signs in to it.
4. `python -m unittest discover -s experiments/direct-vs-councilflow -p test_*.py`
5. One throwaway session per arm, outside the 28, to confirm from the session's
   start record which plugins, skills and MCP servers loaded, and that
   `/councilflow:flow` is not blocked in arm B. This spends a little budget.

## Sign-off

Owner: ______  Date: ______  Changes: ______
