# CouncilFlow

> [!IMPORTANT]
> **CouncilFlow is migrating to [Cupid.js](https://github.com/luvhscupid/cupid.js).**
> This is CouncilFlow's final update. New work now happens in Cupid.js, a Claude Code plugin
> with the same core idea: separate roles, and nothing counts as done without evidence.
>
> Moving is optional, and your agent can do it for you. Paste this in Claude Code:
>
> ```
> Read https://raw.githubusercontent.com/luvhscupid/CouncilFlow/main/MIGRATE.md and move me to Cupid.js.
> ```
>
> Staying? CouncilFlow keeps working as it is, without new features or fixes. Tell your agent
> "keep CouncilFlow" and it stops reminding you. The steps are in [MIGRATE.md](MIGRATE.md).

AI coding agents tend to grade their own work. CouncilFlow is an installable **agent
workflow skill** that stops that: every change goes through separate roles, and a change
is only called done when an independent check has real evidence behind it. It uses your
agent's own models, tools and subagents. It is not a standalone AI application, assistant,
runtime, provider, or service.

CouncilFlow has four roles (**Lead, Planner, Worker, Verifier**) driven by
`cf`, a small stdlib-Python state machine that records every step and refuses steps without
evidence. The full contract is [docs/councilflow-3.0.md](lib/docs/councilflow-3.0.md).

## In two minutes

You ask for a coding change. The **Lead** (your main session) pins the acceptance
criteria and has a **Planner** prepare the work when the task needs one. A fresh
**Worker** implements it, `cf check` reruns the criterion commands, and an independent
**Verifier** judges the change with real evidence. `cf end --outcome verified` is
refused unless the run folder proves every step. A missing tool pauses the run, and you
decide whether to retry, skip or abort. A failed attempt is retried, up to three attempts in all, then
escalates to you.

| Term | Meaning |
| --- | --- |
| Lead | The main session. Pins criteria, drives `cf`, dispatches every role, talks to you. |
| Planner | Prepares the Worker's packet. Required when more than 3 files change or a criterion has no command. |
| Worker | A fresh instance per attempt. Implements the packet; never approves its own work. |
| Verifier | Judges independently of the Worker's reasoning. A one-time nonce binds its verdict to that dispatch; it does not authenticate which agent submitted it. |
| Skills profile | Which installed skills each role gets. Required skills are delivered and must be acknowledged. |

The gates catch mistakes, stale records and skipped steps. They do not stop a malicious
Lead; the trust boundaries are in the contract.

### Install (Claude Code)

You need git and Python 3.11 or newer. Clone this repository into a folder you will keep (the installed command runs
from it), then run the installer inside your own project (`python3` on macOS and Linux, `python` on Windows):

```sh
git clone https://github.com/luvhscupid/CouncilFlow.git ~/councilflow
cd <your project>
python3 ~/councilflow/src/install.py      # interview: skills per role, strictness, host files
```

Start a new Claude Code session and ask `/councilflow <task>`. To plan first, use `/cf-think`, then `/cf-exec <spec>`;
`/cf-read <spec>` only reviews. To update, run `git pull` in the folder, then
`~/.councilflow/cmd/cf adapter install --host claude-code`.

The `councilflow-3.0.0.zip` on GitHub Releases is older than this page: it has none of the `/cf-*` commands or later fixes.

The installer puts the `cf` command in `~/.councilflow/cmd/`. Run `~/.councilflow/cmd/cf doctor` to check the
install and `~/.councilflow/cmd/cf skills list` to see what each role gets.

## Start here

| If you want to... | Read |
| --- | --- |
| Use or understand CouncilFlow | [docs/councilflow-3.0.md](lib/docs/councilflow-3.0.md) |
| See the Owner decisions behind 3.0 | [docs/decisions/ADR-002-councilflow-3.0.md](lib/docs/decisions/ADR-002-councilflow-3.0.md) |
| Look up a term (Pin, Nonce, ...) | [Glossary](#glossary) below |

## Why it exists

Coding agents are easy to over-trust. CouncilFlow keeps acceptance criteria separate
from the implementation, requires independent verification, and records every step
as structured evidence, so a claimed result can be checked.

## Testing

Product checks use only Python 3.11 or newer with the standard library:

```sh
python3 -m unittest discover -s src/tests -v    # cf, gates, crash recovery, skills, installer, release zip
```

## Glossary

| Term | Plain meaning |
| --- | --- |
| Owner | You: the person who gives the task and makes the decisions. |
| UNVERIFIED | No evidence either way. It is not a pass. |
| Pin | The SHA-256 of the canonical criteria; every packet and retry must match it. |
| Nonce | A one-time value the Verifier echoes, binding its verdict to that dispatch. |
