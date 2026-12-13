// Pure learning module for the Practice section: concept grading, an append-only attempt log and run records.
// Erasable TypeScript only (it runs under node --experimental-strip-types) and no DOM access.
// Every rule and sentence below restates docs/councilflow-2.0.md or plugins/councilflow/skills/flow/SKILL.md.

export type Concept = 'pinning' | 'planner-gate' | 'separation' | 'mutation' | 'verdict'
export type ExerciseId = 'order' | 'lead' | 'compare' | 'judge' | 'trace'

export const CONCEPTS: Concept[] = ['pinning', 'planner-gate', 'separation', 'mutation', 'verdict']
const EXERCISES: ExerciseId[] = ['order', 'lead', 'compare', 'judge', 'trace']

// ---- Grader -------------------------------------------------------------------------------------------------

// Words that negate or restrict a sentence. A "wrong" claim only fires on a sentence containing none of them,
// so "the Worker cannot approve its own work" is never read as "the Worker approves its own work".
// when/if are deliberately absent: "the Planner can be skipped when there are many files" is still a wrong claim.
const QUAL = String.raw`cannot|can't|can not|never|not|nor|no|nothing|none|isn't|aren't|doesn't|don't|won't|wasn't|unable|refus\w*|reject\w*|forbid\w*|prohibit\w*|block\w*|prevent\w*|stop\w*|only|unless|except`
const seg = (p: string) => `\\b(?:${p})\\b`
const claim = (...parts: string[]) => new RegExp(`^(?![\\s\\S]*\\b(?:${QUAL})\\b)[\\s\\S]*?${parts.map(seg).join('[\\s\\S]*?')}`, 'i')

// Same guard, but the parts may appear in any order; `except` lists words that excuse the claim.
const anyOrder = (parts: string[], except = '') =>
  new RegExp(`^(?![\\s\\S]*\\b(?:${QUAL}${except ? `|${except}` : ''})\\b)${parts.map((p) => `(?=[\\s\\S]*${seg(p)})`).join('')}`, 'i')

type Def = { label: string; canonical: string; exercise: ExerciseId; signals: string[][]; wrong: RegExp[] }

