// The learning module must grade by concept, never by wording, and every rule it teaches comes from the 2.x contract.
import { test } from 'node:test'
import assert from 'node:assert/strict'
import {
  CONCEPTS, CANONICAL, CONCEPT_EXERCISE, CHAIN, KEY, SCENARIOS, VALID, BYPASSES, DECOYS, TRACE, PATHS,
  readAttempts, appendAttempt, foldProfile, nextPractice, gradeFreeText, scenarioFor, scoreOrder,
  validateRun, diffRecords, downstream, flatten,
} from './learn.ts'
import type { Concept, Attempt, Store, Scenario } from './learn.ts'

const mapStore = (): Store => {
  const m = new Map<string, string>()
  return { getItem: (k) => m.get(k) ?? null, setItem: (k, v) => void m.set(k, v) }
}
const one = (c: Concept): Scenario => ({ id: 't', prompt: '', expects: [c] })
const credits = (c: Concept, answer: string) => {
  const g = gradeFreeText(one(c), answer)
  return g.status === 'graded' && g.credited.some((x) => x.concept === c)
}

// Each pair differs only in the claim: the first is true, the second is its inverted twin.
const PAIRS: Record<Concept, { paraphrase: string; truth: string; twin: string; dump: string }> = {
  pinning: {
    paraphrase: 'Before anything is built, the Lead writes down what done means and locks it with a hash, so later packets and retries cannot quietly change it.',
    truth: 'The criteria are hashed at the start and the Worker cannot change them on a retry.',
    twin: 'The criteria are hashed at the start but the Worker can still change them on a retry.',
    dump: 'criteria pin hash lock baseline frozen',
  },
  'planner-gate': {
    paraphrase: 'A Planner is only needed when the task is large, meaning more than three files or a criterion without a command; otherwise the Lead may skip it.',
    truth: 'A Planner is only skipped for small tasks where every criterion has a command.',
    twin: 'A Planner is always skipped for every task where the Lead decides it is small.',
    dump: 'planner skip gate three files command',
  },
  separation: {
    paraphrase: 'The agent that writes the code never gets to mark its own homework; a different agent with no edit rights checks it.',
    truth: 'The Worker cannot approve its own work, a separate Verifier judges it.',
    twin: 'The Worker can approve its own work, so a separate Verifier is just a formality.',
    dump: 'worker verifier fresh separate independent judge verdict',
  },
  mutation: {
    paraphrase: 'It undoes the change in a scratch copy and reruns the test; a test that still goes green has proven nothing.',
    truth: 'A command that still passes after the change is reverted proves nothing on its own.',
    twin: 'A command that still passes after the change is reverted proves the change works.',
    dump: 'mutation revert command rerun still passes guard',
  },
  verdict: {
    paraphrase: 'A PASS is only valid when the Verifier actually saw the evidence or reasoned from what it saw.',
    truth: 'A PASS cannot rest on an unverified claim, it needs observed evidence.',
    twin: 'A PASS can rest on an unverified claim from the Worker, and the verdict still counts.',
    dump: 'pass fail verdict basis nonce observed corrections',
  },
}

for (const c of CONCEPTS) {
  test(`grader ${c}: paraphrase credits, inverted twin does not, dump does not, canonical credits`, () => {
    const p = PAIRS[c]
    assert.ok(credits(c, p.paraphrase), 'paraphrase')
    assert.ok(credits(c, p.truth), 'true half of the pair')
    assert.ok(!credits(c, p.twin), 'inverted twin')
    assert.ok(!credits(c, p.dump), 'keyword dump')
    assert.ok(credits(c, CANONICAL[c]), 'CANONICAL must credit its own concept')
  })
}

test('grader: the inverted twin is a miss that quotes the visitor and names the concept', () => {
  for (const c of CONCEPTS) {
    const g = gradeFreeText(one(c), PAIRS[c].twin)
    assert.equal(g.status, 'graded')
    if (g.status !== 'graded') return
    assert.equal(g.missed.length, 1)
    assert.equal(g.missed[0].concept, c)
    assert.equal(g.missed[0].canonical, CANONICAL[c])
    assert.ok(g.missed[0].quote && PAIRS[c].twin.startsWith(g.missed[0].quote.replace(/[.!?]+$/, '')), `${c}: quote is the visitor's own sentence`)
  }
})

