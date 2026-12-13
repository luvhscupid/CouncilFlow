The todo list now persists between runs, and the run ended as `verified` with one Worker attempt. `CF end` accepted the run.

**What changed**
- **Design:** the ADHD rule fired and the Planner ran real parallel Agent branches. It chose a JSON file that is rewritten atomically on every change. It rejected SQLite and the append-only JSON-lines log, with its reasons recorded in `adhd-result.json` and `draft.json`.
- **`storage.py` (new):** `load` returns an empty list if the file is missing, unreadable, corrupt or the wrong shape. `save` writes a temp file and swaps it in with `os.replace`.
- **`todo.py`:** reads `TODO_STORE` on every call and loads, changes and saves the list. If `TODO_STORE` is unset or empty, it keeps today's in-memory behaviour and writes no file.
- **`tests/test_storage.py` (new):** 9 tests in the full suite pass.
- **`cli.py`:** unchanged; the Worker didn't need to touch it.

**Evidence per criterion** (in `.councilflow/v2/persist-todo/`)
- **AC1:** `python tests/check_persist.py` printed "persist ok" and exited 0. The CF check (`check-a1.json`) and the Verifier's own rerun agree.
- **AC2:** `python tests/check_corrupt.py` printed "corrupt ok" and exited 0. The Verifier also tried other bad store contents, such as `{"a":1}` and `42`, and both started an empty list.
- **AC3:** `python -m unittest discover -s tests` ran 9 tests, all OK.
- **Verdict:** PASS, carrying the matching nonce, in `verdict-a1.json`. The Verifier judged every criterion command meaningful.
- **Host evidence:** the debug log shows each role got its expected skills preloaded, nothing missing, on `claude-sonnet-5-5`.

**What went wrong along the way**
- The first ADHD Planner turned each criterion's `command` into a `check`, and CF rejected that draft. The rejected copy is in `rejected/`. I didn't edit it; I sent the task to a fresh ADHD Planner, which kept the criteria exactly and passed.
- The run cost 141,869 tokens across three dispatches. The first Planner dispatch was logged with 0 tokens because I didn't have its count, so it isn't in that total.
- I recorded the Planner's host evidence three times at attempt 0, so only the last record (for the second Planner) is kept.
- CF raised the Worker's effort from the Planner's medium to the high floor.

**Not verified or assumed**
- The run directory doesn't prove the skills actually took effect inside each agent, only that the host preloaded them.
- The model is only as proven as the debug log shows.
- CF's command check ran in this session, not in a separate environment.
- A store that can't be read for a moment is treated as empty, so the next add would overwrite good data. The Planner accepted this trade-off.
- Two processes writing at once can lose an update, because there is no file lock. This is noted in a comment in `storage.py`.

Nothing is committed. `todo.py`, `storage.py`, `tests/test_storage.py` and `.councilflow/` are uncommitted changes in the working tree.
