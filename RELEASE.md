# CouncilFlow release

## Release contract (authoritative)

This section wins over every older section below on the current release line,
the package identity and the verification status.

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

**v1 (frozen legacy).** The Codex skill `$council-flow`, archive
`dist/council-flow.zip` built by `python tools/build_release.py`. It is kept
unchanged; the 2.x plugin imports its semantic router.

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
or completion; it needs `python` on PATH. The log is an editable local file.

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

**Custom registries.** Since 2.2 every capability in `capabilities.json` needs
`observation` and `application`: each names its evidence source or says
`unknown: <reason>`. A registry written for 2.1 is rejected with a message naming
the field. This is intentional: a default would invent evidence semantics. Add both
fields to every entry, for example
`"observation": "unknown: no host event is recorded", "application": "unknown: not a Worker skill"`.

**Known limitations.** CouncilFlow is instruction-based and not a sandbox. The
dispatch nonce is correlation, not authentication, and roles are not
authenticated: anyone who can edit the run directory can bypass the checks.

## v1 Codex-native release candidate (frozen legacy; superseded as current line by the contract above)

The documentation-maintenance rebuild is verified in
`reports/documentation-release-sync/package-verification.json` (outside the ZIP).
Codex supports the native skill and role workflow. Recorded Gate 3 Run 01 is
**NATIVE_ROLE_WORKFLOW_PARTIAL**: E1/E2/E4 UNVERIFIED, the other seven checks PASS.
See the [Run 01 summary](reports/documentation-release-sync/gate3-run-01.md).
Agent Efficiency helpers are offline-tested and opt-in. Live adapter and billing
compatibility remain unverified; Package D remains **DRAFT_NOT_AUTHORIZED**.

This section describes the current Gate 3 + Agent Efficiency integration source
bundle. Current verification and historical archive navigation are indexed outside the ZIP in
`reports/README.md`; original integration records are in the verified local archive. The Round 6 statements and reports below are
historical evidence from earlier snapshots; they do not describe the current
checkout or prove that its archive is present.

Archive: `dist/council-flow.zip`. Its sibling SHA-256 file is
`dist/council-flow.zip.sha256`; `dist/council-flow.manifest.json` records every
entry's size and SHA-256. The package preserves repository-relative paths
and is built by `python tools/build_release.py` from an explicit allowlist. It contains
only the complete `.agents/skills/council-flow/` skill (including the optional
efficiency helpers, which activate nothing on install), the four native TOML files
under `.codex/agents/`, `AGENTS.md` and `README.md`. Tests, demos, reports, research,
planning and governance documents, the builder, CI and this guide stay in the
repository and are not shipped. The archive excludes `.git`, caches, bytecode,
credentials, native runtime state and temporary files. The builder writes the package
inventory and checksum records outside the archive to avoid self-inclusion.

Current cleanup/package verification is recorded outside the ZIP in
`reports/repository-cleanup/verification.json`; integration and final-release-audit
records are historical and recoverable through `reports/README.md`. The archive is checked for CRC
integrity, safe relative paths, required and excluded entries, and exact file
hashes against the worktree. Use `python -m zipfile -t dist/council-flow.zip` to check its ZIP
container and verify the sibling digest with SHA-256 before distribution.

Run these nine maintained commands on the checkout (the archive no longer carries the tests):

```sh
python -m unittest discover -s tests -v
python -m unittest discover -s demo/receipt -v
python -m unittest discover -s demo/csv-summary -v
python -m unittest discover -s demo/structured-flow -v
python -m unittest discover -s demo/gate3-demo -v
python -m unittest discover -s reports/demo/verification -v
python -m unittest discover -s reports/csv-summary/verification -v
python -m unittest discover -s demo/dashboard/tests -v
node --test demo/dashboard/tests/run-reader.test.cjs demo/dashboard/tests/auto-connection.test.cjs
```

The dashboard Python suite covers the packet publisher; the Node command runs
the packet reader suite and the dashboard data suite (folder-import bounds, the
role/lifecycle view model, and a check that the committed `dashboard/app.js`
bundle matches its React source in `demo/dashboard/app/`). Rebuilding the bundle
needs Node and `npm install` in that folder; running the tests does not. The main `tests` suite includes recorder, digest/expand, both adapters,
source-fidelity controls and release/extracted-install relocation controls.
Separately run `python -m unittest discover -s experiments/agent-efficiency -v`
for the preserved offline Package D unit tests in the checkout; Package D
trials remain DRAFT_NOT_AUTHORIZED and that tree is not packaged.