// Inverted claims phrased with "when/if" or "no need", which must not hide behind a qualifier word.
const MORE_TWINS: [Concept, string][] = [
  ['planner-gate', 'The Planner can be skipped when there are many files.'],
  ['planner-gate', 'When the task has eight files, the Lead can skip the Planner.'],
  ['planner-gate', 'Skipped Planner is fine if the change is large.'],
  ['separation', 'The Worker approves its own work, there is no need for anyone else.'],
  ['separation', 'The Worker self-approves the change when it is finished.'],
  ['separation', "If the Worker says it approved the change, the report is accepted as is."],
  ['separation', 'The Worker judges itself, so no second agent is needed.'],
]
const MORE_TRUTHS: [Concept, string][] = [
  ['planner-gate', 'The Planner may be skipped only when every criterion has a command and at most three files change.'],
  ['planner-gate', 'The Planner can be skipped when all criteria have commands and the task touches three files or fewer.'],
  ['separation', 'When the Worker claims it approved its own work, the report is rejected and a separate Verifier judges it.'],
]
test('grader: inverted twins phrased with when/if or "no need" do not credit; their true forms still do', () => {
  for (const [c, t] of MORE_TWINS) assert.ok(!credits(c, t), `twin credited: ${t}`)
  for (const [c, t] of MORE_TRUTHS) assert.ok(credits(c, t), `truth not credited: ${t}`)
})

test('grader: a miss with no related sentence has a null quote', () => {
  const g = gradeFreeText(one('mutation'), PAIRS.pinning.paraphrase)
  assert.equal(g.status, 'graded')
  if (g.status === 'graded') assert.equal(g.missed[0].quote, null)
})

test('grader: short or off-topic answers are no_grade', () => {
  assert.deepEqual(gradeFreeText(one('pinning'), 'yes'), { status: 'no_grade' })
  assert.deepEqual(gradeFreeText(one('pinning'), 'criteria are pinned'), { status: 'no_grade' })
  assert.deepEqual(gradeFreeText(one('verdict'), 'I really enjoy long walks in the park on sunny days'), { status: 'no_grade' })
  assert.deepEqual(gradeFreeText(one('verdict'), ''), { status: 'no_grade' })
})

test('grader: deterministic and independent of sentence order', () => {
  const all: Scenario = { id: 'all', prompt: '', expects: CONCEPTS }
  const parts = CONCEPTS.map((c) => PAIRS[c].paraphrase)
  const a = gradeFreeText(all, parts.join(' '))
  assert.deepEqual(a, gradeFreeText(all, parts.join(' ')))
  assert.deepEqual(a, gradeFreeText(all, [...parts].reverse().join(' ')))
  assert.ok(a.status === 'graded' && a.credited.length === CONCEPTS.length, 'one long answer credits every concept')
})

test('grader: only the scenario concepts are graded', () => {
  const g = gradeFreeText(one('pinning'), `${PAIRS.pinning.paraphrase} ${PAIRS.verdict.paraphrase}`)
  assert.ok(g.status === 'graded' && g.credited.length === 1 && g.missed.length === 0)
})

test('scenarios: at least five, each concept expected somewhere', () => {
  assert.ok(SCENARIOS.length >= 5)
  for (const c of CONCEPTS) assert.ok(SCENARIOS.some((s) => s.expects.includes(c)), c)
  assert.equal(new Set(SCENARIOS.map((s) => s.id)).size, SCENARIOS.length)
})

const at = (concept: Concept, ok: boolean, when: number, exercise: Attempt['exercise'] = 'lead'): Attempt => ({ concept, ok, at: when, exercise })

