# Spec: cut CouncilFlow ceremony (live findings, folder globs, check scripts, outbox, hashed nonce, orphan check)

Binding principle (Owner): CouncilFlow must run reliably on cheap, weak models. Cut ceremony and token cost. NEVER weaken a guardrail. Every change below removes a manual step for the Lead or a role. No gate is loosened. Two gates are tightened: the hashed nonce and the orphan check.

Do not commit, push, install, reinstall the plugin or release. Do not edit `lib/docs/gate3/**` or `lib/docs/decisions/CHARTER-AMENDMENT-001.md`. Work from the repo root. All paths are repo-relative. Python is 3.12 here, and the code must stay 3.11-compatible and stdlib-only.

Read before starting: `lib/docs/councilflow-3.0.md`, `src/councilflow/builtin_skills/cf-criteria-discipline/SKILL.md`, and `src/tests/helpers.py`. Then read the code you touch: `cli.py`, `spec.py`, `state.py`, `gates.py`, `artifacts.py`, `cache.py`, `mutation.py`.

## Why three slices by layer, not by feature

`cli.py` is touched by every feature, and one file may belong to only one slice. So the slices are layers, run in order:
- **s1:** core library (`spec.py`, `artifacts.py`, `state.py`, `gates.py`), tested directly.
- **s2:** `cli.py` wiring plus `helpers.py`, tested end to end.
- **s3:** adapters, templates, skill and docs.

s1 must not break any existing behaviour. For example, `gates` must still accept old dispatch files that carry a raw `nonce`.

## Slice s1: core library (writes: `spec.py`, `artifacts.py`, `state.py`, `gates.py`, `src/tests/test_ceremony_core.py`)

### s1.1 `artifacts.criteria`
- Allow the key `script` in a criterion, in addition to `id`, `text`, `command` and `timeout`.
- A criterion may not have both `command` and `script`. Error: `criterion AC1: use command or script, not both`.
- `script` must equal `<id>.py`. Error: `criterion AC1: script must be named AC1.py`.
- An id that does not fit `[A-Za-z0-9_.-]+` is already refused by the existing id rule.

### s1.2 `spec.py`: parsing
- **Folder globs.** After `rel_path`, any write containing `*` must fully match `[^*?\[\]]+/\*\*`, i.e. only a trailing `dir/**`.
  - Otherwise refuse with `<src>: write 'x': only a trailing /** folder glob is allowed (dir/**)`.
  - Apply the same check to slice writes.
  - The existing "slice writes not in the spec writes" and "inside workdir" checks stay as they are and compare the literal strings.
- **Check scripts.**
  - Add `CHECK_BLOCK = re.compile(r"^```python cf-check ([A-Za-z0-9_.-]+)[ \t]*\n(.*?)^```", re.M | re.S)`.
  - Run it on the CRLF-normalised text.
  - The label is the criterion id.
  - Refuse a duplicate label.
  - Refuse a block whose label is not a criterion with a `script`. Message: `... block for AC9 has no script criterion`.
  - Refuse a script criterion with no block. Message: `AC1: script criterion has no python cf-check AC1 block`.
  - Refuse a blank body.
  - Set `obj["scripts"] = {"AC1.py": body}`.

### s1.3 `spec.py`: helpers
- `EXPAND_CAP = 500`.
- `expand(root, spec, allow_large=False) -> dict`.
  - It handles every `dir/**` pattern in `spec["writes"]`.
  - Files come from `snapshot.git(root, "ls-files", "--cached", "--others", "--exclude-standard", "-z")`: tracked files plus untracked non-ignored files.
  - Keep names that start with `dir/`, that exist on disk as files, and whose first path part is not `.councilflow`.
  - Drop any path with a `snapshot.CACHE_DIRS` part.
  - An empty match raises `Refused("writes 'dir/**' matches no files")`.
  - A total above `EXPAND_CAP` without `allow_large` raises `Refused("writes expand to N files (limit 500); narrow the folder or pass cf start --allow-large-expansion")`.
  - It mutates `spec["writes"]` (non-glob writes plus all expanded files, sorted, de-duplicated) and each slice's `writes` the same way.
  - It returns `{pattern: [files]}` (empty if there are no globs).
  - Files created after the call stay outside scope.