The starter demo is intentionally incomplete. Archived restoration tests use older
contract fixtures; their outcomes are historical and are reported separately from
these current suites. The prior E10 extraction check omitted CSV and the independent
demo suites; its old full-suite label is retained as historical coverage drift.
Current exact counts, platform skips, raw execution records, independent Reviewer
comparison, frozen-source hashes and final package digest live in the audit report.

This package is an installable source bundle; it does not establish successful
native `$council-flow` activation, custom-agent TOML loading, or Gate 3 E1-E10
live outcomes. Those remain subject to host-observed evidence and the authentic
Owner fixture. Historical Gate 3 Run 01 remains NATIVE_ROLE_WORKFLOW_PARTIAL,
with seven E-checks PASS and E1/E2/E4 UNVERIFIED. Live Codex and Claude
Code/xKiro adapter compatibility remains LIVE_UNVERIFIED. No new hook or live
trial is claimed. See the packaged efficiency reference for explicit CLI use.

## Historical Claude Code plugin package (feature/claude-code-plugin; superseded by the 2.x contract above)

This section is the historical record of the earlier `/councilflow:run` v1 plugin
package. v1 is frozen and the current 2.x contract is the first section above.
Historical package:
`dist/councilflow-claude-plugin.zip` with sibling `.sha256`, built
deterministically by `python tools/build_claude_plugin.py build` from
`plugins/councilflow/`. Verified offline: `claude plugin validate`, plugin
component discovery via `claude --plugin-dir plugins/councilflow plugin details
councilflow` (1 skill `run`, 4 agents, 0 hooks), `tests/test_claude_plugin.py`,
and the full existing suite. A later real `/councilflow:run` smoke test, calc-001,
completed **VERIFIED_ACCEPT** with actual native Planner, Worker, Tester and
Reviewer sessions and a validated full 11-message sequence. See the
[sanitized summary](reports/documentation-release-sync/claude-calc-001.md).
This is one successful run, not universal host compatibility. Upstream model
identity, effective route, cost and quota remain unknown. No new model request
was made for this maintenance task.

The committed plugin ZIP was rebuilt on 2026-11-24 so that the shared runtime
includes `dashboard/` (the templates `scripts/dashboard.py` reads); without them
the plugin's dashboard step always failed. Only the offline unit suite was
rerun for this rebuild. `claude plugin validate`, component discovery and a
native `/councilflow:run` were **not** rerun against it, so those results above
apply to the earlier package only.

The dashboard was rebuilt on 2026-11-24 as a React app bundled into the same
single `dashboard/app.js`, and the plugin ZIP was rebuilt with it. As above, only
the offline suites were rerun for that rebuild.

## Historical Round 6 correction package (retained)

The corrected release is built from the isolated copy at
`E:\Saint\PROJECTS\CouncilFlow-round6`. C1 changes the Reviewer to compare the
frozen plan, Worker candidate and Tester evidence, then independently rerun one
Tester-declared deterministic command. C2 removes `created_at` from new message
envelopes while keeping optional diagnostic timestamps with an explicit
provenance limitation. C3 is recorded as a separate erratum without rewriting
the frozen Gate 3 source or historical outcomes.

Engineering regression checks passed: 64 CouncilFlow tests plus 12 receipt
calculator application tests. The tests use synthetic contract fixtures and do
not demonstrate live native role behavior. Gate 3b is blocked because no
authentic clean pre-test revision/fixture can be recovered from this no-Git
workspace; the available receipt-calculator already has `--version`. The
historical E1–E10 record is retained in the checkout and excluded from this
installable archive.

The corrected distributable is `dist/council-flow-round6.zip`, with a sibling
SHA-256 file. This work did not install the skill into the
Owner's active repository.

The primary installable product is `.agents/skills/council-flow/`, with native
custom agents in `.codex/agents/`. Both are ordinary text files; no rebuild or
package installation is required. Current format references and runtime
observations live under `reports/environment/`.

### Historical verification limit

The communication restoration passed 103 independently executed tests,
separate experiential review and the original Planner's final check.
Fresh native discovery passed; documented explicit structured skill input was
accepted, then the actual native thread entered systemError with HTTP 401
authentication rejection. Successful invocation remains **UNVERIFIED**.

Real native agents executed the corrected JSON-boundary workflow, including
independent failures and fresh-Worker repairs. This does not prove successful
end-to-end `$council-flow` activation. Live custom-role-file selection also remains
unverified; native subagents received the documented role-instruction fallback.
Earlier restoration evidence, including `reports/final.md`, remains in the
checkout as historical context and is excluded from the installable archive.

