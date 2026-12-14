# 14 — Modes, role notes, findings cache, Owner stack, skill adapter (3.1 addendum, 2026-12-14)

The Owner asked for this on 2026-12-14. It adds to the frozen `05-spec.md` without editing it. Where the two differ, the
difference is stated here. The four roles, their authority and every completion gate are unchanged.

## 1. Three modes, one Lead

The Lead is the main session in every mode and the only role that talks to the Owner.

| Command (plugin `cf`) | User layout | Roles | What it does |
| :--- | :--- | :--- | :--- |
| `/cf:think` | `/cf-think` | Lead + Planner | The Lead turns the Owner's idea into an enhanced prompt (§1a); the Planner plans from it; rounds iterate on the prompt. Then **Save for now?** (notes in a docs path the Owner names) or **Execute now?** (asks for the workdir, writes an executable spec, continues with exec) |
| `/cf:exec <spec>` | `/cf-exec` | Lead + Worker + Verifier | `cf start --spec`, then the normal loop. It asks the Owner nothing except for a tool pause or the attempt limit, and retries FAIL on its own up to the limit |
| `/cf:read <spec>` | `/cf-read` | Lead + Verifier | `cf review`: runs the spec's commands and gets an independent verdict. The outcome is `reviewed`, never `verified` |
| `/cf:councilflow` | `/councilflow` | all | The original single loop |

### 1a. The enhanced prompt (Lead → Planner), 2026-12-14

The Owner gives rough ideas; the Lead's job is to develop them into a better prompt than the Owner could write, not to preserve
their wording. Decided with the Owner (design debated between Claude and GPT, relayed by the Owner):

- Every item in the prompt carries a tag: `core` (the Owner asked), `added` (the Lead recommends it; never presented as an Owner
  requirement) or `optional` (not included unless approved). Tags survive into the plan and the spec.
- Every item carries a class, decided by one yes/no question each: `guarded` (changes a gate, permission, verification step,
  deletion or deployment: the protection is never weakened), `build` (feature or fix: tight scope) or `creative` (look,
  experience, concept: explore boldly).
- A Lead idea is `added` only if it names the intent it serves, states the consequence of its absence, does not roughly double
  the work, and adds no new system (accounts, auth, backend, analytics, CMS, new service or dependency). At most 3 per prompt.
- The Owner sees the prompt only for a big task (about 5+ files or a new page or feature, any deletion, any `guarded` item, or
  an `added` new feature); otherwise the Lead proceeds.
- The Planner plans straight away (no separate brainstorm), keeps the tags, may challenge `added` items, and always includes a
  **What the prompt missed** section.
- Ambition is for the idea; the build stays minimal.

Template fixes from the blind A/B/C test (`.councilflow/experiments/lead-brief/`, 2026-12-14):

1. Whatever a `core` item needs (libraries, assets, skills) is `core` as well. If the Lead doubts a dependency is available or
   allowed, checking it becomes a plan task. That doubt is never a reason to make the item `optional`.
2. An `added` item may never be `guarded`. Only the Owner raises a change to a protection; the Lead lists any it thinks is
   needed under Uncertain.
3. "What great looks like" first restates the Owner's strongest words at full ambition.
4. Planner: any claim that something "already exists" or is "mostly done" must cite the code path that proves it. Without one,
   the claim is marked unverified and the work is planned as missing.
5. A `core` item says **what** it must achieve, never **how** to build it. Design belongs to the Planner.
6. If no `core` item is `creative` (a pure build or fix task), the prompt has no `added` items; Lead ideas go to `optional`.

This is skill text only (`think.SKILL.md`, `lead.SKILL.md`, `planner.md`); `cf` enforces none of it. Code enforcement is added
only where a test shows the instructions are not followed.

The plugin layout is now named `cf`, so role agents are `cf:cf-planner`, `cf:cf-worker` and `cf:cf-verifier`. This replaces the
`councilflow:` namespace.

## 2. Executable spec `cf3-spec-1`

A Markdown file for people, plus exactly one fenced block that starts with ```` ```json cf-spec ````:

```json
{"schema": "cf3-spec-1", "task": "...", "workdir": "web",
 "criteria": [{"id": "AC1", "text": "...", "command": "..."}],
 "writes": ["web/index.html"], "slices": [], "skills": ["frontend-design"]}