- `script_files(spec) -> {"checks/AC1.py": bytes}`.
- `script_criteria(spec, folder: Path) -> list[dict]`.
  - It returns copies of the criteria.
  - For a script criterion it adds `command = '"<sys.executable>" "<folder>/<script>"'` and `script_sha256` (sha of the bytes).
  - Other criteria are returned unchanged.
- `save()`:
  - Dry-run `expand(root, copy.deepcopy(spec), allow_large=True)` to refuse empty globs. Add `expands: {pattern: count}` to the output when there are globs.
  - Write the scripts into a `tempfile.TemporaryDirectory`, build the criteria with `script_criteria`, and run the already-passing check on those.
- `review_start()`:
  - Call `expand(root, spec, allow_large=True)` first.
  - Write the scripts under `<review dir>/checks/`.
  - Use `script_criteria` for `REVIEW.json` and the run.
- The `cf review` nonce stays raw. Only `cf dispatch` is hashed.

### s1.4 `state.py`
- Add `cf_since(run: dict, ver: tuple) -> bool`. It parses the first two integers of `run.get("cf_version", "0")`, using the same logic as `cli.notes_required`.
- In `verify()`:
  - Load `run.json` and check `ledger_head` as now.
  - Then, only if `cf_since(run, (3, 1))`, scan `d.glob("*/*.json")`.
  - Any file whose run-relative posix path fully matches `(lead|worker|verifier|planner|cf)/(PACKET|REPORT|VERDICT|PLAN|SLICES|CHECK|DISPATCH|MUTATION)-\d+\.json` and is not in the recorded `hashes` raises Tampered.
  - Message: `files in the role folders were not written by cf: <list>; roles may only write under outbox/`.
  - `.pending` files, `rejected/`, `outbox/` and `checks/` are not matched.
  - Runs older than 3.1 are never flagged.

### s1.5 `gates.py`
- Add `nonce_ok(v, dispatch) -> bool`: `sha(v["nonce"].encode("utf-8")) == (dispatch.get("nonce_sha256") or sha(dispatch["nonce"].encode("utf-8")))`.
  - The fallback for a raw `nonce` keeps pre-change runs and mid-slice runs working. It is exactly as strong as before.
- Use it in `verdict()` and `verdict_still_valid()` and keep the existing error texts (`verdict nonce does not match ...`).
- `state.sha` already exists; import it.

### s1.6 Tests: `src/tests/test_ceremony_core.py`
Use `from helpers import RepoCase` and mirror the style of `test_spec.py` for spec text. Classes:
- **ExpandTests**
  - Repo has `docs/a.md` and `docs/b.md` tracked and `docs/c.md` untracked.
  - `parse` plus `expand` with writes `["docs/**", "calc.py"]` gives exactly those four sorted files, and the returned map has 3 entries.
  - A file created afterwards is not in the list.
  - `empty/**` is refused.
  - With `spec.EXPAND_CAP` patched to 2, expansion is refused with `--allow-large-expansion` in the message, and passes with `allow_large=True`.
  - `docs/*`, `**`, `docs/**/x` and `docs/**x` are refused by `parse`.
  - Slice writes are expanded too.
- **ScriptSpecTests**
  - Valid spec: `parse` returns `scripts["AC1.py"]`, and `script_files` and `script_criteria` agree (the command contains `checks`, `AC1.py` and `script_sha256`).
  - Refused: both command and script; a wrong script name; a script criterion with no block; an orphan block; a duplicate block; a blank block.
- **OrphanTests**
  - Start a run with `RepoCase.start()`. Writing a stray `verifier/VERDICT-1.json` makes `state.verify` raise Tampered.
  - `state.cf_since({"cf_version": "3.0.9"}, (3, 1))` is False, and `"3.1.0.dev0"` is True.
  - A stray `outbox/x.json` is not flagged.
- **NonceTests**
  - `gates.nonce_ok` accepts a raw nonce against `{"nonce_sha256": sha(nonce)}`.
  - It accepts it against an old `{"nonce": raw}` dispatch.
  - It rejects the hash echoed back as the nonce.
  - It rejects a wrong nonce.

## Slice s2: CLI wiring (writes: `src/councilflow/cli.py`, `src/tests/helpers.py`, `src/tests/test_ceremony.py`)

