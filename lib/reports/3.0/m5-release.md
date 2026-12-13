# M5 release acceptance (3.0.0)

Branch `m5-od2-cutover`: commits `c39bc6d` (OD-2 moves only, every file a byte-identical rename) and `f77035a` (paths, version 3.0.0). M5 part 1 (mutation probe, bin verbs, release zip, contract, migration) merged in PR #50.

## Evidence

| Item | Result | Evidence |
| :--- | :--- | :--- |
| Full 3.0 suite | 108 tests OK on Windows (one shim test fixed after the bump: it hard-coded major version 2) | `python -m unittest discover -s src/tests` [VERIFIED] |
| Mutation probe (`cf mutate`) | completion refuses a run whose criteria pass with the change reverted | `src/tests/test_mutation.py` [VERIFIED] |
| Bin verbs (`cf trash`, `tidy`, `empty-bin`) | closed runs only; tidy/empty-bin need `--yes` | `src/tests/test_bin.py` [VERIFIED] |
| Release zip | deterministic, bounded (no private paths), 28 entries incl. the vendored 2x preset; sha256 `2e2603731a97417f7a6748c2031aaf1caae2b3f311c06eb0dd5457e974e67eda` at `f77035a` | `python tools/build_release.py`, `src/tests/test_release.py` [VERIFIED] |
| Fresh install from the zip | install -> `cf` shim -> verified run | `test_release` locally (Windows); ubuntu/macOS via CI on the PR |
| Demo, report and experiment suites from `lib/` | all OK | local run after the move [VERIFIED] |
| `.claude/CLAUDE.md` loaded by Claude Code | yes, after the move | session context lists it as project instructions [VERIFIED] |
| Observer hostile acceptance (O-track, private) | 10/10 conditions pass on the second run; run 1 found a secret in a raw stream log, fixed by persisting only an allowlisted reduced stream | private records, not published (approval item 2) |

## Deviations

- `site/` and `wrangler.jsonc` stay at the root (Cloudflare Workers Builds), not `tools/site` as OD-2 wrote. Open issue 11.
- The archived 2.x suite no longer runs from `lib/archive/v2/`; CI drops it. Open issue 13.

## Not verified

- The release zip on Linux/macOS outside CI.
- A live `/councilflow` run on the 3.0.0 zip install (the M4 live runs used the source tree at `348a982`).
