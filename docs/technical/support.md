# Support, install and upgrade (2.2.0)

This page states what the 2.x Claude Code plugin supports, how to install it from this repository,
how to move from an earlier 2.x install, and what it does not do. The plugin version is the
`version` field of `plugins/councilflow/.claude-plugin/plugin.json`: `2.2.0`. Release contents and
checks are in [RELEASE.md](../../RELEASE.md).

## Supported platforms

Windows is the only supported platform (Owner decision D-09). The test suite runs on Windows, and
the CI job in `.github/workflows/verify-portable-release.yml` targets `windows-latest`. That job has
not been run remotely for this release, so this page claims only the local Windows runs.

Linux and macOS are not supported or tested. POSIX code paths exist in `cf.py` (for example the
process-group kill on timeout), but nothing here claims they work.

Requirements:

- `python` on PATH. The plugin's hook (`hooks/toollog.py`) and every `cf.py` call use it. Without
  the hook no Lead `headroom_compress` call is logged, so `cf.py resolve --role worker` stays
  blocked. The standard-library tests need Python 3.11 or newer.
- `claude` (Claude Code) to load the plugin.
- `cmd.exe` as the shell. Criterion `command` strings run through the platform shell, so on Windows
  single quotes do not group arguments.
- For `cf.py route`: the `semantic-router` and `fastembed` packages, at the versions pinned in the CI
  workflow. The router has no fallback engine.

## Install

There is no marketplace file in this repository (no `.claude-plugin/` at the repository root), so
there is no `claude plugin install` path. Two ways are documented, and both load the plugin for the
current Claude Code session only.

From a checkout of this repository:

```sh
claude --plugin-dir plugins/councilflow
```

From the release archive, for use in another repository: extract
`dist/councilflow-claude-plugin.zip` into a directory (its root holds `.claude-plugin/plugin.json`,
`agents/`, `skills/` and `hooks/`), start Claude Code in that other repository with
`claude --plugin-dir <extracted directory>`, then run `/councilflow:flow <task>`.

The sidecar `dist/councilflow-claude-plugin.zip.sha256` holds the archive's SHA-256.
`python reports/2x-upgrade/checks/r3_build.py` rebuilds the archive twice and compares both builds
with the committed zip and sidecar. `tests/test_claude_plugin.py` copies the plugin to a cache-style
directory and runs `cf.py` from there. The earlier plugin documentation also listed
`claude plugin validate plugins/councilflow` as a check; this release did not rerun it.

## Fewer permission prompts (optional)

Every `cf.py` call is a Bash command, so Claude Code asks before each one unless a rule allows it.
To allow them, add a rule with the full path of the installed `cf.py` to your own settings
(`.claude/settings.local.json` in the repository, or `~/.claude/settings.json` for every project).
`${CLAUDE_SKILL_DIR}` is not expanded there, so write the real path, the one Claude Code shows in
the permission prompt for a `cf.py` call:

```json
{
  "permissions": {
    "allow": ["Bash(python -I C:/Users/you/plugins/councilflow/skills/flow/scripts/cf.py:*)"]
  }
}
```

The rule matches that path with any arguments, and only as the start of the command: a command
that chains something after it still asks.

**Know what the rule allows.** `cf.py check` and `cf.py mutate` run the `command` of
each criterion through the shell, unsandboxed, with your permissions (see the
[execution model](execution-model.md)). With this rule those criterion commands run without a prompt,
so the only review they get is yours when you write or accept the criteria in `cf.py start`. Add the
rule only where you read every criterion command before a run, and leave it out in repositories
whose criteria others write.

## Upgrade

From an earlier 2.x install to 2.2.0:

1. If you loaded the plugin with `--plugin-dir` from a checkout, pull this checkout. If you loaded it
   from an extracted archive, extract the new `dist/councilflow-claude-plugin.zip` over the old
   directory. Then restart Claude Code.
2. Use `/councilflow:flow`. The v1 command `/councilflow:run` was removed; the v1 archive is at git
   tag `v1-final` (see [archive/v1/README.md](../../archive/v1/README.md)).
3. Directories of finished runs need not stay readable by a newer `cf.py` (D-13). Finish or abandon
   open runs before upgrading.
4. The criterion `timeout` key is additive: a criterion without it keeps the 120 second default.
5. A custom capability registry written for 2.1 needs the `observation` and `application` fields on
   every entry. See the upgrade notes in [RELEASE.md](../../RELEASE.md#upgrade).

No upgrade from an earlier 2.x release was run as a test; the steps above are documented, not
exercised.

## Limitations

- CouncilFlow is instruction-based and not a sandbox. Criterion commands run unsandboxed with the
  user's permissions. See the [execution model](execution-model.md).
- The dispatch nonce is correlation, not authentication. Anyone who can edit the run directory can
  bypass the checks. See the [trust model](trust-model.md).
- Concurrent open runs in one repository are not told apart by the tool-use log (finding F-3 in the
  trust model). Edits to files no Worker report lists are not detected after verification (F-1).
- A command that detaches a descendant process can outlive a timeout (F-8).
- Whether a skill was loaded or applied depends on host evidence and the Verifier's judgement; the
  plugin cannot prove either.
- Remote CI covers Windows only (windows-latest), and no benchmark has been run (Owner decision D-14). The
  repository makes no efficiency, cost or quality claims for 2.x.
- Codex support for 2.x is not implemented or tested.
