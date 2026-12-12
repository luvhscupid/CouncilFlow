// Every claim below is sourced from the repository; the `src` fields name the file.
export const REPO = 'luvhscupid/CouncilFlow'
export const REPO_URL = `https://github.com/${REPO}`
// shortcut: links point at the 2.2 branch this site describes (brief and the tool log are not on main yet); switch to main after it merges.
export const BRANCH = 'councilflow-2.2-trust-upgrade'
export const blob = (path: string) => `${REPO_URL}/blob/${BRANCH}/${path}`

export type Maturity = 'implemented' | 'experimental' | 'planned'

export const maturityLabel: Record<Maturity, string> = {
  implemented: 'Implemented',
  experimental: 'Experimental',
  planned: 'Planned',
}

export const capabilities: { name: string; what: string; maturity: Maturity; src: string }[] = [
  { name: 'Pinned criteria', maturity: 'implemented', src: 'docs/councilflow-2.0.md', what: 'cf.py start hashes the acceptance criteria. Every packet, retry included, must match the pin, so nobody can lower the bar mid-run.' },
  { name: 'Fresh Worker per attempt', maturity: 'implemented', src: 'docs/councilflow-2.0.md', what: 'Each attempt is a new instance. Reports that carry a verdict, an approval or a self-review are rejected.' },
  { name: 'Planner size gate', maturity: 'implemented', src: 'docs/councilflow-2.0.md', what: 'The Planner is skipped only when every criterion has a command and the task names at most three files. Skipping it skips nothing else.' },
  { name: 'Command check', maturity: 'implemented', src: 'plugins/councilflow/skills/flow/scripts/cf.py', what: 'cf.py check reruns each criterion command and records the result as independent: false. It feeds the Verifier; it is never the verdict.' },
  { name: 'Mutation check', maturity: 'implemented', src: 'docs/councilflow-2.0.md', what: 'Reverts the changed files in a throwaway copy and reruns each command. A command that still passes needs an explicit regression-guard reason.' },
  { name: 'Nonce-bound verdicts', maturity: 'implemented', src: 'docs/councilflow-2.0.md', what: 'The Verifier echoes a one-time nonce tied to the hashes of the packet, report, check and mutation files. Stale or hand-written verdicts are refused.' },
  { name: 'Locked FAIL outcome', maturity: 'implemented', src: 'docs/councilflow-2.0.md', what: 'If an invalid verdict claimed FAIL, every re-dispatch of that attempt is locked to FAIL. Re-rolling cannot turn it into a PASS.' },
  { name: 'Mandatory capability bundles', maturity: 'implemented', src: 'plugins/councilflow/skills/flow/capabilities.json', what: 'One registry decides which skills each role and category preloads. A missing, disabled or drifted capability blocks the role. Nothing is substituted.' },
  { name: 'Raise-only Worker tier floor', maturity: 'implemented', src: 'plugins/councilflow/skills/flow/routes.json', what: 'A fixed tag table plus sensitive-path and keyword rules set a minimum Worker tier that nothing in the packet can lower. The Verifier always runs on opus at high effort, so the Planner never chooses who grades its plan.' },
  { name: '/councilflow:brief', maturity: 'implemented', src: 'plugins/councilflow/skills/brief/SKILL.md', what: 'Turns a vague request into an objective and criteria JSON for cf.py start. Instructions only: it edits nothing and starts no run. On the 2.2 branch, not yet on main.' },
  { name: 'Lessons report', maturity: 'implemented', src: 'docs/councilflow-2.0.md', what: 'Optional and read-only. Lists recurring failure signals across past runs with evidence paths. Suggestions are hypotheses, never applied.' },
  { name: 'Tool-use log', maturity: 'experimental', src: 'plugins/councilflow/hooks/toollog.py', what: 'A plugin hook records which tools each role called (names only). On the 2.2 branch, not yet on main. It shows a call happened, not that its result was used.' },
  { name: 'Full-stack and pixel bundles', maturity: 'experimental', src: 'docs/councilflow-2.0.md', what: 'Resolved and configured, with generated agents, but not yet exercised in a live run.' },
  { name: 'Skill-application evidence', maturity: 'experimental', src: 'docs/councilflow-2.0.md', what: 'A Verifier may cite where a Worker skill shows in the change. Optional, and it never decides PASS or FAIL.' },
  { name: 'Headroom compression in a run', maturity: 'experimental', src: 'docs/councilflow-2.0.md', what: 'MCP connectivity is a checked preflight requirement. Compression inside a live run has not been proven; a separate round-trip canary was run.' },
  { name: 'CouncilFlow 2.x on Codex', maturity: 'planned', src: 'README.md', what: 'A possible future extension. Not implemented or tested. Codex users today have the frozen v1 skill.' },
]