### s2.1 Live findings
- `cmd_save_json`: right after `cache.record(...)` in the after-commit block (accepted outputs only), call `cache.render(gates.root_of(d))`.
- `cmd_packet`: the returned dict gets `**cache.pointer(gates.root_of(d))` (key `findings_path`, present only if findings exist).

### s2.2 `cmd_start`
- New flag `--allow-large-expansion` (store_true) on `start`.
- Right after the spec loads and `task` is known, and before the run folder exists:
  - `exp = specmod.expand(root, sp, a.allow_large_expansion) if sp else {}`.
  - `need(sp or not any(c.get("script") for c in crit), "script criteria need --spec")`.
- Once the run folder `d` exists, set `crit = specmod.script_criteria(sp, d / "checks")` when there is a spec. The baseline then carries `command`, `script` and `script_sha256`, so the pin covers the script content.
- `base["spec"]` keeps `writes` (now the exact expanded list) and gains `"expansion": exp`.
- Add `specmod.script_files(sp)` to `files` so the scripts are written inside the ledger transaction. `state.verify` then hashes them, and a tampered script raises Tampered.
- The `SPEC.md` copy stays byte-identical to the input.
- Output gains `"expansion": {pattern: len}` when `exp` is non-empty.
- `mutation.py`, `gates.planner_skip` and `execcmd` need no change, because the stored command is a normal command.

### s2.3 `cmd_packet`
- After `artifacts.packet` and before the other gates:
  - `exp = (baseline.get("spec") or {}).get("expansion", {})`.
  - Any write containing `*` that is not in `exp` is refused: `packet write 'x' is a folder glob the spec did not declare`.
  - Replace each declared glob with its list. The packet then holds exact files only.
- `gates.slice_writes` and the spec workdir check then work unchanged.
- Add `"outbox": <abs path of outbox/report-N.json>` to the output and `mkdir` the outbox folder (`exist_ok`).

### s2.4 Outbox
- Helper `outbox_path(d, kind, n) = d / "outbox" / f"{kind}-{n}.json"`.
- The `save-json` parser makes `--from` optional (default None). `packet` keeps it required.
- In `cmd_save_json`:
  - With no `--from`, the kind must be `report` or `verdict`, else refuse `--from is required for plan and slices (the Planner is read-only and returns its JSON in its final message)`.
  - The source then is `outbox_path(d, kind, n)`. A missing or empty file is refused by `read_input` and names the path.
  - After an accepted save, delete the outbox file.
  - In the existing reject branch, after the `rejected/` copy is committed, delete the outbox file too. Raw bytes are still kept in `rejected/`.
  - Do not delete it when nothing was read or the run is not RUNNING.
  - `--from -` and `--from <file>` behave exactly as before.
- `cmd_dispatch` adds `"outbox"` (the verdict path, with `mkdir`) to its output.
- `cmd_retry` adds `"outbox"` for the next attempt's report path.
- `cmd_next` adds `"outbox"` when the state is DISPATCH_WORKER or VERIFYING.
- `next_action(run)`, using `n = run["attempt"]`:
  - DISPATCH_WORKER: `dispatch a fresh Worker with the packet; it writes its report to <run>/outbox/report-{n}.json and replies "saved <path>"; then run cf save-json <run> --kind report (no --from)`.
  - VERIFYING: `dispatch a fresh Verifier with the nonce printed by cf dispatch (shown once) and the outbox path <run>/outbox/verdict-{n}.json; then run cf save-json <run> --kind verdict (no --from)`.
  - Other states are unchanged.

### s2.5 Hashed nonce
- `cmd_dispatch`:
  - `nonce = uuid.uuid4().hex`.
  - The dispatch artifact stores `"nonce_sha256": sha(nonce.encode())` and no `nonce` key.
  - The raw nonce appears only in the command output (`"nonce": nonce`), once.
- `notes_required` becomes `state.cf_since(run, (3, 1))`. Import it.

### s2.6 `tests/helpers.py`
`DISPATCH-N.json` no longer holds the nonce, so make `cf()` remember it:
- After parsing the output, if `args[0] == "dispatch"` and the output has `nonce`, store it in a dict `_nonces` keyed by `self.run_json()["attempt"]`.
- `nonce(attempt=1)` returns `_nonces[attempt]`.
- Check that the existing tests that call `self.nonce()` still pass: `test_invariants`, `test_pause_resume` (the voided Verifier case), `test_slices`, `test_lifecycle`, `test_skills`. No other existing test edits should be needed. If one is, report it in `issues`.

