# 10 — Merge Notes: Grok vs Gemini

Both plans reviewed `main` @ `e0c142f` on 2026-12-13 and agree on most of it: keep the four roles and Lead-only Owner contact; core + thin adapters instead of one global plugin; skills out of core; Headroom optional; defer multiple Workers; no multi-host or long-run claim without evidence; small milestones. Below are the differences and how each was resolved.

| # | Topic | Grok | Gemini | Merged ruling | Why |
| :- | :--- | :--- | :--- | :--- | :--- |
| 1 | Mutation probe | Keep in core, make it cross-platform | Demote to opt-in strict profile | **Strict profile** (M5); Verifier judges command meaningfulness on every run | The Owner's main complaint is audit cost; the Verifier question catches the common tautology cheaply, strict restores the full probe. Flagged as D2 so the Owner can flip it. |
| 2 | Skill metadata | One `skills-profile.json`; skills untouched | `skill.json` per skill with evidence keys, conflicts | **Both**: profile required, sidecar optional | Profile lets any community skill work on day one; sidecar lets authors opt into evidence keys and conflict rules. |
| 3 | Adapter shape | Install-time generators of host-native files | Runtime interface `dispatch_role/await_result` + `generic_cli` adapter driving model CLIs | **Generators + capability descriptor**; no runtime dispatch, no `generic_cli` | `CLAUDE.md` forbids CouncilFlow becoming an orchestration runtime; the Lead dispatches with host tools. Gemini's `preflight()/available()` ideas survive as `capabilities()` + `doctor()`. |
| 4 | Roadmap order | M0 fix tests → M1 core → M2 pause/resume → M3 installer + multi-host adapters → M4 slices → M5 parallel | M0 decisions → M1 core → M2 Claude live → M3 skills → M4 hardening incl. pause/resume → M5+ stretch | M0 decisions **and** test fixes → M1 core → M2 Claude live → M3 pause/resume → M4 skills → M5 release → M6 Codex → M7 slices → M8 experiments | Gemini's "one real host run before more features" catches wrong assumptions early; Grok's earlier pause/resume serves the Owner's top pain (long runs, broken tools). Multi-host moved after release per both plans' evidence rule. |
| 5 | Linux test failures | 57 fail + 2 errors; POSIX tree-kill broken | Not tested | Re-checked: **4 failures** with `python` on PATH; tree-kill tests **pass** | Grok's count depends on a machine without `python`; hardcoding is real and fixed in M0 anyway. |
| 6 | Capability count | 19 | (not counted) | **21** | Counted in `capabilities.json`. |
| 7 | Hash-pinning | Opt-in `--strict-pins` | Version pins/hashes "prevent drift" | **Opt-in** (`strict_pins`), on in strict profile | Mandatory pinning was a 2.x setup blocker. |
| 8 | Long-run design | `checkpoint.md` ≤ 2 KB, pointer-only `cf next`, `cf resume` | Durable state files, short role contexts | **Grok's concrete mechanism** | Same idea; Grok's is testable. |
| 9 | Installer | Deterministic 4-step, `cf init`, overlap by name/tags | Interview with work type + strictness + must-have/avoid; conflict refusal | **Combined** 5-step `cf init`: detect, discover, duplicate/overlap/conflict, ≤ 5 questions, write + doctor | Grok's is deterministic; Gemini adds work-type and conflict refusal. |
| 10 | Slices | M4 sequential slices | Not in 3.0 | **M7** (after release) | Useful for big changes, but not needed for a first reliable 3.0. |
| 11 | Python requirement | 3.11+ stdlib, `cf` shim | stdlib preferred | **3.11+ stdlib + shim** | Already the 2.x baseline. |
| 12 | Versioning | — | 3.0.0 at end of M4, alpha/beta tags | Mapped to the Owner's **2.6–2.9 testing stages** then 3.0.0 | Matches the Owner's stated line (2.3–2.5 skipped). |
| 13 | Owner's own setup | — | — | Profile examples use Lead=Opus, Planner/Worker=Sonnet, optional Headroom on Lead, Owner's own Worker skills | Plan stays generic; the Owner's preferences become his profile, not core rules. |

## Things neither plan covered, added here
- Exit-code contract and pointer-size cap for `cf next` (`05-spec.md`).
- Explicit "skip on a required item needs `--override`" rule so pausing can't be bypassed by habit.
- Branch/PR rule for the executing agent (never push to `main`).
- M0 fixes for the two Linux failure groups actually observed (zip bytes, ADHD capability).

## Revised after GPT's review (Revision 2)
Rows 1 and 7 above are superseded in detail: the "strict profile" is now only a preset over two independent switches, `mutation_probe` and `strict_pins`, and the Verifier's meaningfulness assessment became a `cf`-validated completion requirement. The merged plan had also dropped 2.x's start snapshot from the scope gate; it is restored. See `11-review-response.md`.
