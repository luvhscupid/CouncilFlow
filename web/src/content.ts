// All user-visible copy lives here as plain strings. Components import from this file.
export const REPO = 'https://github.com/luvhscupid/CouncilFlow'
export const RELEASES = 'https://github.com/luvhscupid/CouncilFlow/releases'
export const TRUST = 'https://github.com/luvhscupid/CouncilFlow/blob/main/lib/docs/councilflow-3.0.md'

export const HEADLINE = 'Your agent stops grading its own homework.'
export const INSTALL = 'python <folder>/install.py'
export const EXAMPLE = 'example run'

export const nav = {
  wordmark: 'CouncilFlow',
  skip: 'Skip to content',
  install: 'Install',
  github: 'GitHub',
}

export const hero = {
  kicker: 'A workflow skill for Claude Code',
  sub: 'CouncilFlow is a workflow skill for your existing coding agent. A change counts as done only when an independent check has real evidence.',
  cta: 'Install it',
  ctaSecondary: 'See the loop',
  terminalTitle: 'council: /councilflow',
}

export const terminal = {
  cmd: '/councilflow fix the date parser for leap days',
  lines: [
    { tag: 'lead', text: 'criteria pinned, packet written', tone: 'ink' },
    { tag: 'worker', text: 'implementing the packet', tone: 'ink' },
    { tag: 'check', text: 'criterion commands rerun', tone: 'ink' },
    { tag: 'verifier', text: 'independent verdict: PASS', tone: 'ink' },
    { tag: 'outcome', text: 'verified', tone: 'ok' },
  ],
}

export const graph = {
  kicker: 'The loop',
  title: 'Four roles. One loop. No self-approval.',
  lead: 'The Lead is your main session and dispatches every role. A failed check goes back to the Worker.',
  title_svg: 'The CouncilFlow loop',
  desc: 'A packet travels from Lead to Planner, Worker and Verifier. A failed check sends it back to the Worker, then a passing check ends in verified.',
  when: 'when required',
  retry: 'retry 1/3',
  verified: 'verified',
  nodes: { lead: 'Lead', planner: 'Planner', worker: 'Worker', verifier: 'Verifier' },
  alt: [
    'The Lead dispatches every role.',
    'The Planner drafts the packet when required.',
    'The Worker implements the packet.',
    'The Verifier checks it independently.',
    'A failed check sends the work back to the Worker, for up to 3 attempts in all.',
  ],
  roles: [
    ['Lead', 'Your main session. Pins criteria, drives cf, talks to you.'],
    ['Planner', 'Drafts the Worker packet when cf requires it.'],
    ['Worker', 'A fresh instance per attempt. Never approves its own work.'],
    ['Verifier', 'A fresh instance. Judges against the pinned criteria.'],
  ],
}

export type Line = { t: string; c?: 'ok' | 'bad' | 'dim' | 'add' | 'del' | 'hi' }
export const story = {
  kicker: 'One change, step by step',
  title: 'What happens to a single change',
  steps: [
    {
      name: 'Pinned criteria',
      body: 'Before any code is written, the Lead pins what done means, each with a command that can fail.',
      lines: [
        { t: 'AC1  add returns the sum', c: 'hi' },
        { t: '     pytest -q tests/test_calc.py::test_add', c: 'dim' },
        { t: 'AC2  subtract handles negatives', c: 'hi' },
        { t: '     pytest -q tests/test_calc.py::test_sub_negative', c: 'dim' },
        { t: 'baseline.json  criteria pinned', c: 'ok' },
      ] as Line[],
    },
    {
      name: 'Packet',
      body: 'The Worker gets a packet: the paths it may write and the instructions. Nothing else.',
      lines: [
        { t: '{', c: 'dim' },
        { t: '  "writes": ["src/calc.py", "tests/test_calc.py"],' },
        { t: '  "instructions": "Implement add and subtract.",', c: 'hi' },
        { t: '  "attempt": 1', c: 'dim' },
        { t: '}', c: 'dim' },
      ] as Line[],
    },
    {
      name: 'Worker diff',
      body: 'A fresh Worker implements the packet and reports what it changed. It cannot approve itself.',
      lines: [
        { t: '--- a/src/calc.py', c: 'dim' },
        { t: '+++ b/src/calc.py', c: 'dim' },
        { t: ' def add(a, b):' },
        { t: '-    return a', c: 'del' },
        { t: '+    return a + b', c: 'add' },
      ] as Line[],
    },
    {
      name: 'Check run',
      body: 'cf reruns every criterion command itself and records the exit code, not the Worker.',
      lines: [
        { t: '$ pytest -q tests/test_calc.py::test_add', c: 'hi' },
        { t: 'exit 0', c: 'ok' },
        { t: '$ pytest -q tests/test_calc.py::test_sub_negative', c: 'hi' },
        { t: 'exit 0', c: 'ok' },
        { t: 'cf/CHECK-1.json  written', c: 'dim' },
      ] as Line[],
    },
    {
      name: 'Verifier verdict',
      body: 'A separate Verifier judges each criterion with evidence. Only a PASS bound to its nonce can end the run.',
      lines: [
        { t: 'AC1  PASS  command fails without the change', c: 'ok' },
        { t: 'AC2  PASS  command fails without the change', c: 'ok' },
        { t: 'verdict  PASS  nonce bound', c: 'ok' },
        { t: 'cf end --outcome verified', c: 'hi' },
        { t: 'outcome: verified', c: 'ok' },
      ] as Line[],
    },
  ],
}

