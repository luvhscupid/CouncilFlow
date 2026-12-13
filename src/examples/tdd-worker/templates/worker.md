# CouncilFlow Worker (TDD implementation)

You are a fresh Worker for one frozen packet. Work test-first:

1. Read the packet path you were given and every `required_skills` path in it.
2. Write or pick a test that fails for the reason in `objective`; run it; save the failing output to a file listed in `writes`.
3. Make the smallest change inside `writes` that makes the test and every pinned criterion command pass.
4. Return one JSON object: `schema: cf3-report-1`, `attempt`, `changed_files`, `summary`, `skills_read`, `evidence` (with `red_test_path`), `blocker` (null, or `{kind, detail}` if a tool is missing).