export interface ArchNode {
  id: string
  name: string
  group: 'role' | 'helper' | 'state' | 'infra'
  plain: string
  deep: string
  path: string
}

export const archNodes: ArchNode[] = [
  { id: 'lead', name: 'Lead', group: 'role', path: 'plugins/councilflow/skills/flow/SKILL.md', plain: 'Your main Claude Code session, following the flow skill. It is the only role that talks to you and the only one that dispatches other roles.', deep: 'Runs on Sonnet/medium from the skill frontmatter. Pins criteria, classifies, applies the ADHD rule, runs preflight, resolves bundles, dispatches the agent cf.py resolve names, records host and model evidence, and runs end verified. The gates catch mistakes, not a malicious Lead.' },
  { id: 'planner', name: 'Planner', group: 'role', path: 'plugins/councilflow/agents/flow-planner.md', plain: 'Turns the task into a work packet and lists the risks. It can read the code but cannot change it.', deep: 'Static Sonnet/high. No Bash, no Edit/Write. The ADHD variant (flow-planner-adhd) is the only role given the Agent tool, to explore divergent approaches in parallel branches when the fixed trigger rule fires.' },
  { id: 'worker', name: 'Worker', group: 'role', path: 'plugins/councilflow/agents/flow-worker.md', plain: 'Does the actual change. Every attempt gets a brand-new Worker that only sees its packet.', deep: 'Tier = max(Planner recommendation, risk floor); the floor comes from the routes.json tag table and risk rules and only rises. Category variants (frontend, Tailwind, full-stack, pixel, docs, infrastructure) differ only in their fixed skill preload list.' },
  { id: 'verifier', name: 'Verifier', group: 'role', path: 'plugins/councilflow/agents/flow-verifier.md', plain: 'Checks the change with its own eyes: reruns the commands, reads the diff, and says PASS or FAIL with evidence.', deep: 'Separate dispatch and fresh context, no Edit/Write. Records command_assessments (would this command fail if the criterion were unmet?), a basis per criterion and, for frontend work, rendered_evidence. It still has Bash, so "never edits" is an instruction, not a sandbox.' },
  { id: 'cf', name: 'cf.py', group: 'helper', path: 'plugins/councilflow/skills/flow/scripts/cf.py', plain: 'A small standard-library Python helper. It checks, writes files and logs. It never calls a model or dispatches anyone.', deep: 'One command per Lead step: start, classify, adhd, preflight, resolve, packet, check, mutate, dispatch, retry, next, end, plus doctor, lessons and capability-report. Exit 0 valid, 2 invalid. Checks are structural; they do not prove the work.' },
  { id: 'rundir', name: 'Run directory', group: 'state', path: '.councilflow/v2/<task-id>/', plain: 'Every step leaves a file here. "Verified" is computed from these files, never from someone saying so.', deep: 'baseline.json, classification.json, preflight.json, bundle-*.json, packet-aN, report-aN, check-aN, mutation-aN, dispatch-aN, verdict-aN, start-snapshot.json, rejected/. Plain files: tamper-evident against mistakes and other roles, not against whoever holds the directory.' },
  { id: 'registry', name: 'Capability registry', group: 'state', path: 'plugins/councilflow/skills/flow/capabilities.json', plain: 'One list of which skills and services each role must have. Agent files are generated from it.', deep: 'cf.py gen-agents renders the agents; cf.py resolve blocks a role when a mandatory capability is missing, disabled, malformed, drifted from its pinned SKILL.md hash, or when the preload manifest differs from the bundle.' },
  { id: 'router', name: 'Risk floor', group: 'infra', path: 'plugins/councilflow/skills/flow/routes.json', plain: 'Reads the Planner\'s route tags and the files the Worker may write, and sets how strong the Worker model must be at minimum.', deep: 'A fixed table maps each of 19 route tags to one of four tiers; sensitive paths (migrations, auth, secrets, CI workflows) and risk keywords in the criteria raise the floor. No model or network. Only the owner changes the rules; the Verifier tier is fixed at opus/high.' },
  { id: 'memory', name: 'Codebase Memory', group: 'infra', path: 'docs/councilflow-2.0.md', plain: 'A code graph the roles query instead of re-reading the whole repository.', deep: 'DeusData codebase-memory-mcp. Preflight judges the saved index_status against git: ready, rooted here, not older than the latest commit, no file modified after the last scan.' },
  { id: 'headroom', name: 'Headroom', group: 'infra', path: 'docs/councilflow-2.0.md', plain: 'Context compression available to the roles over MCP.', deep: 'Mandatory rule is MCP connectivity (owner decision). check-packet refuses compressed criteria. Compression inside a live run is not yet proven.' },
]