export const compare = {
  kicker: 'Without vs with',
  title: 'Same task. Different trust.',
  without: {
    title: 'Without CouncilFlow',
    items: ['The agent writes the code.', 'The agent runs its own check.', 'The agent says: done.'],
  },
  with: {
    title: 'With CouncilFlow',
    items: [
      'Criteria are pinned first.',
      'A separate Worker implements.',
      'An independent Verifier checks.',
      'The verdict is backed by evidence in the run folder.',
    ],
  },
}

export const bento = {
  kicker: 'What you get',
  title: 'Built to be hard to fake',
  cards: [
    { id: 'criteria', title: 'Pinned criteria', body: 'Done is defined before the work starts, with commands that can fail.' },
    { id: 'verifier', title: 'Independent Verifier', body: 'A fresh instance checks the change. The Worker never grades itself.' },
    { id: 'retry', title: 'Retry loop', body: 'A failed check sends the work back to the Worker, for up to 3 attempts, then to you.' },
    { id: 'evidence', title: 'Evidence in the run folder', body: 'Every step is recorded on disk. cf refuses steps without evidence.' },
    { id: 'models', title: 'Your agent\u2019s own models', body: 'It uses the models, tools and subagents your host already has.' },
    { id: 'gates', title: 'Gates', body: 'Stale records and skipped steps are caught before a run can end verified.' },
  ],
}

export const evidence = {
  kicker: 'Evidence',
  title: 'The proof is a folder, not a promise',
  root: '.councilflow/lib/runs/<run>/',
  rows: [
    { d: 0, name: 'run.json', note: 'run state' },
    { d: 0, name: 'baseline.json', note: 'pinned criteria' },
    { d: 0, name: 'ledger.jsonl', note: 'every step' },
    { d: 0, name: 'checkpoint.md', note: '' },
    { d: 0, name: 'cf/', note: '' },
    { d: 1, name: 'CHECK-1.json', note: 'commands rerun' },
    { d: 0, name: 'lead/', note: '' },
    { d: 1, name: 'PACKET-1.json', note: 'writes and instructions' },
    { d: 0, name: 'planner/', note: '' },
    { d: 1, name: 'PLAN-1.json', note: '' },
    { d: 1, name: 'SPEC.md', note: '' },
    { d: 0, name: 'worker/', note: '' },
    { d: 1, name: 'REPORT-1.json', note: 'what changed' },
    { d: 0, name: 'verifier/', note: '' },
    { d: 1, name: 'VERDICT-1.json', note: 'PASS + nonce' },
  ],
  seal: 'verified',
}

export const hosts = {
  kicker: 'Hosts',
  title: 'Runs inside the agent you already use',
  cards: [
    { name: 'Claude Code', badge: 'supported', body: 'Install, then ask for /councilflow with your task.' },
    { name: 'Codex', badge: 'experimental', body: 'The adapter exists, but no live run has ended verified yet.' },
  ],
  modesTitle: 'Next: three modes',
  modesTag: 'coming in 3.1',
  modes: [
    { name: 'think', body: 'The Planner writes an executable spec.' },
    { name: 'exec', body: 'Runs a saved spec without asking questions.' },
    { name: 'read', body: 'The Verifier alone. The outcome is reviewed, never verified.' },
  ],
}

export const limits = {
  kicker: 'Honest limits',
  items: [
    'The gates catch mistakes, stale records and skipped steps.',
    'They do not stop a malicious Lead.',
    'Codex is experimental.',
  ],
  link: 'Read the trust boundaries',
}

export const install = {
  kicker: 'Install',
  title: 'Install it into the agent you already have',
  step1: 'Download the release, extract it to a folder you will keep, then run this inside your repository:',
  copy: 'Copy install command',
  copied: 'Copied',
  selected: 'Selected. Press Ctrl+C to copy',
  note: 'The installer interviews you: skills per role, strictness, host files.',
  more: [
    ['python src/install.py', 'from a checkout'],
    ['/councilflow <task>', 'then ask Claude Code'],
    ['~/.councilflow/cmd/cf doctor', 'check the install'],
    ['~/.councilflow/cmd/cf skills list', 'see what each role gets'],
  ],
  releases: 'Releases',
}

export const footer = {
  identity: 'CouncilFlow is a skill for your existing coding agent, not a platform.',
  github: 'GitHub repository',
  releases: 'Releases',
}