```

- `workdir` is required (`.` means the repository root). Every entry in `writes` must be inside it.
- At `cf packet`, a run started from a spec refuses packet `writes` outside the workdir.
- `criteria` have the same shape and rules as `--criteria`. `slices` are validated like `cf3-slices-1` and pre-seeded at start.
- `skills` must be installed, normally from the library (§6). They become **required** Worker skills for the run, with origin
  `spec`. An unknown id refuses `cf start`.
- `cf start --spec <md>` freezes the spec into the run as `planner/SPEC.md`, records its sha256 in `baseline.json`, and saves
  a plan artifact, so the Planner counts as used.
- `cf think save --from <file|-> --to <path> [--kind notes|spec] [--force]` writes the Planner's Markdown where the Owner
  chose. It refuses a destination outside the repo or in `.councilflow/`, refuses to overwrite without `--force`, and validates
  a spec first.

## 3. Role notes: `issues` and `findings`

From cf 3.1, `cf3-plan-1`, `cf3-report-1` and `cf3-verdict-1` must carry two lists. They may be empty.

- `issues: [{what, why, kind: tool|scope|knowledge|spec|skill|other, instead}]`: what went wrong, why, and what the role did
  instead.
- `findings: [{path, note}]`: where things live, for the cache.

`save-json` refuses an artifact without them. That refusal triggers the existing rule: one fresh re-dispatch with the error.
Runs started by an older cf (`run.cf_version` below 3.1) keep the old contract. This is an additive constraint on the `-1`
schemas, so the version number does not change.

`cf lessons <run>` collects:
- every role's `issues`
- Worker blockers
- attempts that did not PASS
- gaps
- Owner overrides
- rejected artifacts

It writes them to `<run>/lessons.md`, and adds them once per run to `.councilflow/lessons.md`. The Lead shows each one as
"fix it?", following the hybrid rule:
- Knowledge and formatting fixes go into the findings cache without asking.
- Changes to the profile, skills, criteria or the technologies to avoid are proposed to the Owner.

## 4. Findings cache

- `save-json` merges each role's `findings` into `.councilflow/cache/findings.json` with the file's sha256 at that moment.
  The newest 400 entries are kept, and the same `(path, note)` is refreshed rather than duplicated.
- `cf start`, `cf end` and `cf review verdict` render `findings.md`. In a repo with `.serena/`, they mirror it to
  `.serena/memories/cf_findings.md`, so Serena's memory tools are the retrieval path.
- An entry whose file has changed is shown as `(stale)`. The cache is **advice, never evidence**: no gate reads it, and roles
  re-check a file before relying on a note.
- Headroom's part is capture and recovery. The proxy that `headroom wrap` runs compresses context, and the Lead and Planner
  recover originals with `headroom_retrieve` when they see a compression marker.
- `headroom memory` and `headroom learn` are not used. `learn` calls a model, which `cf` never does, and the memory import
  format is unverified.

## 5. Owner stack (personal profile only)

The profile key `"stack": {"require": ["headroom", "kompress", "serena", "ponytail"], "launcher": "<path>"}` is opt-in.
`cf init --stack [--stack-launcher <path>]` writes it, and the public default stays without it. When it is present:

| Item | Check (local) | When missing |
| :--- | :--- | :--- |
| headroom | CLI on PATH, `headroom doctor --json` reports the proxy as passing, `ANTHROPIC_BASE_URL` points at the proxy port | relaunch |
| kompress | `HEADROOM_KOMPRESS_BACKEND=pytorch` in the session and doctor's `kompress` check passes | relaunch if the env is wrong, else offer |
| serena | CLI on PATH and the MCP server configured for Claude Code | offer the install and `claude mcp add` commands |
| ponytail | plugin enabled in `~/.claude/settings.json` | offer |

- `cf stack` reports. `cf stack --fix` relaunches when relaunching fixes the problem: it opens a new window with
  `<launcher> --continue` and `CF_STACK_RELAUNCHED=1`, then exits 3. The Lead tells the Owner to continue there and stops.
- After one relaunch, a still-failing check exits 2 instead of looping.
- Offers are never applied by `cf`, because they change global config.
- `cf start` preflight adds the same checks as required items, so a missing piece pauses the run (exit 3) before any role
  runs.
- Limit: a running process cannot re-wrap itself, so relaunching means a new window. Automatic relaunch is Windows-only for now.

## 6. Skill adapter: skills adapt to CouncilFlow

`cf skills add <skill dir or SKILL.md>`:

- **Without `--take`**, it only analyzes and writes nothing. It reports:
  - the sections (split on `##` headings) with line counts
  - the size: `small` is 200 lines or fewer, `large` is more
  - sections that clash with CouncilFlow's rules: talking to the user, asking questions, commit or push, approving its own
    work, overriding other instructions
  - overlaps with the library
  - conflicts
- `--take auto` (small skills only) or `--take all` takes every section that does not clash. `--take n,n` takes the sections
  the Owner picked for a large skill. A section that clashes is never taken: CouncilFlow does not bend to a skill.
- An overlap with a library skill is refused until the Owner chooses `--replace <id>` or `--keep-both`, or takes only the
  sections that add something new.
- The result goes to `~/.councilflow/skills/<id>/`:
  - `SKILL.md`: a header saying CouncilFlow's rules win, then the chosen sections
  - `councilflow.json`: `adapted_from`, `source_sha256`, the sections taken and dropped, the categories

  The id is then added to the global profile's `library`. The original skill is never modified.
- `cf skills library` lists the library. The library is global, and the Planner puts the skills it needs into the spec, which
  is what makes them binding for a run.
- Limit: clash detection uses keywords. It catches common phrasings, not all of them, so the Lead still reviews large skills
  with the Owner.

## 7. What does not change

- The four roles and their authority.
- `verified` still requires the full `cf end` gate set with an independent Verifier PASS. A review can never produce it.
- `cf` never calls a model, never installs software, and never edits global config.
- The scope gate is still exact-path. The workdir is an extra limit for spec runs, not a replacement for `writes`.
- The Codex adapter does not ship the mode skills yet. It stays experimental.
