// Scripted walkthroughs of the CouncilFlow 2.x loop. Not a live run: every step is written
// here by hand from docs/councilflow-2.0.md and plugins/councilflow/skills/flow/SKILL.md.

export type Role = 'owner' | 'lead' | 'planner' | 'worker' | 'verifier'
export type Tone = 'neutral' | 'pass' | 'fail'

export interface Step {
  from: Role
  to: Role
  title: string
  detail: string
  file?: string
  tone?: Tone
  attempt?: number
}

export interface Scenario {
  id: string
  label: string
  blurb: string
  outcome: 'verified' | 'escalated' | 'unchecked'
  steps: Step[]
}

const TASK = 'Add slugify(text) to utils.py with tests'

const pin: Step[] = [
  { from: 'owner', to: 'lead', title: 'You hand over a task', detail: `"${TASK}". The Lead is your main Claude Code session, started with /councilflow:flow.` },
  { from: 'lead', to: 'lead', title: 'Lead pins the acceptance criteria', detail: 'Two to six observable criteria, each with an optional shell command. cf.py start hashes them (SHA-256). Every later packet and retry must match this pin exactly.', file: 'baseline.json' },
  { from: 'lead', to: 'lead', title: 'Classify, ADHD rule, preflight', detail: 'cf.py classify picks the category from files and criteria (here: backend). The ADHD rule decides whether a divergent Planner is needed (not here). Preflight checks Headroom, the semantic router and Codebase Memory; a down service stops the run.', file: 'preflight.json' },
]

function attempt(n: number, pass: boolean): Step[] {
  const fresh = n === 1 ? 'A fresh Worker' : `A new, fresh Worker (attempt ${n})`
  return [
    { from: 'lead', to: 'worker', attempt: n, title: `Packet for attempt ${n}`, detail: `${fresh} gets the packet: files, the pinned criteria verbatim, commands${n > 1 ? ' and the prior failure' : ''}. It never sees earlier Workers' context.`, file: `packet-a${n}.json` },
    { from: 'worker', to: 'lead', attempt: n, title: 'Worker reports', detail: 'Changed files and the commands it ran. A report that carries a verdict, "approved" or a self-review is rejected: the Worker cannot grade itself.', file: `report-a${n}.json` },
    { from: 'lead', to: 'lead', attempt: n, tone: pass ? 'pass' : 'fail', title: pass ? 'Command check passes' : 'Command check fails', detail: pass ? 'cf.py check reruns every criterion command. All exit 0. This is recorded as independent: false; it is not the verdict.' : 'cf.py check reruns the criterion commands. AC3 exits non-zero. The Verifier still judges the attempt.', file: `check-a${n}.json` },
    ...(pass ? [{ from: 'lead', to: 'lead', attempt: n, title: 'Mutation check', detail: 'cf.py mutate reverts the changed files in a throwaway copy and reruns each command. If the command still passes without the change, it proves nothing and the Verifier must justify it as a regression guard.', file: `mutation-a${n}.json` } as Step] : []),
    { from: 'lead', to: 'verifier', attempt: n, title: 'Independent Verifier dispatched', detail: 'A separate agent with fresh context and no Edit/Write tools. The dispatch record binds a one-time nonce to the hashes of the packet, report, check and mutation files.', file: `dispatch-a${n}.json` },
    { from: 'verifier', to: 'lead', attempt: n, tone: pass ? 'pass' : 'fail', title: pass ? 'Verdict: PASS' : 'Verdict: FAIL', detail: pass ? 'It reran the commands and inspected the change. Each criterion states its basis (observed or inference). The verdict echoes the nonce.' : 'AC3 fails with observed evidence. A FAIL must list corrections, and a valid FAIL can never be re-rolled into a PASS.', file: `verdict-a${n}.json` },
  ]
}

const verified: Step = { from: 'lead', to: 'owner', tone: 'pass', title: 'end verified', detail: 'cf.py end re-derives completion from the run directory: pin, contiguous attempts, valid report, passing check, mutation result, nonce-bound PASS, bundles and model evidence. Only then is the run verified.' }