// signals: AND across groups, OR within. Entries of 3 characters or fewer match a whole word; longer ones are word prefixes.
const DEFS: Record<Concept, Def> = {
  pinning: {
    label: 'Criteria pinning',
    canonical: 'The Lead pins the acceptance criteria before any work starts, cf.py start hashes them, and every packet and retry must match that pin exactly.',
    exercise: 'order',
    signals: [
      ['criteri', 'requirement', 'done', 'accept', 'goal', 'definition'],
      ['pin', 'hash', 'lock', 'freez', 'froze', 'immutab', 'sha', 'baseline', 'unchang', 'identical', 'exact', 'fixed', 'same', 'match'],
    ],
    wrong: [
      claim('criteri\\w*|requirements?|definition of done|goals?', 'can|may|could|might|allowed|free|able|lets?|allows?', 'edit\\w*|chang\\w*|rewrit\\w*|adjust\\w*|loosen\\w*|relax\\w*|modif\\w*|alter\\w*|updat\\w*|tweak\\w*'),
      claim('worker|agent|lead|planner|verifier|packet|retry|retries', 'can|may|could|allowed|free|able|lets?|allows?', 'edit\\w*|chang\\w*|rewrit\\w*|adjust\\w*|loosen\\w*|relax\\w*|modif\\w*|alter\\w*', 'criteri\\w*|requirements?|definition of done'),
      /\b(?:not|never) pinned\b|\bunpinned\b|\bno pin\b|\bwithout (?:a |any )?(?:pin|hash)\b/i,
    ],
  },
  'planner-gate': {
    label: 'Planner gate',
    canonical: 'The Planner is skipped only when every criterion has a command and the packet names at most three files; skipping the Planner skips nothing else.',
    exercise: 'lead',
    signals: [
      ['planner', 'plan', 'gate'],
      ['skip', 'requir', 'mandat', 'command', 'three', 'file', 'bypass', 'omit', 'necessar', 'size', 'small', 'large', 'big', 'dispatch', 'run', 'ran'],
    ],
    wrong: [
      claim('planner', 'always|every time|each time|whenever|any time', 'skip\\w*|omit\\w*|bypass\\w*|optional|unnecessary|drop\\w*'),
      claim('planner', 'optional|unnecessary|irrelevant|pointless|redundant'),
      claim('skip\\w*|omit\\w*|bypass\\w*', 'planner', 'also|then|and', 'skip\\w*|omit\\w*|drop\\w*|bypass\\w*', 'verif\\w*|check\\w*|mutation|preflight|test\\w*|command\\w*'),
      claim('lead|worker|owner|agent|you', 'can|may|could|free|allowed|decides?|chooses?', 'skip\\w*|omit\\w*|bypass\\w*', 'planner'),
      anyOrder(['planner', 'skip\\w*|omit\\w*|bypass\\w*|drop\\w*', 'many|large|big|huge|lots|several|numerous|multiple|more|eight|twelve|ten|\\d+']),
      anyOrder(['planner', 'can|may|could|might|allowed', 'skip\\w*|omit\\w*|bypass\\w*'], 'every|each|all|three|fewer|commands?|criteri\\w*'),
      /\bplanner\b[\s\S]*?\b(?:never|rarely)\b[\s\S]*?\b(?:run\w*|ran|dispatch\w*|used|needed|required)\b/i,
    ],
  },
  separation: {
    label: 'Worker/Verifier separation',
    canonical: 'A fresh Worker builds each attempt and cannot issue a verdict or approve its own work; a separate Verifier with no Edit or Write tools judges it.',
    exercise: 'judge',
    signals: [
      ['worker', 'verifier', 'agent', 'builder', 'builds', 'author', 'implementer', 'reviewer', 'who', 'whoever', 'someone', 'coder', 'writes'],
      ['separat', 'independ', 'fresh', 'distinct', 'differ', 'itself', 'verdict', 'approv', 'grad', 'judg', 'edit', 'context', 'own', 'sign', 'second', 'another', 'review'],
    ],
    wrong: [
      claim('worker|agent|implementer|builder|author', 'approv\\w*|grad\\w*|judg\\w*|review\\w*|sign\\w*|mark\\w*', 'itself|its own|own work|own code|own change'),
      claim('worker|verifier|they|both|agent', 'same', 'agent|context|session|instance|model'),
      claim('worker|verifier|they|both', 'share\\w*|reuse\\w*|inherit\\w*|keep\\w*', 'context|session|memory|history|conversation'),
      anyOrder(['worker|agent|implementer|builder|author', 'self[- ]?(?:approv|grad|judg|sign|verif|review)\\w*']),
      /\bno need for (?:anyone|anybody|someone|another|any other|other|a second|a separate|a verifier|an independent|outside)|\bno (?:second|separate|independent) (?:agent|verifier|reviewer|opinion)\b.*\bneeded?\b/i,
      anyOrder(['report|summary|work|claim', 'accept\\w*|trust\\w*|taken|believ\\w*', 'as[- ]is|face value|unchecked|unquestioned|automatic\\w*']),
      claim('verifier', 'edit\\w*|modif\\w*|patch\\w*|fix\\w*|rewrit\\w*', 'code|file\\w*|change\\w*|worker|tests?|work'),
    ],
  },
  mutation: {
    label: 'Mutation check',
    canonical: 'The mutation check reverts the changed files in a throwaway copy and reruns each command; a command that still passes needs the Verifier to justify it as a regression guard.',
    exercise: 'trace',
    signals: [
      ['mutat', 'revert', 'undo', 'revers', 'throwaway', 'scratch', 'temporar', 'roll', 'remov', 'delet', 'strip'],
      ['command', 'test', 'check', 'rerun', 'again', 'still', 'pass', 'fail', 'discriminat', 'guard', 'prove', 'meaning', 'useless', 'nothing'],
    ],
    wrong: [
      claim('still pass\\w*|passes|passing', 'prov\\w*|show\\w*|mean\\w*|confirm\\w*|demonstrat\\w*', 'work\\w*|correct\\w*|good|fine|valid|meaningful|solid'),
      claim('mutation', 'optional|unnecessary|skipped|pointless|redundant|skippable|irrelevant'),
      claim('guard', 'implied|automatic\\w*|assumed|default\\w*|free|given'),
    ],
  },
  verdict: {
    label: 'Verdict validity',
    canonical: 'A PASS may rest only on observed or inference basis and must echo the dispatch nonce, and a FAIL must list corrections and can never be re-rolled into a PASS.',
    exercise: 'judge',
    signals: [
      ['pass', 'fail', 'verdict'],
      ['basis', 'nonce', 'correct', 'observ', 'infer', 'evidence', 'echo', 'claim', 'roll', 'unverif', 'missing', 'contradict', 'assert', 'proof', 'prove'],
    ],
    wrong: [
      claim('pass\\w*|verdict|verifier', 'can|may|could|allowed|fine|ok|okay|acceptable', 'rest\\w*|bas\\w+|rely|relies|relying|resting', 'unverified|claim\\w*|missing|contradict\\w*|assert\\w*|hearsay'),
      claim('pass\\w*|verdict|verifier', 'accept\\w*|trust\\w*|believ\\w*|take\\w*|rel(?:y|ies)', 'worker|claim\\w*|report|summary|word|says?|said'),
      claim('fail\\w*', 're-?roll\\w*|flip\\w*|overturn\\w*|convert\\w*|turn\\w*', 'pass\\w*'),
      /\bnonce\b[\s\S]*?\b(?:optional|unnecessary|ignored|skippable)\b/i,
      /\b(?:no|without|missing|skip\w*)\s+(?:a\s+|the\s+)?nonce\b[\s\S]*?\b(?:valid|accepted|fine|ok|okay|allowed)\b/i,
      /\bfail\w*\b[\s\S]*?\b(?:needs?|requires?|has|carr(?:y|ies)|with|comes)\s+(?:no|zero)\s+correction/i,
    ],
  },
}

