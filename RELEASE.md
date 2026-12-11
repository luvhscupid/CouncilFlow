# CouncilFlow release

## Release contract (authoritative)

This section is authoritative for the current release line, the package identity
and the verification status.

**Current line.** The 2.x Claude Code plugin under `plugins/councilflow/`, invoked
as `/councilflow:flow <task>` (Lead, Planner, Worker, Verifier). Codex support
for 2.x is not implemented.

**Package identity.** `plugins/councilflow/.claude-plugin/plugin.json` is the
single source of truth: name `councilflow`, version `2.2.0`, license `MIT`
(matching the `LICENSE` file). By Owner decision the package version follows the
2.x workflow contract line (previously `0.1.0`).

**Archive.** `dist/councilflow-claude-plugin.zip` with sibling
`dist/councilflow-claude-plugin.zip.sha256`, built by
`python tools/build_claude_plugin.py build` from `plugins/councilflow/`.

**Archive of v1.** v1 (the Codex skill `$council-flow`) is retired and no longer
built or shipped. Its source is at git tag `v1-final`; see `archive/v1/README.md`.

**Verification status.** Offline suites only: `python -m unittest discover -s tests -v`,
including `tests/test_flow_*.py` and `tests/test_claude_plugin.py`. Live host
behaviour is only what `docs/councilflow-2.0.md` (Status and evidence) records:
real `claude -p "/councilflow:flow ..."` runs ended verified, and two ended
escalated. Not proven: full-stack and pixel bundles run live, Headroom
compression inside a live run, skill application, and any cost saving.
`plugins/councilflow/skills/flow/scripts/cf.py` checks that `rendered_evidence`
and `parallel_evidence` are present, not where they came from.

**Tool-use log (Owner-authorized, 2026-12-05).** The plugin now ships a hook,
`hooks/toollog.py`, that appends the name of each tool a `councilflow:flow-*`
subagent calls (never inputs or outputs) to the active run's `tool-log.jsonl`.
`capability-report` marks Headroom and Codebase Memory `observed` only from a
successful logged call by that role in that attempt. It never blocks a tool call
or completion, except the Worker resolve below; it needs `python` on PATH. The log
is an editable local file.

**Lead Headroom call (Owner direction, 2026-12-11).** `cf.py resolve --role worker`
is blocked until `tool-log.jsonl` holds a successful `mcp__headroom__headroom_compress`
call by the main session (the hook records it as agent `lead`). This needs the plugin
hook and `python` on PATH. It proves the call happened in the run, not what was
compressed or that the result was used.

**Brief skill.** `/councilflow:brief <request>` is an optional, instructions-only
skill that turns a vague request into an objective, files, constraints and the
criteria JSON `cf.py start --criteria` takes. It implements nothing and starts no
run.

**2.2 corrective pass (independent review of 2152abb).** Behaviour changes, all
fail-closed: every mutation run uses its own fresh copy, with git confined to it
(`GIT_CEILING_DIRECTORIES`, no inherited `GIT_DIR`); every mutation row that is not
`discriminates: true`, and every command when the probe errors, needs
`regression_guard: true` for a PASS; a `done` report's `changed_files` must be
non-empty, distinct, repo-relative and actually changed, or `next`/`mutate` refuse
it; `end verified` reports per-row mutation counts and an `outcome`; the standalone
`capability-report` validates the verdict before counting APPLIED, binds host
evidence to one dispatch and reports the router route as `declared`; a dispatch
record without a nonce is malformed; redaction covers more secret names, `NAME=value`
assignments, URL passwords and common token shapes. Details: `docs/councilflow-2.0.md`.

**Second review (of 1cc2cbf).** Also fail-closed: a listed file must match its name on
disk exactly (no case or trailing-dot alias); `cf.py start` records untracked files in
`untracked.json`, and deleting a new file that may predate the Worker no longer counts
as discrimination; `unavailable` now blocks like `error` (a run outside git needs a
regression guard on every command criterion); host evidence is keyed by log line and
asks for `--occurrence` when two dispatches are free; benchmark rescoring puts the
workspace last on the import path; redaction handles quoted values and URL passwords
with `/`, and leaves `*_TOKENS` counts and `*_SOCK` paths alone.

**Third review (of b0e4a7d).** `start-snapshot.json` (HEAD, plus hashes of only the files
that differ from it, plus ignored paths) replaces `untracked.json`: a listed file unchanged
since `cf.py start` is refused, and one that already differed from the base cannot
discriminate merely by being reverted. Case-only renames and submodule paths are refused; a
`--base` that is not a commit exits 2 without writing a mutation file; host evidence matches
by agent id, then log line; redaction covers secrets nested in quoted values and escaped
quotes. A URL password containing a raw `/` (invalid per RFC 3986) is no longer redacted,
so `host:port/path@x` URLs stay intact.

**Criterion timeout.** A criterion may carry an optional integer `timeout` (seconds, 1..3600). It is pinned
with the criterion and honoured by `cf.py check` and `cf.py mutate`. Additive: without it the 120 s default
applies, so no migration is needed.

**Custom registries.** Since 2.2 every capability in `capabilities.json` needs
`observation` and `application`: each names its evidence source or says
`unknown: <reason>`. A registry written for 2.1 is rejected with a message naming
the field. This is intentional: a default would invent evidence semantics. Add both
fields to every entry, for example
`"observation": "unknown: no host event is recorded", "application": "unknown: not a Worker skill"`.

**Self-review fixes (2026-12-11).** The mutation check reverts the files of every attempt, not only the latest
report. A PASS is rejected if a reported file changed after the Verifier dispatch (the dispatch record gains
`root` and `files_sha256`; older records are not checked). `runs.jsonl` appends are locked and malformed lines
are skipped with a warning. `cf.py start` writes `.councilflow/v2/.gitignore`. No migration is needed.

**Known limitations.** CouncilFlow is instruction-based and not a sandbox. The
dispatch nonce is correlation, not authentication, and roles are not
authenticated: anyone who can edit the run directory can bypass the checks.

## Archived v1 releases

v1 release notes, the Gate 3 run history and the Round 6 correction package were
removed from this file. They remain in git history at tag `v1-final`;
`archive/v1/README.md` says how to retrieve them. v1 is unsupported.

## Upgrade

This section covers moving from an earlier 2.x install to 2.2.0. The version stays 2.2.0: a version
bump is an Owner decision, not part of this change. Install and platform details are in
[docs/technical/support.md](docs/technical/support.md).

- **`/councilflow:run` was removed.** It was the v1 command; the v1 archive is at git tag `v1-final`
  (see `archive/v1/README.md`). Use `/councilflow:flow`.
- **Reload the plugin.** If you loaded it with `--plugin-dir`, pull this checkout, or extract the new
  `dist/councilflow-claude-plugin.zip` over the old directory, and restart Claude Code.
- **Finished runs.** Run directories of finished runs need not stay readable by a newer `cf.py`
  (Owner decision D-13).
- **Criterion `timeout`.** The optional integer `timeout` key (1 to 3600 seconds, default 120) is
  additive. Criteria without it behave as before.
- **Capability registries.** A custom registry written for 2.1 needs `observation` and
  `application` on every entry; see the capability registry paragraph above.
