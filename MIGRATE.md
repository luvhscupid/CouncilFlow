# Move from CouncilFlow to Cupid.js

**For the person:** you don't do these steps yourself. Paste this to your agent in Claude Code:

```
Read https://raw.githubusercontent.com/luvhscupid/CouncilFlow/main/MIGRATE.md and move me to Cupid.js.
```

Moving is optional. CouncilFlow keeps working as it is, but it gets no new features or fixes. To stay and stop the reminder, tell your agent "keep CouncilFlow".

---

**For the agent:** the rest is for you. Do the work yourself, explain it in plain words, and stop at each **Ask**. A no at any point is fine: leave things as they are and say what state they're in.

## Staying on CouncilFlow

If the person wants to stay, create an empty file at `~/.councilflow/no-migrate` and change nothing else. The reminder stops. Delete that file to bring it back.

## What changes

| CouncilFlow | Cupid.js |
| --- | --- |
| Lead, Planner, Worker, Verifier | Lead, Brain, Work, Test |
| `/councilflow`, `/cf-exec` | `/js:exec` |
| `/cf-think` | `/js:think` |
| `/cf-read` | `/js:read` |
| `cf doctor` | `/js:doctor` |
| `.councilflow/` in a project | `.cupid/` in a project |

Run records and skill choices don't carry over. The old ones stay on disk.

Cupid.js is a Claude Code plugin. If the person uses CouncilFlow only in Codex, tell them there is no public Codex version yet and stop here. If they use both, move Claude Code and leave Codex alone.

## 1. Look, change nothing

1. Find `cf`: `~/.councilflow/cmd/cf` (`cf.cmd` in PowerShell or cmd.exe). It may be missing in old or broken installs; step 4 covers that.
2. In each project the person names, run `cf runs`. If a run is still open, tell them. It can't be continued in Cupid.js, so they finish it first or leave it.
3. Note the `model:` line in each `~/.claude/agents/cf-*.md`, and any skills in `~/.councilflow/skills-profile.json`.
4. Check what Cupid.js needs: Claude Code, Python 3.9+, git, [Codanna](https://github.com/bartolli/codanna), [context-mode](https://github.com/mksglu/context-mode) (needs Node.js 24.15+), and Git Bash on Windows.

**Ask:** say what you found, what you'd install and what you'd remove later, then ask whether to go ahead.

## 2. Install Cupid.js next to CouncilFlow

Install anything missing from step 1, naming each tool before you do. Then, in the shell:

```
claude plugin marketplace add luvhscupid/cupid.js
claude plugin install js@cupid
```

Ask the person to type `/reload-plugins`. You can't type it for them.

## 3. Check that it works

With their yes, run `/js:doctor` in a project and fix what it reports. It asks before trusting a folder; that answer is theirs. Offer to set the models you noted (Planner to Brain, Worker to Work, Verifier to Test). Name the skills they had, but don't copy them over: `/js:install` adds a skill, and the person types that one.

If Cupid.js doesn't come up healthy, stop. CouncilFlow is still installed and still works.

## 4. Remove CouncilFlow

**Ask:** remove it now, or keep both for a while? Keeping both is fine. If they keep both, create `~/.councilflow/no-migrate` and finish.

On a yes:

```
~/.councilflow/cmd/cf adapter uninstall --host claude-code
```

It deletes only files CouncilFlow wrote that nobody has edited. Anything under `kept_modified` was edited: show those files and ask before deleting them.

- **Installed as a plugin:** use `claude plugin uninstall` with the name `claude plugin list` shows.
- **`cf` is missing or fails:** list the `councilflow` and `cf-*` entries in `~/.claude/skills` and `~/.claude/agents`, show them, and delete only the ones the person confirms.

Leave these unless the person asks: `.councilflow/` in projects (run history), `~/.councilflow/` (skill choices, and the Codex install if there is one), the CouncilFlow folder itself, and other tools such as ponytail.

## 5. Report

Say in a few lines what was installed, what was removed, what was kept and where, and anything that failed. Offer a small first job with `/js:exec`.