The truthful release classification is
**CONTRACT_RESTORED — NATIVE_ACTIVATION_UNVERIFIED**. This build does not alter
authentication or require a new key, provider or subscription. It cannot claim
COUNCILFLOW_FULLY_VERIFIED while the actual activation result is blocked.

### Historical archive and installation

Archive: `dist/council-flow-round6.zip`. It preserves repository-relative `.agents/`
and `.codex/` paths. Source-controlled product, demonstration, tests, and selected
evidence are included. Generated native CLI state under `reports/runtime/`,
credential paths, bundled system assets, schema dumps, caches, `.git`, and the
archive itself are excluded. Repository reports written after packaging may
contain later release verification; the repository is the final evidence source.

Extract to an empty staging directory, then copy `.agents/skills/council-flow/`
and `.codex/agents/council-*.toml` into an authorized target repository after
checking for name collisions. Do not overwrite existing installations. Start
Codex at that target root and invoke `$council-flow <ordinary coding goal>`.
Neither the demo nor reports are runtime dependencies of the installed skill.

The distributable ZIP must include the complete skill and four agent TOMLs,
README, this release guide, the demonstration, validation tests, and evidence
reports. Do not package `.git`, Python caches, credentials, runtime state, or
unrelated projects. Use the standard `zip` tool or Python `zipfile`; this product
does not need a package manager merely to archive files.

Before labeling a release verified, run the static checks, actual discovery and
explicit `$council-flow` activation, the native role workflow, independent demo
tests and user interaction, final Planner check, and ZIP integrity check. Keep
failed baseline output and truthful UNVERIFIED results. Record the resulting
archive path and Git commit in the final Manager report. A correct ZIP alone does
not establish functional activation.

Install by extracting into another authorized repository, preserving any existing
files, or copy only `.agents/skills/council-flow/` and the four
`.codex/agents/council-*.toml` files. Run Codex from that repository and invoke:

```text
$council-flow Build the approved feature described below, with tests.
```

No global settings, sandbox policies, or credentials need to change. Optional
user-wide installation is documented in README for later use with ordinary
permissions. This build performs no global installation or external publication.

Host compatibility is evidence-specific: standalone `.codex/agents/*.toml`
syntax is based on current official documentation. An older/managed host may
support native delegation without loading custom-role files. The skill then
passes role instructions to native subagents and reports custom-role loading as
unverified. If native delegation or real activation cannot be observed, report
PARTIAL with the exact missing capability; never a simulated success.

### Historical communication-contract restoration

The Owner-authorized correction preserves the product and adds a small
standard-library validator inside the complete skill folder. Include:
SKILL.md, references/communication.md, references/message-contract.json,
policies/roles.yaml, scripts/contracts.py, all other references/metadata, and the
four compatible native TOMLs. Do not omit scripts or policy during installation.
No build step, parser dependency, service or key is needed.

Task packets are UTF-8 JSON; role/workflow policy is YAML; native configuration
remains TOML; optional diagnostics are bounded JSONL; Owner updates are prose.
YAML cannot grant permissions and the helper cannot authenticate native senders
or enforce opaque native transport. Ordered supplied context and externally known
actor bindings are necessary for causal/origin validation.

The previous static prohibition on any helper script was superseded by the
Owner's explicit deterministic-validation requirement. Its replacement checks
actual helper imports against the standard library and rejects database/network
infrastructure imports, preserving the original dependency intent.

Three infrastructure retries and two crash recoveries are instruction-only
policy; productive engineering rework has no fixed lifetime cap. No persistent
accounting or crash-safe ledger is claimed. The existing receipt/CSV applications
and historical evidence remain intact.

Fresh release checks must rerun old/new suites and the receipt, exercise actual
JSON role boundaries and mandatory rework, attempt supported native activation,
and inspect corrected ZIP bytes plus relocated installation. Native activation
failure must not be hidden by unit-test totals. Final classification:
CONTRACT_RESTORED — NATIVE_ACTIVATION_UNVERIFIED if correction passes while native
activation remains unverified; COUNCILFLOW_FULLY_VERIFIED only after genuine
invocation and required real role sessions. The historical restoration results
remain in the checkout and are excluded from this archive; they do not describe
this candidate. Current archive verification is recorded in
the local archive at `reports/restoration/package-verification.json` (see
`reports/restoration/README.md`); the earlier numbered archive
snapshot and its extracted 103-test run remain immutable historical evidence.