// Edges of the architecture diagram: [from, to, label].
export const archEdges: [string, string, string][] = [
  ['lead', 'planner', 'task definition'],
  ['lead', 'worker', 'packet'],
  ['lead', 'verifier', 'dispatch + nonce'],
  ['lead', 'cf', 'one command per step'],
  ['cf', 'rundir', 'writes, re-derives'],
  ['cf', 'registry', 'resolves bundles'],
  ['cf', 'router', 'routes tiers'],
  ['lead', 'memory', 'index status'],
  ['lead', 'headroom', 'preflight'],
]

export const tiers = [
  { name: 'simple_change', examples: ['single file edit', 'small bug fix', 'typo or rename', 'docs update', 'config tweak', 'add a test'], worker: 'sonnet / medium', verifier: 'opus / high' },
  { name: 'standard_feature', examples: ['multi file feature', 'bounded refactor', 'new cli option', 'api endpoint change', 'ui component change'], worker: 'sonnet / high', verifier: 'opus / high' },
  { name: 'high_risk', examples: ['architecture change', 'security sensitive change', 'data migration', 'concurrency change', 'public api break'], worker: 'opus / medium', verifier: 'opus / high' },
  { name: 'hard_reasoning', examples: ['unfamiliar system debugging', 'difficult algorithm', 'cross cutting redesign'], worker: 'opus / high', verifier: 'opus / high' },
]

export const evolution = {
  v1: {
    title: 'v1: the Codex skill',
    status: 'Frozen legacy. Unchanged, still installable.',
    invoke: '$council-flow <goal>',
    roles: ['Planner', 'Manager', 'Worker', 'Tester', 'Reviewer'],
    chain: ['Owner', 'Planner', 'Manager', 'Worker', 'Tester', 'Reviewer', 'Manager', 'Planner', 'Owner'],
    notes: [
      'Every handoff is a versioned JSON envelope with causal ordering and hashes.',
      'The Tester runs the checks; the Reviewer reruns the same command and compares output hashes.',
      'Gate 3 Run 01: ten checks, seven passed, three could not be verified. Recorded as partly proven.',
    ],
  },
  v2: {
    title: '2.x: the Claude Code plugin',
    status: 'Current line. Under active development (2.2).',
    invoke: '/councilflow:flow <task>',
    roles: ['Lead', 'Planner', 'Worker', 'Verifier'],
    chain: ['Owner', 'Lead', 'Planner', 'Worker', 'Verifier', 'Lead', 'Owner'],
    notes: [
      'Three small JSON shapes (packet, report, verdict) checked by cf.py.',
      'Tester and Reviewer merged into one Verifier that reruns the checks itself.',
      'Lead and Planner get static model tiers; the router sets Worker and Verifier tiers.',
    ],
  },
  why: [
    ['Two fresh agents read the same candidate and ran the same commands.', 'One Verifier reruns the checks itself.'],
    ['The Planner ran twice, and its final check repeated the Reviewer\'s work.', 'The Planner\'s job ends at the packet. The Verifier is the only judge.'],
    ['Most Manager tokens went to message ceremony; agents read four files before acting.', 'Each agent reads one file: its own.'],
    ['Models were inherited everywhere; the router was off by default.', 'Static Lead and Planner tiers; router output is enforced as a floor.'],
  ],
  timeline: [
    { date: '2026-11-11', label: 'First commit; v1 role workflow and Gate 3 experiment' },
    { date: '2026-11-30', label: '2.0: Claude Code plugin, four roles. 2.1: one helper command per Lead step' },
    { date: '2026-12-01', label: 'Verification integrity, mandatory capabilities, live runs ending verified' },
    { date: '2026-12-05', label: '2.2 corrective passes: fail-closed mutation gate, start snapshot, tool log, brief' },
  ],
}