### s2.7 Tests: `src/tests/test_ceremony.py`
Use `from helpers import RepoCase, PY` and mirror `test_spec.py` for building spec files. Classes:
- **LiveFindingsTests**
  - Report with `findings=[{"path":"calc.py","note":"add lives here"}]` is saved. `.councilflow/cache/findings.md` then exists and contains the note, before `cf end`.
  - A refused report adds nothing.
  - After `cache.record(...)`, the `cf packet` output has `findings_path == ".councilflow/cache/findings.md"`.
- **ExpansionStartTests**
  - `docs/**` spec: `cf start --spec` prints `expansion` counts, and `baseline.json` `spec.writes` is the exact list.
  - A packet with writes `["docs/**"]` is accepted and the frozen `lead/PACKET-1.json` holds exact files.
  - A new `docs/new.md` created later shows up in `cf check` `scope_problems` as `changed outside the declared writes: docs/new.md`.
  - `empty/**` is refused at start.
  - With `spec.EXPAND_CAP` patched to 2, start is refused naming `--allow-large-expansion`, and passes with the flag.
  - A packet glob the spec did not declare is refused.
- **ScriptRunTests**
  - The spec has a criterion `{"id":"AC1","text":"add returns the sum","script":"AC1.py"}` and a `python cf-check AC1` block. The block starts with `import sys; sys.path.insert(0, ".")` because the script's own folder, not the repo, is on `sys.path`. It then exits non-zero unless `calc.add(2, 2) == 4`.
  - After start, `<run>/checks/AC1.py` equals the block text, and the baseline criterion has `command` and `script_sha256`.
  - `cf check` shows AC1 failing on the buggy `calc.py` and passing after the fix.
  - Editing `checks/AC1.py` makes `cf next` report `tampered`.
  - `--criteria` with a script criterion is refused (`script criteria need --spec`).
  - With `--mutation-probe on`, `cf mutate` marks AC1 as discriminating.
- **OutboxTests**
  - `cf packet` prints `outbox` ending in `outbox/report-1.json`. Write the report JSON there. `cf save-json <run> --kind report` with no `--from` is accepted and the file is gone.
  - `cf dispatch` prints a verdict outbox and a nonce. Write the verdict there, save it with no `--from`, and the run reaches PASSED.
  - A wrong-nonce verdict in the outbox is refused with exit 1, the outbox file is deleted, and `rejected/VERDICT-1-*.json` exists.
  - A missing outbox file is refused.
  - `--kind plan` with no `--from` is refused (`--from is required`).
  - `cf next` shows `outbox` in DISPATCH_WORKER.
- **NonceDispatchTests**
  - `cf/DISPATCH-1.json` has no `nonce` key. Its `nonce_sha256` equals `sha256` of the nonce printed by `cf dispatch`.
  - A verdict echoing the raw nonce passes.
  - A verdict echoing `nonce_sha256` is refused with `nonce` in the error.

## Slice s3: hosts, templates, skill and docs
Writes:
- `src/councilflow/adapters/claude_code.py`
- `src/councilflow/adapters/codex.py`
- `src/councilflow/adapters/base.py`
- `src/councilflow/templates/worker.md`
- `src/councilflow/templates/verifier.md`
- `src/councilflow/templates/lead.SKILL.md`
- `src/councilflow/templates/exec.SKILL.md`
- `src/councilflow/templates/think.SKILL.md`
- `src/councilflow/builtin_skills/cf-criteria-discipline/SKILL.md`
- `lib/docs/councilflow-3.0/05-spec.md`
- `lib/docs/councilflow-3.0/02-architecture.md`
- `lib/docs/councilflow-3.0/12-owner-additions.md`
- `src/tests/test_ceremony_text.py`

### s3.1 Adapters
- `claude_code.TOOLS["verifier"] = "Read, Grep, Glob, Bash, Write"`. The planner stays `Read, Grep, Glob`. The verifier `DESCRIPTION` says "never edits code".
- Claude Code "On this host" text:
  - Replace the stdin line and the "return their JSON in their final message" line.
  - New text: the Worker and Verifier write their JSON to the outbox path in their task and reply `saved <path>`. The Lead then runs `cf save-json <run> --kind report|verdict` with no `--from`. The Planner returns JSON in its final message, saved with `--from -`.