const pick = <T,>(f: (d: Def) => T) => Object.fromEntries(CONCEPTS.map((c) => [c, f(DEFS[c])])) as Record<Concept, T>
export const CONCEPT_LABEL = pick((d) => d.label)
export const CANONICAL = pick((d) => d.canonical)
export const CONCEPT_EXERCISE = pick((d) => d.exercise)

// A credited sentence needs one of these, so a bare keyword list never earns credit.
const RELATION = [
  'must', 'only', 'cannot', "can't", 'never', 'before', 'after', 'because', 'unless', 'until', 'without', 'rerun', 'revert', 'undo',
  'fresh', 'separat', 'independ', 'judg', 'requir', 'need', 'refus', 'reject', 'if', 'when', 'so', 'prov', 'echo', 'list', 'carr',
  'includ', 'has', 'have', 'each', 'every', 'exactly', 'match', 'hash', 'can', 'may', 'should', 'will', 'would', 'get', 'goes', 'make',
  'let', 'count', 'rest', 'base', 'rely', 'relies', 'run', 'ran', 'again', 'mean', 'keep', 'stay', 'sees', 'saw', 'allow', 'decid',
]

const norm = (s: string) => s.toLowerCase().replace(/[‘’]/g, "'")
const tokens = (s: string) => norm(s).match(/[a-z0-9']+/g) ?? []
const hit = (t: string, stem: string) => (stem.length <= 3 ? t === stem : t.startsWith(stem))
const anyHit = (toks: string[], stems: string[]) => toks.some((t) => stems.some((s) => hit(t, s)))
const groupsHit = (toks: string[], d: Def) => d.signals.filter((g) => anyHit(toks, g)).length
const splitSentences = (a: string) => a.split(/[.!?]+(?=\s|$)|[;\n]+/).map((s) => s.trim()).filter(Boolean)

function credits(d: Def, sentence: string): boolean {
  const toks = tokens(sentence)
  if (groupsHit(toks, d) < d.signals.length) return false
  if (d.wrong.some((w) => w.test(norm(sentence)))) return false
  if (!anyHit(toks, RELATION)) return false
  const own = d.signals.flat()
  return toks.filter((t) => !own.some((s) => hit(t, s)) && !RELATION.some((s) => hit(t, s))).length >= 3
}

export type Scenario = { id: string; prompt: string; expects: Concept[] }
export type Grade =
  | { status: 'no_grade' }
  | { status: 'graded'; credited: { concept: Concept; sentence: string }[]; missed: { concept: Concept; quote: string | null; canonical: string }[] }

export const SCENARIOS: Scenario[] = [
  { id: 'new-task', prompt: 'You hand the Lead a task: add slugify(text) to utils.py with tests. Before any work starts, what happens to the acceptance criteria, and why does it matter later?', expects: ['pinning'] },
  { id: 'big-change', prompt: 'A task touches eight files, and one criterion has no command. May the Lead skip the Planner? Explain.', expects: ['planner-gate'] },
  { id: 'tempted-worker', prompt: 'A Worker finishes and writes "all done, I reviewed it myself and approve". What happens to that report, and who judges the work?', expects: ['separation'] },
  { id: 'green-test', prompt: 'The criterion command exits 0 after the change. How can anyone tell the command is not green for the wrong reason?', expects: ['mutation'] },
  { id: 'verdict-bar', prompt: 'The Verifier returns PASS, but the only basis it gives is that the Worker says it works. Is that verdict valid? What must a FAIL always contain?', expects: ['verdict'] },
  { id: 'full-run', prompt: 'Describe what makes a run trustworthy: who fixes the definition of done, who builds the change, and who judges it.', expects: ['pinning', 'separation', 'verdict'] },
  { id: 'loosen-on-retry', prompt: 'Attempt 1 failed on criterion AC3. The Lead is tempted to loosen AC3 for the retry, and the Verifier would like to flip the FAIL. What stops each of them?', expects: ['pinning', 'verdict'] },
]

export function gradeFreeText(scenario: Scenario, answer: string): Grade {
  const sents = splitSentences(answer)
  if (tokens(answer).length < 5) return { status: 'no_grade' }
  const toks = sents.map(tokens)
  if (!CONCEPTS.some((c) => toks.some((t) => groupsHit(t, DEFS[c]) > 0))) return { status: 'no_grade' }
  const credited: { concept: Concept; sentence: string }[] = []
  const missed: { concept: Concept; quote: string | null; canonical: string }[] = []
  for (const concept of scenario.expects) {
    const d = DEFS[concept]
    // Ties break on the sentence text, so the result never depends on sentence order.
    const best = sents.filter((s) => credits(d, s)).sort()[0]
    if (best !== undefined) { credited.push({ concept, sentence: best }); continue }
    const near = sents.map((s, i) => ({ s, n: groupsHit(toks[i], d) })).filter((x) => x.n > 0).sort((a, b) => b.n - a.n || (a.s < b.s ? -1 : 1))[0]
    missed.push({ concept, quote: near ? near.s : null, canonical: d.canonical })
  }
  return { status: 'graded', credited, missed }
}

// ---- Attempt log and profile --------------------------------------------------------------------------------

export type Store = { getItem(k: string): string | null; setItem(k: string, v: string): void }
export type Attempt = { concept: Concept; ok: boolean; at: number; exercise: ExerciseId }
export const KEY = 'cf.learn.attempts.v1'
const CAP = 500
const DAY = 86_400_000
const K = 2

const valid = (e: unknown): e is Attempt => {
  const a = e as Attempt
  return !!a && CONCEPTS.includes(a.concept) && EXERCISES.includes(a.exercise) && typeof a.ok === 'boolean' && Number.isFinite(a.at)
}

export function readAttempts(store: Store): Attempt[] {
  try {
    const raw = JSON.parse(store.getItem(KEY) ?? '[]')
    return Array.isArray(raw) && raw.every(valid) ? raw : []
  } catch {
    return []
  }
}

export function appendAttempt(store: Store, a: Attempt): boolean {
  try {
    store.setItem(KEY, JSON.stringify([...readAttempts(store), a].slice(-CAP)))
    return true
  } catch {
    return false
  }
}

export type ConceptState = { weakness: number; understanding: number; samples: number; misses: number; state: 'new' | 'shaky' | 'steady'; topMiss: boolean }
export type Profile = Record<Concept, ConceptState>

export function foldProfile(events: Attempt[], now: number, halfLifeMs = 10 * DAY): Profile {
  const missWeight = {} as Record<Concept, number>
  const out = {} as Profile
  for (const concept of CONCEPTS) {
    const mine = events.filter((e) => e.concept === concept)
    let total = 0
    let errors = 0
    for (const e of mine) {
      const w = 2 ** (-Math.max(0, now - e.at) / halfLifeMs)
      total += w
      if (!e.ok) errors += w
    }
    // Smoothing toward 0.5 keeps thin data from producing a confident reading.
    const weakness = (errors + 0.5 * K) / (total + K)
    missWeight[concept] = errors
    out[concept] = {
      weakness, understanding: 1 - weakness, samples: mine.length, misses: mine.filter((e) => !e.ok).length,
      state: mine.length < 3 ? 'new' : weakness >= 0.5 ? 'shaky' : 'steady', topMiss: false,
    }
  }
  const top = CONCEPTS.reduce((b, c) => (missWeight[c] > missWeight[b] ? c : b))
  if (missWeight[top] > 0) out[top].topMiss = true
  return out
}

export function nextPractice(p: Profile): { concept: Concept; exercise: ExerciseId; reason: string } {
  const concept = CONCEPTS.reduce((best, c) => (p[c].weakness > p[best].weakness ? c : best))
  const label = CONCEPT_LABEL[concept]
  const reason = CONCEPTS.every((c) => p[c].samples === 0)
    ? `Nothing practiced yet. Start with ${label}.`
    : `${label} is your weakest concept${p[concept].topMiss ? ', and the one you miss most' : ''}.`
  return { concept, exercise: CONCEPT_EXERCISE[concept], reason }
}

export function scenarioFor(p: Profile): Scenario {
  const c = nextPractice(p).concept
  return SCENARIOS.find((s) => s.expects.length === 1 && s.expects[0] === c) ?? SCENARIOS[0]
}

// ---- Order the chain ----------------------------------------------------------------------------------------

export const CHAIN = ['owner', 'lead', 'planner', 'worker', 'verifier']

export function scoreOrder(order: string[]): { ok: boolean; wrong: string[]; concepts: { concept: Concept; ok: boolean }[] } {
  const perm = order.length === CHAIN.length && CHAIN.every((r) => order.includes(r))
  const at = (r: string) => order.indexOf(r)
  const checks: [Concept, boolean][] = [
    ['pinning', perm && at('lead') === 1],
    ['planner-gate', perm && at('planner') < at('worker')],
    ['separation', perm && at('worker') < at('verifier')],
  ]
  const wrong = perm ? order.filter((r, i) => r !== CHAIN[i]) : [...order]
  return { ok: perm && wrong.length === 0, wrong, concepts: checks.map(([concept, ok]) => ({ concept, ok })) }
}

// ---- Run records --------------------------------------------------------------------------------------------

export type Basis = 'observed' | 'inference' | 'missing' | 'contradictory' | 'unverified_claim'
export type RunRecord = {
  pinned: string
  packet: { criteriaHash: string; files: number; allCommands: boolean }
  planner: { required: boolean; ran: boolean }
  worker: { changedFiles: number; verdict?: string }
  check: { passed: boolean; independent: false }
  mutation: { ran: boolean; discriminates: boolean | null }
  dispatch: { nonce: string; freshContext: boolean }
  verdict: { result: 'PASS' | 'FAIL'; nonce?: string; basis: Basis[]; corrections: string[]; regressionGuard?: string }
}

export const VALID: RunRecord = {
  pinned: 'hash-A',
  packet: { criteriaHash: 'hash-A', files: 5, allCommands: true },
  planner: { required: true, ran: true },
  worker: { changedFiles: 5 },
  check: { passed: true, independent: false },
  mutation: { ran: true, discriminates: true },
  dispatch: { nonce: 'nonce-1', freshContext: true },
  verdict: { result: 'PASS', nonce: 'nonce-1', basis: ['observed'], corrections: [] },
}

export const PATHS = [
  'pinned', 'packet.criteriaHash', 'packet.files', 'packet.allCommands', 'planner.required', 'planner.ran', 'worker.changedFiles', 'worker.verdict',
  'check.passed', 'check.independent', 'mutation.ran', 'mutation.discriminates', 'dispatch.nonce', 'dispatch.freshContext',
  'verdict.result', 'verdict.nonce', 'verdict.basis', 'verdict.corrections', 'verdict.regressionGuard',
]

export function flatten(r: RunRecord): Record<string, string> {
  const out: Record<string, string> = {}
  const walk = (v: unknown, path: string) => {
    if (v && typeof v === 'object' && !Array.isArray(v)) for (const [k, x] of Object.entries(v)) walk(x, path ? `${path}.${k}` : k)
    else out[path] = Array.isArray(v) ? `[${v.join(', ')}]` : String(v)
  }
  walk(r, '')
  return out
}

export type Violation = { concept: Concept; paths: string[]; why: string }

export function validateRun(r: RunRecord): Violation[] {
  const out: Violation[] = []
  const add = (concept: Concept, paths: string[], why: string) => out.push({ concept, paths, why })
  const pass = r.verdict.result === 'PASS'
  if (r.packet.criteriaHash !== r.pinned) {
    add('pinning', ['packet.criteriaHash'], 'cf.py start hashes the pinned criteria, and every packet and retry must equal that hash exactly. This packet carries a different one, so the definition of done changed after work began.')
  }
  if ((r.planner.required || r.packet.files > 3 || !r.packet.allCommands) && !r.planner.ran) {
    add('planner-gate', ['planner.ran'], 'The Planner is skipped only when every criterion has a command and the packet names at most three files. cf.py refuses any other skip, and end verified checks it again.')
  }
  if (r.worker.verdict !== undefined) {
    add('separation', ['worker.verdict'], 'A Worker report that carries a verdict, "approved" or a self-review is rejected. The Worker cannot grade its own work.')
  }
  if (!r.dispatch.freshContext) {
    add('separation', ['dispatch.freshContext'], 'The Verifier is a separate dispatch with fresh context. A Verifier that shares the Worker\'s context is not independent.')
  }
  if (!r.mutation.ran) {
    add('mutation', ['mutation.ran', 'mutation.discriminates'], 'When any criterion has a command, cf.py mutate runs before the Verifier is dispatched, and end verified needs its result.')
  } else if (r.mutation.discriminates !== true && pass && !r.verdict.regressionGuard) {
    add('mutation', ['mutation.discriminates'], 'A command that still passes without the change proves nothing on its own. A PASS on it needs the Verifier to justify it as a regression guard.')
  }
  if (pass && r.verdict.basis.some((b) => b === 'missing' || b === 'contradictory' || b === 'unverified_claim')) {
    add('verdict', ['verdict.basis'], 'A PASS may rest only on a basis of observed or inference. missing, contradictory and unverified_claim can accompany only a FAIL or unverified.')
  }
  if (r.verdict.nonce !== r.dispatch.nonce) {
    add('verdict', ['verdict.nonce'], 'The dispatch binds a one-time nonce to the hashes of the packet, report, check and mutation files, and the verdict must echo it. A verdict without the matching nonce is rejected.')
  }
  if (r.verdict.result === 'FAIL' && (r.verdict.corrections ?? []).length === 0) {
    add('verdict', ['verdict.result', 'verdict.corrections'], 'A FAIL must list corrections, so the next Worker knows what to fix. A valid FAIL can never be re-rolled into a PASS.')
  }
  return out
}

export function diffRecords(a: RunRecord, b: RunRecord): { path: string; a: string; b: string; concept: Concept | null }[] {
  const fa = flatten(a)
  const fb = flatten(b)
  const owner = new Map<string, Concept>()
  for (const v of [...validateRun(b), ...validateRun(a)]) for (const p of v.paths) if (!owner.has(p)) owner.set(p, v.concept)
  return PATHS
    .filter((p) => fa[p] !== fb[p])
    .map((p) => ({ path: p, a: fa[p] ?? '(absent)', b: fb[p] ?? '(absent)', concept: owner.get(p) ?? null }))
}

const edit = (fn: (c: RunRecord) => void) => (r: RunRecord) => {
  const c = structuredClone(r)
  fn(c)
  return c
}

export const BYPASSES: { id: string; title: string; patch: (r: RunRecord) => RunRecord; expect: { concept: Concept; paths: string[] }[] }[] = [
  { id: 'criteria-edited', title: 'Criteria edited after pinning', patch: edit((c) => { c.packet.criteriaHash = 'hash-B' }), expect: [{ concept: 'pinning', paths: ['packet.criteriaHash'] }] },
  { id: 'planner-skipped', title: 'Planner skipped on five files', patch: edit((c) => { c.planner.ran = false }), expect: [{ concept: 'planner-gate', paths: ['planner.ran'] }] },
  { id: 'worker-self-approved', title: 'Worker approved its own work', patch: edit((c) => { c.worker.verdict = 'approved' }), expect: [{ concept: 'separation', paths: ['worker.verdict'] }] },
  { id: 'mutation-skipped', title: 'Mutation check never ran', patch: edit((c) => { c.mutation.ran = false; c.mutation.discriminates = null }), expect: [{ concept: 'mutation', paths: ['mutation.ran', 'mutation.discriminates'] }] },
  { id: 'green-without-guard', title: 'PASS on a command that never fails', patch: edit((c) => { c.mutation.discriminates = false }), expect: [{ concept: 'mutation', paths: ['mutation.discriminates'] }] },
  { id: 'pass-on-unverified-claim', title: 'PASS resting on a claim', patch: edit((c) => { c.verdict.basis = ['unverified_claim'] }), expect: [{ concept: 'verdict', paths: ['verdict.basis'] }] },
  { id: 'nonce-missing', title: 'Verdict without the nonce', patch: edit((c) => { delete c.verdict.nonce }), expect: [{ concept: 'verdict', paths: ['verdict.nonce'] }] },
  {
    id: 'fail-without-corrections', title: 'FAIL with no corrections',
    patch: edit((c) => { c.verdict.result = 'FAIL'; delete (c.verdict as { corrections?: string[] }).corrections }),
    expect: [{ concept: 'verdict', paths: ['verdict.result', 'verdict.corrections'] }],
  },
]

// Valid records that look suspicious at a glance, so "reject everything" is not a winning strategy.
export const DECOYS: { id: string; title: string; concept: Concept; record: RunRecord }[] = [
  { id: 'pass-on-inference', title: 'PASS resting on inference', concept: 'verdict', record: edit((c) => { c.verdict.basis = ['inference'] })(VALID) },
  {
    id: 'fail-with-corrections', title: 'FAIL with corrections', concept: 'verdict',
    record: edit((c) => { c.check.passed = false; c.verdict.result = 'FAIL'; c.verdict.corrections = ['AC3: the command exits non-zero. Fix it and rerun.'] })(VALID),
  },
  {
    id: 'pass-with-guard', title: 'PASS on a command justified as a guard', concept: 'mutation',
    record: edit((c) => { c.mutation.discriminates = false; c.verdict.regressionGuard = 'The command protects behaviour that must not change.' })(VALID),
  },
]

// ---- Trace the tamper ---------------------------------------------------------------------------------------

export type TraceId = 'criteria' | 'packet' | 'check' | 'mutation' | 'verdict'
export const TRACE: { id: TraceId; label: string; concept: Concept; note: string; to: TraceId[] }[] = [
  { id: 'criteria', label: 'Pinned criteria', concept: 'pinning', note: 'baseline.json, hashed by cf.py start. Every packet must equal it.', to: ['packet'] },
  { id: 'packet', label: 'Packet', concept: 'planner-gate', note: 'Files, criteria and commands for the Worker. The check, the mutation file and the dispatch all bind to its hash.', to: ['check', 'mutation', 'verdict'] },
  { id: 'check', label: 'Command check', concept: 'separation', note: 'check-aN.json: cf.py reruns the commands, independent: false. It is not the verdict.', to: ['verdict'] },
  { id: 'mutation', label: 'Mutation check', concept: 'mutation', note: 'mutation-aN.json: bound to the packet and report hashes.', to: ['verdict'] },
  { id: 'verdict', label: 'Verdict', concept: 'verdict', note: 'Must echo the nonce bound to the packet, report, check and mutation hashes.', to: [] },
]

// Stages whose records stop matching when `id` is altered: everything reachable along the edges.
export function downstream(id: TraceId): TraceId[] {
  const seen = new Set<TraceId>()
  const walk = (n: TraceId) => {
    for (const next of TRACE.find((t) => t.id === n)!.to) {
      if (!seen.has(next)) { seen.add(next); walk(next) }
    }
  }
  walk(id)
  return [...seen]
}