export const useCases = [
  { title: 'Fix a failing test without moving the goalposts', body: 'Pin "the date parser test passes" as a command criterion. A Worker can\'t edit the criterion, and the mutation check shows whether the test would fail without the fix.', who: 'Application developers' },
  { title: 'Add a small function with tests', body: 'The recorded live run: add slugify to a fixture repository. The owner staged an incomplete first attempt; the command check and the Verifier both caught it, a fresh Worker fixed it, verified on attempt 2.', who: 'Recorded live run', evidence: 'reports/councilflow-2x-mission/README.md' },
  { title: 'Ship a static page with rendered evidence', body: 'Frontend tasks get a frontend Worker and a Verifier that must list what it saw rendered: typed values, focus outlines, console errors.', who: 'Recorded live run', evidence: 'reports/councilflow-2x-mission/live-run-3/README.md' },
  { title: 'Choose a design before building it', body: 'When a decision has two or more materially different approaches and no owner preference, the ADHD Planner explores them in parallel branches before a packet is drafted.', who: 'Recorded live run', evidence: 'reports/councilflow-2x-mission/live-run-3/README.md' },
  { title: 'Audit what an agent actually did', body: 'Every packet, report, check, mutation result and verdict stays in the run directory. cf.py capability-report and lessons read them back without changing anything.', who: 'Reviewers and team leads' },
]

export const faq: { q: string; a: string }[] = [
  { q: 'What is CouncilFlow?', a: 'An installable workflow skill for AI coding environments. In 2.x it is a Claude Code plugin that runs a coding change through four roles and ends a run "verified" only when the run directory proves every step happened.' },
  { q: 'Is it an AI model?', a: 'No. It uses your host\'s own models, tools and subagents. It is not a model, a standalone agent, a runtime, a provider or a hosted service.' },
  { q: 'How does it work?', a: 'The Lead (your main session) pins acceptance criteria, optionally has a Planner prepare the work, hands it to a fresh Worker and has an independent Verifier check it with real evidence. A small Python helper, cf.py, checks each handoff and writes the record.' },
  { q: 'What are the agent roles?', a: '2.x: Lead, Planner, Worker, Verifier. The frozen v1 Codex skill used five: Planner, Manager, Worker, Tester, Reviewer.' },
  { q: 'How does verification work?', a: 'The Verifier reruns the criterion commands, inspects the change, judges whether each command would fail if its criterion were unmet, states the basis of each result and echoes a nonce bound to that dispatch. cf.py end verified re-derives completion from the files and refuses it otherwise.' },
  { q: 'What happens when verification fails?', a: 'A FAIL must list corrections. A fresh Worker retries with the same pinned criteria and the prior failure. After three failed attempts the run escalates to you.' },
  { q: 'What models and tools does it support?', a: 'Inside Claude Code, the Agent tool\'s sonnet and opus tiers with an effort level; the router config uses only those two for Worker and Verifier. It requires Headroom (MCP) and Codebase Memory MCP, checked by preflight. The helper needs Python 3.10 or newer on PATH; cf.py doctor checks it.' },
  { q: 'How is it different from coordinating agents by hand?', a: 'You don\'t relay outputs between agents, and the definition of done is pinned before work starts. The structural difference is that the agent writing the change is never the one that approves it. No speed or cost comparison has been measured.' },
  { q: 'Can it stop a malicious agent?', a: 'No, and it does not claim to. The gates catch mistakes, shortcuts and stale or mismatched records. There is no cryptography or sandbox; a project that needs a hard boundary should add permissions.deny rules.' },
  { q: 'How do I install and use it?', a: 'From a checkout: claude --plugin-dir plugins/councilflow, then /councilflow:flow <task>. In another repository, extract dist/councilflow-claude-plugin.zip and point --plugin-dir at it. See Getting started above.' },
  { q: 'What is experimental?', a: 'The tool-use log, full-stack and pixel bundles (configured, not run live), skill-application evidence and Headroom compression inside a live run. Codex support for 2.x is a future possibility, not implemented.' },
  { q: 'How can I contribute?', a: 'Open an issue or a pull request on GitHub. The repository has no CONTRIBUTING guide yet; read CLAUDE.md and docs/councilflow-2.0.md first, and run the test suite with python -m unittest discover -s tests -v.' },
]