- `base.FOOTER`:
  - Worker: changes only `writes` plus its outbox file; writes its JSON to the outbox path it was given; its final message is the single line `saved <path>`.
  - Verifier: never edits repository files; writes only its verdict JSON, echoing the nonce the Lead gave it, to the outbox path; final message `saved <path>`.
  - Planner footer unchanged.
- `codex.py`:
  - `READ_ONLY` keeps the phrase `read-only by contract`, but allows writing only the outbox JSON.
  - Add one outbox bullet to the Codex Lead text. The outbox is under `.councilflow/`, so it is not a repo scope change.
  - There is no Codex tool list to change.

### s3.2 Templates
- `worker.md`: report JSON goes to the outbox path from the task. The reply is one line, `saved <path>`.
- `verifier.md`:
  - The `nonce` value is "the nonce in your task (the dispatch file stores only its hash)".
  - The verdict is written to the outbox path from the task. The reply is `saved <path>`.
  - Evidence refs may use `checks/AC1.py` for script criteria.
- `lead.SKILL.md` steps 6 and 7 and `exec.SKILL.md` steps 4 and 5:
  - Drop `--from` for report and verdict.
  - Give the Worker the outbox path printed by `cf packet`.
  - Give the Verifier the nonce and the outbox path printed by `cf dispatch`.
  - If a role does not reply `saved <path>` or the file is absent, treat it as a failed role (the existing "fresh instance once" rule).
  - Plan and slices still use `--from -`.
  - Neither file may contain `--kind report --from` or `--kind verdict --from` any more.