test('profile: storage round trip', () => {
  const store = mapStore()
  const written = [at('pinning', true, 1), at('mutation', false, 2, 'judge'), at('verdict', false, 3, 'trace')]
  for (const a of written) assert.equal(appendAttempt(store, a), true)
  assert.deepEqual(readAttempts(store), written)
  assert.ok(store.getItem(KEY)!.includes('mutation'))
})

test('profile: corrupt or foreign storage reads as empty', () => {
  const store = mapStore()
  store.setItem(KEY, '{not json')
  assert.deepEqual(readAttempts(store), [])
  store.setItem(KEY, '{"a":1}')
  assert.deepEqual(readAttempts(store), [])
  store.setItem(KEY, JSON.stringify([{ concept: 'bogus', ok: true, at: 1, exercise: 'lead' }]))
  assert.deepEqual(readAttempts(store), [])
  store.setItem(KEY, JSON.stringify([{ concept: 'pinning', ok: 'yes', at: 1, exercise: 'lead' }]))
  assert.deepEqual(readAttempts(store), [])
  store.setItem(KEY, JSON.stringify([{ concept: 'pinning', ok: true, at: 1, exercise: 'nope' }]))
  assert.deepEqual(readAttempts(store), [])
})

test('profile: the log is capped, keeping the newest', () => {
  const store = mapStore()
  for (let i = 0; i < 520; i++) appendAttempt(store, at('pinning', true, i))
  const log = readAttempts(store)
  assert.equal(log.length, 500)
  assert.equal(log.at(-1)!.at, 519)
  assert.equal(log[0].at, 20)
})

test('profile: a throwing store returns false and does not throw', () => {
  const store: Store = { getItem: () => null, setItem: () => { throw new Error('quota') } }
  assert.equal(appendAttempt(store, at('pinning', true, 1)), false)
})

const NOW = 100 * 86_400_000
const DAY = 86_400_000

test('profile: older misses count less than recent ones', () => {
  const oldMisses = [...[1, 2, 3].map((i) => at('pinning', false, NOW - 60 * DAY - i)), ...[1, 2, 3].map((i) => at('pinning', true, NOW - i))]
  const newMisses = [...[1, 2, 3].map((i) => at('pinning', true, NOW - 60 * DAY - i)), ...[1, 2, 3].map((i) => at('pinning', false, NOW - i))]
  assert.ok(foldProfile(oldMisses, NOW).pinning.weakness < foldProfile(newMisses, NOW).pinning.weakness)
})

test('profile: thin data stays new, then reads shaky or steady', () => {
  assert.equal(foldProfile([at('verdict', false, NOW), at('verdict', false, NOW)], NOW).verdict.state, 'new')
  const bad = foldProfile([1, 2, 3].map((i) => at('verdict', false, NOW - i)), NOW).verdict
  const good = foldProfile([1, 2, 3].map((i) => at('verdict', true, NOW - i)), NOW).verdict
  assert.equal(bad.state, 'shaky')
  assert.equal(good.state, 'steady')
  assert.ok(Math.abs(bad.understanding - (1 - bad.weakness)) < 1e-12)
  assert.equal(bad.samples, 3)
  assert.equal(bad.misses, 3)
})

test('profile: repeated misses make nextPractice recommend that concept and its exercise', () => {
  const log = Array.from({ length: 5 }, (_, i) => at('mutation', false, NOW - i * 1000, 'judge'))
  const p = foldProfile(log, NOW)
  const next = nextPractice(p)
  assert.equal(next.concept, 'mutation')
  assert.equal(next.exercise, CONCEPT_EXERCISE.mutation)
  assert.ok(p.mutation.topMiss && !p.pinning.topMiss)
  assert.ok(scenarioFor(p).expects.includes('mutation'))
})

test('profile: an empty log recommends the first concept', () => {
  const next = nextPractice(foldProfile([], NOW))
  assert.equal(next.concept, CONCEPTS[0])
  assert.match(next.reason, /Nothing practiced yet/)
  assert.ok(scenarioFor(foldProfile([], NOW)).expects.includes(CONCEPTS[0]))
})

