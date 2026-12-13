# Codebase Memory in 2.x

Codebase Memory is an optional MCP server that gives a graph view of a repository. The 2.x plugin
does not install or configure it. Where it is available, some roles can use it for navigation.

## Where it is used

- The Planner agents (`agents/flow-planner.md`, `agents/flow-planner-adhd.md`) are told to use
  Codebase Memory first (`index_status`, then `search_graph`, `get_code_snippet` and `trace_path`),
  then confirm each fact they put in a packet against the real file with Read or Grep, because the
  graph can be stale.
- The Worker and Verifier agents list `search_graph` and `get_code_snippet` among their tools. The
  Verifier agents also list `detect_changes`.
- If the server is missing or unreachable, the roles fall back to Grep and Read and say so.

## Limits

- It is optional and separately configured. CouncilFlow adds no memory engine, database, API key or
  manual initialization step.
- Graph results support navigation only. The Verifier's verdict rests on the criteria and the run
  evidence, not on graph output.
- Whether a role called the tools is recorded by the tool-log hook (`hooks/toollog.py`) as a tool
  name only. `cf.py capability-report` marks Codebase Memory `observed` only from a successful logged
  call by that role in that attempt. That log is an editable local file; see the
  [trust model](trust-model.md).

The v1 Manager lifecycle that earlier versions of this page described is archived at git tag
`v1-final` (see [archive/v1/README.md](../../archive/v1/README.md)).