- `think.SKILL.md`:
  - Spec `writes` may contain `dir/**` to cover a folder's current files (new files stay outside scope).
  - A criterion may use `"script": "AC1.py"` with a fenced block opened by ```` ```python cf-check AC1 ````, instead of `command`.
- `cf-criteria-discipline/SKILL.md`: add a short paragraph.
  - Use a script when the check needs more than one statement.
  - The script runs from the repo root, but its own folder is the one on `sys.path`, so use `sys.path.insert(0, ".")` or subprocess.
  - It exits non-zero to fail, is Python only, and counts as a command for "fails before the change".

### s3.3 Docs
Do not touch Gate 3 or ADR-001.
- `05-spec.md`:
  - The `save-json` row: `--from <file>` is optional for report and verdict, which are read from `<run>/outbox/<kind>-<attempt>.json`.
  - The `dispatch-aN.json` line (~112): `{nonce_sha256, attempt, ...}`. The raw nonce is printed once by `cf dispatch`.
  - Add `outbox` to the dispatch row.
- `02-architecture.md`:
  - Dispatch row: "Verifier nonce hash + file hashes".
  - Add an `outbox/` row: written by roles, never hashed, consumed and deleted by `cf save-json`.
  - Mention the orphan check (3.1+).
- `12-owner-additions.md` (~line 76): add the sentence "`cf` chooses the outbox path (`<run>/outbox/<kind>-<attempt>.json`); roles never choose paths."

### s3.4 Tests: `src/tests/test_ceremony_text.py`
- **HostTests**
  - Use `RepoCase` and `ClaudeCode().files(...)` for the Claude Code files; the Codex files come from `Codex().files(...)`.
  - The Claude verifier agent's `tools:` line contains `Write`, and the planner's does not.
  - The generated Lead text contains `outbox`.
  - The Codex verifier instructions contain both `read-only by contract` and `outbox`.
- **TemplateTests**
  - The exact strings from s3.2: `outbox` in `worker.md`, `verifier.md`, `lead.SKILL.md` and `exec.SKILL.md`; `saved <path>` in `worker.md` and `verifier.md`.
  - `lead.SKILL.md` and `exec.SKILL.md` do not contain `--kind report --from` or `--kind verdict --from`.
  - `cf-check` appears in `think.SKILL.md` and in the criteria skill.
  - `/**` appears in `think.SKILL.md`.
- **DocsTests**
  - `05-spec.md` contains `nonce_sha256` and `<run>/outbox/`.
  - `02-architecture.md` contains `outbox/`.
  - `12-owner-additions.md` contains `chooses the outbox path`.

## Criteria discipline notes
- Every command is repo-relative and well under 120 s: the module runs 5 to 15 s (estimate).
- Each new-test command fails before the change because its test module does not exist. `unittest discover` then runs 0 tests and exits 5 on Python 3.12, and the tests would fail on the old code anyway. Run `cf think save` after editing and confirm none of them is reported as already passing.
- AC12 to AC14 are prose guards or regression suites, which always pass before the change, so they must not be commands.

```json cf-spec
{
  "schema": "cf3-spec-1",
  "task": "Cut CouncilFlow ceremony without weakening any guardrail: live findings cache, dir/** write globs expanded by cf start, python check scripts, role outbox files named by cf, hashed dispatch nonce, orphan-artifact tamper check, Write tool for the Verifier, with templates and docs updated.",
  "workdir": ".",
  "criteria": [
    {"id": "AC1", "text": "Folder-glob expansion in spec.py: dir/** expands to the exact tracked plus untracked file list, refuses empty matches, refuses more than the cap unless allowed, rejects other wildcard forms, and also expands slice writes", "command": "python -m unittest discover -s src/tests -p test_ceremony_core.py -k ExpandTests"},
    {"id": "AC2", "text": "Check-script spec parsing: python cf-check blocks are matched to script criteria; orphan, missing, duplicate, blank, both-command-and-script and misnamed scripts are refused", "command": "python -m unittest discover -s src/tests -p test_ceremony_core.py -k ScriptSpecTests"},
    {"id": "AC3", "text": "state.verify flags unrecorded PACKET/REPORT/VERDICT-like files in role folders as Tampered only for cf_version >= 3.1, and gates.nonce_ok compares sha256 of the verdict nonce with nonce_sha256 (old raw-nonce dispatches still work)", "command": "python -m unittest discover -s src/tests -p test_ceremony_core.py -k OrphanTests -k NonceTests"},
    {"id": "AC4", "text": "A saved report with findings is rendered to .councilflow/cache/findings.md immediately, a refused report adds nothing, and cf packet prints findings_path", "command": "python -m unittest discover -s src/tests -p test_ceremony.py -k LiveFindingsTests"},
    {"id": "AC5", "text": "cf start expands dir/** into exact baseline writes and prints counts; cf packet accepts only declared globs and freezes exact files; new files in the folder are scope problems; empty and over-cap expansions are refused and --allow-large-expansion lifts the cap", "command": "python -m unittest discover -s src/tests -p test_ceremony.py -k ExpansionStartTests"},
    {"id": "AC6", "text": "A script criterion is written into the run under checks/ inside the ledger transaction, pinned by script_sha256, run by cf check, tamper-evident, refused without --spec, and usable by the mutation probe", "command": "python -m unittest discover -s src/tests -p test_ceremony.py -k ScriptRunTests"},
    {"id": "AC7", "text": "Report and verdict are saved from the cf-named outbox path with no --from; the outbox file is deleted after accept or reject (rejects keep a copy in rejected/); plan and slices still require --from; cf packet, dispatch and next print the outbox path", "command": "python -m unittest discover -s src/tests -p test_ceremony.py -k OutboxTests"},
    {"id": "AC8", "text": "cf dispatch stores only nonce_sha256 in the dispatch artifact and prints the raw nonce once; a verdict echoing the raw nonce is accepted and one echoing the hash is refused", "command": "python -m unittest discover -s src/tests -p test_ceremony.py -k NonceDispatchTests"},
    {"id": "AC9", "text": "Claude Code adapter gives the Verifier the Write tool while the Planner stays read-only, the generated host text describes the outbox flow, and the Codex verifier text keeps read-only by contract and mentions the outbox", "command": "python -m unittest discover -s src/tests -p test_ceremony_text.py -k HostTests"},
    {"id": "AC10", "text": "Templates and the criteria skill carry the exact new wording: outbox and saved <path> for Worker and Verifier, no --from for report and verdict in lead and exec skills, cf-check and /** guidance in think and the criteria skill", "command": "python -m unittest discover -s src/tests -p test_ceremony_text.py -k TemplateTests"},
    {"id": "AC11", "text": "05-spec.md, 02-architecture.md and 12-owner-additions.md describe nonce_sha256, the outbox folder and that cf chooses the outbox path", "command": "python -m unittest discover -s src/tests -p test_ceremony_text.py -k DocsTests"},
    {"id": "AC12", "text": "Guard (inspected by the Verifier with git status/diff): nothing under lib/docs/gate3/ and lib/docs/decisions/CHARTER-AMENDMENT-001.md changed; no commit, push, install or release happened; only files listed in the spec writes changed; no guardrail was loosened (the nonce, scope, pin, tamper and attempt-limit gates all still refuse as before)."},
    {"id": "AC13", "text": "Regression, run by the Worker and independently by the Verifier, each separately with discover -p (each under 120 s): test_lifecycle.py, test_invariants.py, test_spec.py, test_slices.py, test_mutation.py, test_pause_resume.py, test_crash_consistency.py. All pass; any edit to an existing test only adapts it to the hashed nonce and is justified in the report."},
    {"id": "AC14", "text": "Regression, run separately with discover -p: test_adapters.py, test_installer.py, test_skills.py, test_release.py, test_bin.py, test_adapt.py, test_stack.py. All pass."}
  ],
  "writes": [
    "lib/docs/councilflow-3.0/02-architecture.md",
    "lib/docs/councilflow-3.0/05-spec.md",
    "lib/docs/councilflow-3.0/12-owner-additions.md",
    "src/councilflow/adapters/base.py",
    "src/councilflow/adapters/claude_code.py",
    "src/councilflow/adapters/codex.py",
    "src/councilflow/artifacts.py",
    "src/councilflow/builtin_skills/cf-criteria-discipline/SKILL.md",
    "src/councilflow/cli.py",
    "src/councilflow/gates.py",
    "src/councilflow/spec.py",
    "src/councilflow/state.py",
    "src/councilflow/templates/exec.SKILL.md",
    "src/councilflow/templates/lead.SKILL.md",
    "src/councilflow/templates/think.SKILL.md",
    "src/councilflow/templates/verifier.md",
    "src/councilflow/templates/worker.md",
    "src/tests/helpers.py",
    "src/tests/test_ceremony.py",
    "src/tests/test_ceremony_core.py",
    "src/tests/test_ceremony_text.py"
  ],
  "slices": [
    {"slice_id": "s1", "goal": "Core library: dir/** expansion, check-script parsing and helpers, orphan-artifact tamper check (3.1+), hashed-nonce comparison, with direct unit tests",
     "writes": ["src/councilflow/artifacts.py", "src/councilflow/gates.py", "src/councilflow/spec.py", "src/councilflow/state.py", "src/tests/test_ceremony_core.py"],
     "depends_on": [], "criteria": ["AC1", "AC2", "AC3", "AC13"]},
    {"slice_id": "s2", "goal": "cli.py wiring: live findings, expansion at start and packet, script criteria in the run, outbox save/print/delete, hashed nonce in dispatch; helpers.py captures the dispatch nonce",
     "writes": ["src/councilflow/cli.py", "src/tests/helpers.py", "src/tests/test_ceremony.py"],
     "depends_on": ["s1"], "criteria": ["AC4", "AC5", "AC6", "AC7", "AC8", "AC13"]},
    {"slice_id": "s3", "goal": "Hosts, templates, criteria skill and docs: Verifier Write tool, outbox wording and generated host text, script and glob guidance, nonce and outbox docs",
     "writes": ["lib/docs/councilflow-3.0/02-architecture.md", "lib/docs/councilflow-3.0/05-spec.md", "lib/docs/councilflow-3.0/12-owner-additions.md", "src/councilflow/adapters/base.py", "src/councilflow/adapters/claude_code.py", "src/councilflow/adapters/codex.py", "src/councilflow/builtin_skills/cf-criteria-discipline/SKILL.md", "src/councilflow/templates/exec.SKILL.md", "src/councilflow/templates/lead.SKILL.md", "src/councilflow/templates/think.SKILL.md", "src/councilflow/templates/verifier.md", "src/councilflow/templates/worker.md", "src/tests/test_ceremony_text.py"],
     "depends_on": ["s2"], "criteria": ["AC9", "AC10", "AC11", "AC12", "AC14"]}
  ],
  "skills": []
}
```

