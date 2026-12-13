# 02 — Target Architecture (CouncilFlow 3.0)

CouncilFlow 3.0 is a **boring, reliable 4-role workflow skeleton** backed by a cross-platform Python CLI (`cf`). It separates **workflow integrity** (owned by `cf` and the Lead) from **domain skills and tools** (plugged in by the user).

---

## 1. Roles & Strict Boundaries

Only **four roles** exist, preserving the proven 2.x separation of duties:

| Role | Context | Responsibility | Hard Boundary |
| :--- | :--- | :--- | :--- |
| **Owner** | Human | Sets goal/constraints, answers escalations, approves risky/blocked actions. | Never relays messages between agents. |
| **Lead** | Main session (resumable) | Pins criteria, runs `cf` state transitions, dispatches roles, talks to Owner. | Never writes Worker code; never self-approves; never edits `cf`-owned state files. |
| **Planner** | Fresh subagent (optional) | Breaks down tasks into files/slices, identifies risks, drafts packet. | Skipped when all criteria have commands and ≤3 files are touched. Never talks to Owner. |
| **Worker** | Fresh subagent per attempt | Implements pinned criteria within declared `writes` scope, runs tests, reports `changed_files`. | Never edits criteria; never issues a verdict or self-approves. |
| **Verifier** | Fresh subagent (independent) | Reruns commands, inspects diff, assesses whether commands are meaningful, emits nonce-bound verdict. | Never edits code; receives no Planner history; cannot pass against a failing `check`. |

**Owner Communication Rule (Goal 6):** Only the **Lead** talks to the Owner. Subagents return structured JSON to the Lead. The Lead escalates to the Owner **only** when:
1. A mandatory preflight/mid-run tool or plugin fails (`PAUSED`).
2. A scope violation or `wrong_criteria` blocker occurs (`ask_owner`).
3. Max attempts (default 3) are exhausted (`escalate`).
4. An irreversible/high-risk decision is encountered (e.g., destructive migration, external API publish, auth/security boundary change not already authorized in the criteria).

---

## 2. Lifecycle State Machine

```text
  [START] ──(cf start)──> [PREFLIGHT]
                               │
                 ┌─────────────┴─────────────┐
                 ▼ (ok / skipped)            ▼ (missing required tool/plugin)
           [PLANNING] ──(skip gate)──┐   [PAUSED] ──(Owner fix/skip/abort)──┐
                 │                   │       ▲                              │
                 ▼ (cf packet)       ▼       │ (mid-run tool/plugin error)  │
           [DISPATCH_WORKER] <───────┴───────┴──────────────────────────────┘
                 │
                 ▼ (worker done)
           [RUN_CHECK & MUTATE]
                 │
                 ▼ (cf dispatch)
           [DISPATCH_VERIFIER]
                 │
        ┌────────┴────────┐
        ▼ (PASS)          ▼ (FAIL)
    [VERIFIED]      [RETRY / ESCALATE]
                          │ (attempt < max)
                          └──────────────────> [DISPATCH_WORKER]
```

### State Persistence (`.councilflow/v3/<run-id>/`)

All state lives on disk so a **2-hour run** can survive Lead compaction, session restarts, or mid-run pauses:

- `run.json` — Single-file state summary (`run_id`, `status`: `RUNNING | PAUSED | VERIFIED | ESCALATED | ABANDONED`, `attempt`, `current_step`, `pause_reason`, `pause_options`, `active_slice`).
- `baseline.json` — Pinned acceptance criteria (`id`, `text`, `command`, `timeout`), `max_attempts`, and SHA-256 pin.
- `skills-snapshot.json` — Copy of the user's `skills-profile.json` used for this run (prevents mid-run config drift).
- `packet-aN.json`, `report-aN.json`, `check-aN.json`, `mutation-aN.json`, `dispatch-aN.json`, `verdict-aN.json` — Per-attempt immutable artifacts (superseded invalid files moved to `rejected/`).
- `checkpoint.md` — Compact (<2 KB) Lead handoff summary updated at each stage transition so `cf resume <run-id>` can rehydrate a fresh Lead session in seconds.

---

## 3. Mid-Run Plugin Failure & Pause/Resume Flow (Goal 5)

**Design Principle:** Do not run slow, expensive probes for everything up front, and never crash or abandon a 90-minute run if a plugin breaks mid-task.

1. **Lightweight Pre-Run Check (`cf preflight`):**
   - Runs **only** on tools/MCPs/skills declared in the user's active `skills-profile.json` for the selected categories.
   - Target latency: **< 2 seconds** (local file/CLI/port checks only; no LLM calls).
   - If a tool is missing before start, transitions immediately to `PAUSED` with options: `[Fix & Retry]`, `[Skip for this run]`, `[Abort]`.
