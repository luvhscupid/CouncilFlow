---
name: tdd-worker
description: Example CouncilFlow role implementation. A Worker that writes a failing test first, records it, then makes it pass.
---

# TDD Worker (example pack, outside the CouncilFlow core)

1. Before changing code, add or pick a test that fails for the reason in the packet objective.
2. Run it and save its failing output to a file inside the packet's `writes` (for example `red-test.txt`).
3. Make the smallest change that turns it green. Run it again.
4. In your report put `"evidence": {"red_test_path": "<that file>"}` and list `tdd-worker` in `skills_read`.
