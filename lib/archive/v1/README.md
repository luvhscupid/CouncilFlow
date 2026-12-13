# CouncilFlow v1 (archived)

v1 is the Codex-native skill `$council-flow` with the five-role chain Planner,
Manager, Worker, Tester, Reviewer. It is **unsupported and unmaintained**.

The full source is kept at the annotated git tag `v1-final` (commit `457688f`). To
retrieve the skill and its Codex role files:

```sh
git archive v1-final .agents/skills/council-flow .codex/agents | tar -x
```

The tag also carries the v1 release assets (`dist/council-flow.zip`) and
`tools/build_release.py`.

## Removed documentation pages

These pages documented only v1 code and were removed from `docs/technical/`. Each is retrievable at
tag `v1-final`, for example `git show v1-final:docs/technical/host-packages.md`, or all together with
`git archive v1-final docs/technical`:

- `claude-code-plugin.md` (the `/councilflow:run` plugin command)
- `efficiency-helpers.md` (the v1 efficiency recorder and digest helpers)
- `structured-communication.md` (the v1 message contracts and role definitions)
- `host-packages.md` (the Codex and v1 Claude packages)

Active development is **2.x**: the Claude Code plugin, invoked with
`/councilflow:flow`, under `plugins/councilflow/`. Start at the repository README.

License: the repository `LICENSE` (MIT).