2. **Mid-Task Plugin/Tool Failure:**
   - If a Worker, Verifier, or Lead reports a tool/plugin failure (`blocker_kind: "tool_unavailable"` or MCP/CLI error):
   - Lead runs `cf pause <run-id> --reason "<detail>" --plugin "<id>" --offer "<fix command or fallback>"`.
   - `run.json` transitions to `PAUSED` (preserving `attempt`, `packet-aN.json`, and all prior evidence).
   - **Lead tells the Owner once:** what failed, the proposed fix (e.g., *"Run `npx ...` or restart MCP"*), and asks whether to **Retry**, **Continue without `<plugin>` (degraded)**, or **Abort**.
   - **Resume (`cf resume <run-id> --decision retry|skip|abort`):** Restores state from `run.json` + `checkpoint.md` and outputs the exact `next` action without re-running completed attempts or losing context.

---

## 4. Gates & What Failure Each Prevents (Anti-Bloat Rule)

Every gate retained or added in 3.0 must justify its token/complexity cost by naming the exact failure it prevents:

| Gate / Artifact | Failure It Prevents | Kept from 2.x / New in 3.0 |
| :--- | :--- | :--- |
| **`baseline.json` (Criteria Pin)** | Worker or retry silently dropping or weakening failing acceptance criteria. | Kept (2.x) |
| **`check-aN.json` (`independent: false`)** | Treating a bare exit-0 shell command as a final Verifier approval. | Kept (2.x) |
| **`mutation-aN.json` (Mutation Probe)** | Tautological tests/commands that pass even when Worker changes are reverted. | Kept (2.x), made cross-platform (`sys.executable`, fixed POSIX tree kill) |
| **`dispatch-aN.json` (Nonce + File Hashes)** | Stale, hand-written, or cross-attempt verdicts; silent editing of files after verification. | Kept (2.x) |
| **`locked_outcome: "FAIL"`** | Lead re-dispatching a Verifier after an invalid FAIL verdict to "shop" for a PASS. | Kept (2.x) |
| **Scope Gate (`writes` vs. actual diff)** | Worker making unrequested edits outside declared scope (caught via git/snapshot, not self-report). | Kept (2.x) |
| **`PAUSED` State & `cf pause` / `cf resume`** | Losing 1+ hours of work or forcing silent degradation when a plugin fails mid-run. | **New (3.0)** |
| **`checkpoint.md` (Compact Handoff)** | Lead context rot on 2-hour runs; enables clean Lead restart/compaction recovery. | **New (3.0)** |
| **20 Combinatorial Agent Files** | *Removed.* Replaced by 4 role templates + dynamic packet/adapter skill injection. | **Removed** |
| **Mandatory Headroom Hook Blocker** | *Removed.* Blocked runs on `tool-log.jsonl` without verified live-run benefit. | **Removed** |
| **Mandatory Hash-Pinning (`capabilities.lock.json`)** | *Removed from default path.* Moved to opt-in `--strict-pins` flag. | **Demoted to Opt-In** |

---

## 5. Long-Run Context Rot Prevention (Goal 7)

Instead of requiring an external compression proxy or MCP server (`Headroom`), 3.0 prevents Lead context rot structurally:

1. **Pointer-Only Lead Loop:** `cf next` returns file paths and compact 5-line JSON statuses—never raw diffs, full test logs, or full file contents.
2. **Fresh Subagent Contexts:** Every Planner, Worker, and Verifier starts with a clean context window containing only the current packet/evidence paths.
3. **Rolling `checkpoint.md` + `cf resume`:** After every attempt or every ~20 minutes of elapsed run time, `cf` updates `checkpoint.md` (<2 KB). If the Lead's context approaches host limits (or the host compacts), the Lead (or a fresh session) runs `cf resume <run-id>` and continues from the exact state without re-reading earlier attempts' logs.
4. **Optional Compression Plugin:** Users who *want* Headroom or another compressor can register it in `skills-profile.json` as an optional `context` plugin; `cf` never blocks on it.

---

## 6. Undecided Items: Evaluation & Recommendations

### A. Multiple Workers & Model Tiering
- **Evidence check `[VERIFIED]`:** Neither `experiments/direct-vs-councilflow/` nor `experiments/verifier-tier/` has been run with live models (`D-14`). There is zero empirical proof in the repo that splitting work across cheap/strong models reduces `CPAT = cost_per_attempt / acceptance_probability`.
- **Recommendation:**
  - **M1–M3:** Single-lane sequential Worker per attempt. Simple, user-configurable model defaults (`Planner: strong`, `Worker: standard` or `strong` on high-risk rules, `Verifier: strong`).
  - **M4:** Add **sequential slices** (adapted from `ADR-001` without SQLite): large tasks split into 2–4 small packets executed one after another with independent verification per slice, keeping each Worker's context small.
  - **M5 (Optional):** Bounded parallel Workers *only* for disjoint `writes` slices on hosts that support parallel subagents (Claude Code, Codex, Cursor), gated behind `--parallel` and benchmarked against sequential runs.

### B. Lead Context Compression (e.g., Headroom)
- **Evidence check `[VERIFIED]`:** Headroom MCP live-run benefit is **UNVERIFIED**, and its mandatory `tool-log.jsonl` gate was a major source of 2.x complexity and Windows/Python-PATH coupling.
- **Recommendation:** **Do not make Headroom a core dependency.** Structural pointer-passing + `cf resume` solves 2-hour runs natively on every host. Support Headroom only as an optional user plugin.
