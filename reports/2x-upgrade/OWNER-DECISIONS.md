# CouncilFlow 2.x upgrade: owner decision register

Binding decisions D-01..D-07 come from the upgrade plan (`11_OWNER_DECISIONS.md`): 2.x is the only
product, v1 is archived, the four roles are Lead, Planner, Worker and Verifier, the scope is Claude Code native, and there is no Codex support.

The owner told the Lead (2026-12-10) to execute the whole plan without further questions,
granting standing approval. The Lead recorded its recommendations below as the owner's decisions.
Each one can be revised; a revision supersedes the row and the affected phase is re-run.

| ID | Question | Decision | Consequences |
|---|---|---|---|
| D-08 | v1 archive mechanism | Annotated git tag `v1-final` (457688f) plus `archive/v1/README.md` | Full history without a duplicate tree. The tag is local until pushed. |
| D-09 | Official platform support | **Windows only** (CI runs `windows-latest`) | Linux/macOS are not advertised. P6-03/P6-04 are out of scope. POSIX code paths stay but are not claimed. |
| D-10 | Threat model scope | Protect against **accidental, misleading and buggy agents**. Out of scope: malicious agents sharing the OS user, and a compromised host or account | Guarantees are tamper-evident, not tamper-proof. No signing service or sandbox is added. |
| D-11 | Host evidence | The Claude Code `--debug-file` preload and model lines are the only host evidence used. When absent, the state is `unknown`/`unverified` and never blocks | No new host dependency. Reports must name unknown states. |
| D-12 | Capability strictness | Mandatory = **resolved and preloaded** (block if not). Loaded/applied are reported, not required. Independent verification is always required | Matches the 2.2 behaviour. Application stays a Verifier judgement. |
| D-13 | Breaking 2.x changes | Allowed when the change is documented in RELEASE.md with a migration note. Run-directory files of finished runs need not stay readable by newer cf.py | Schema/CLI changes need a release note and tests. |
| D-14 | Phase 8 benchmarks (spend) | **Deferred.** Controlled model benchmarks cost real money and CLAUDE.md says research does not authorize spending. The existing harness `experiments/direct-vs-councilflow/` stays the starting point | No efficiency or quality claims are made in the meantime. |
| D-15 | Phase 7 refactor | Map responsibilities only. Extract a module only where an audit finds a concrete defect (the plan: "do not refactor solely because a file is large") | cf.py stays one module unless a later finding justifies a split. |