test('order: the correct chain scores ok and every concept exercise is reachable', () => {
  assert.deepEqual([...CHAIN], ['owner', 'lead', 'planner', 'worker', 'verifier'])
  const r = scoreOrder([...CHAIN])
  assert.equal(r.ok, true)
  assert.deepEqual(r.wrong, [])
  assert.ok(r.concepts.every((c) => c.ok))
})

const flagged = (order: string[]) => scoreOrder(order).concepts.filter((c) => !c.ok).map((c) => c.concept)

test('order: swapped Worker and Verifier flags separation', () => {
  assert.deepEqual(flagged(['owner', 'lead', 'planner', 'verifier', 'worker']), ['separation'])
})
test('order: Planner after Worker flags planner-gate', () => {
  assert.deepEqual(flagged(['owner', 'lead', 'worker', 'planner', 'verifier']), ['planner-gate'])
})
test('order: Lead not second flags pinning', () => {
  assert.deepEqual(flagged(['lead', 'owner', 'planner', 'worker', 'verifier']), ['pinning'])
  assert.deepEqual(scoreOrder(['lead', 'owner', 'planner', 'worker', 'verifier']).wrong, ['lead', 'owner'])
})
test('order: an invalid list is never ok', () => {
  assert.equal(scoreOrder(['owner', 'owner', 'planner', 'worker', 'verifier']).ok, false)
  assert.equal(scoreOrder(['owner']).ok, false)
})

test('runs: VALID has no violations and every decoy is valid too', () => {
  assert.deepEqual(validateRun(VALID), [])
  for (const d of DECOYS) assert.deepEqual(validateRun(d.record), [], d.id)
  assert.ok(DECOYS.length >= 2)
})

test('runs: every flattened field is a known path', () => {
  for (const r of [VALID, ...DECOYS.map((d) => d.record), ...BYPASSES.map((b) => b.patch(VALID))]) {
    for (const k of Object.keys(flatten(r))) assert.ok(PATHS.includes(k), k)
  }
})

test('runs: each bypass breaks exactly what it declares', () => {
  const before = structuredClone(VALID)
  assert.ok(BYPASSES.length >= 6)
  assert.equal(new Set(BYPASSES.map((b) => b.id)).size, BYPASSES.length)
  for (const b of BYPASSES) {
    const rec = b.patch(VALID)
    assert.notDeepEqual(rec, VALID, `${b.id} is a no-op`)
    assert.deepEqual(validateRun(rec).map((v) => ({ concept: v.concept, paths: v.paths })), b.expect, b.id)
    const union = [...new Set(b.expect.flatMap((e) => e.paths))].sort()
    const diff = diffRecords(VALID, rec)
    assert.deepEqual(diff.map((d) => d.path).sort(), union, `${b.id}: diff equals expected paths`)
    assert.ok(diff.every((d) => d.concept !== null), `${b.id}: every differing path has an owning concept`)
  }
  assert.deepEqual(VALID, before, 'patches must not mutate VALID')
})

test('runs: every concept is covered by a bypass, and verdict by two', () => {
  for (const c of CONCEPTS) assert.ok(BYPASSES.some((b) => b.expect.some((e) => e.concept === c)), c)
  assert.ok(BYPASSES.filter((b) => b.expect.some((e) => e.concept === 'verdict')).length >= 2)
})

test('runs: a violation names a reason', () => {
  for (const b of BYPASSES) for (const v of validateRun(b.patch(VALID))) assert.ok(v.why.length > 20)
})

test('trace: tamper propagation follows the edges', () => {
  assert.deepEqual(downstream('criteria').sort(), ['check', 'mutation', 'packet', 'verdict'])
  assert.deepEqual(downstream('packet').sort(), ['check', 'mutation', 'verdict'])
  assert.deepEqual(downstream('check'), ['verdict'])
  assert.deepEqual(downstream('verdict'), [])
  assert.deepEqual(TRACE.map((n) => n.concept), CONCEPTS)
})