export const scenarios: Scenario[] = [
  {
    id: 'planned',
    label: 'Planner runs',
    blurb: 'A task that touches more than three files or has a criterion without a command, so the size gate requires a Planner.',
    outcome: 'verified',
    steps: [
      ...pin,
      { from: 'lead', to: 'planner', title: 'Planner dispatched', detail: 'cf.py resolve names the agent and its preloaded skill bundle. The Planner decomposes the work, lists risks and recommends a Worker model. It is read-only.' },
      { from: 'planner', to: 'lead', title: 'Packet draft returned', detail: 'cf.py packet validates the draft and routes it with the semantic router, which sets a minimum Worker tier and the Verifier tier.', file: 'draft.json' },
      ...attempt(1, true),
      verified,
    ],
  },
  {
    id: 'retry',
    label: 'Fail, then retry',
    blurb: 'Mirrors the shape of a recorded live run, where the owner staged an incomplete first attempt: the check and the Verifier caught it, a fresh Worker fixed it, verified on attempt 2.',
    outcome: 'verified',
    steps: [
      ...pin,
      { from: 'lead', to: 'lead', title: 'Planner skipped by the size gate', detail: 'Every criterion has a command and the packet names at most three files, so the Lead writes the draft itself. Nothing else is skipped: check, mutation check and Verifier still run.', file: 'draft.json' },
      ...attempt(1, false),
      { from: 'lead', to: 'lead', title: 'Retry with the same pin', detail: 'cf.py retry builds attempt 2 with identical criteria plus prior_failure. Changing a criterion here is refused.' },
      ...attempt(2, true),
      verified,
    ],
  },
  {
    id: 'escalate',
    label: 'Three failures',
    blurb: 'When three attempts fail, CouncilFlow stops and hands the decision back to you instead of lowering the bar.',
    outcome: 'escalated',
    steps: [
      ...pin,
      { from: 'lead', to: 'lead', title: 'Planner skipped by the size gate', detail: 'Small, command-checked task. The draft is written by the Lead.', file: 'draft.json' },
      ...attempt(1, false),
      ...attempt(2, false),
      ...attempt(3, false),
      { from: 'lead', to: 'owner', tone: 'fail', title: 'Escalated to you', detail: 'Three attempts is the limit. The run ends escalated with every packet, report and verdict kept in the run directory, so you can see exactly what failed and why.' },
    ],
  },
  {
    id: 'solo',
    label: 'Without CouncilFlow',
    blurb: 'The same task with one agent doing everything. Shown for contrast, not as a measured comparison.',
    outcome: 'unchecked',
    steps: [
      { from: 'owner', to: 'worker', title: 'You hand over a task', detail: `"${TASK}". One agent session receives it.` },
      { from: 'worker', to: 'worker', title: 'Agent writes the criteria in its head', detail: 'There is no pinned definition of done. It can quietly change as the work goes on.' },
      { from: 'worker', to: 'worker', title: 'Agent edits the code', detail: 'Same context that will judge the result.' },
      { from: 'worker', to: 'worker', title: 'Agent runs a test it chose', detail: 'Nothing checks whether that test would fail without the change.' },
      { from: 'worker', to: 'owner', tone: 'neutral', title: 'Agent reports "done"', detail: 'The claim and the check come from the same place. Whether it holds is left to you.' },
    ],
  },
]

export const roleInfo: Record<Role, { name: string; does: string; never: string }> = {
  owner: { name: 'You (Owner)', does: 'Give the task, answer questions, decide when a run escalates.', never: 'Relay outputs between agents by hand.' },
  lead: { name: 'Lead', does: 'Your main session. Pins criteria, classifies, runs preflight, dispatches every role, runs cf.py, ends the run.', never: 'Implement while it has delegated, or call a run verified without evidence.' },
  planner: { name: 'Planner', does: 'Decomposes the task, finds risks, drafts the Worker packet and recommends a model. Read-only.', never: 'Change the pinned criteria, edit code, or choose who grades its plan.' },
  worker: { name: 'Worker', does: 'A fresh instance per attempt. Implements the pinned criteria and reports changed files and commands.', never: 'Issue a verdict, approve its own work, or claim skills were loaded.' },
  verifier: { name: 'Verifier', does: 'Reruns commands, inspects the change, states the basis of each result, echoes the dispatch nonce.', never: 'Edit code (no Edit/Write tools) or pass a criterion whose command it judged meaningless.' },
}
