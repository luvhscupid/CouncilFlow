import { test } from 'node:test'
import assert from 'node:assert/strict'
import { AREAS, AREA_EXERCISE } from './content.ts'
import type { Area, Tag } from './content.ts'
import { KEY, appendAttempt, foldProfile, nextPractice, readAttempts, statusOf } from './profile.ts'
import type { Attempt, Store } from './profile.ts'

const memory = (): Store & { map: Map<string, string> } => {
  const map = new Map<string, string>()
  return { map, getItem: (k) => map.get(k) ?? null, setItem: (k, v) => void map.set(k, v) }
}
const NOW = Date.UTC(2026, 11, 1)
const DAY = 86_400_000
const ev = (area: Area, tag: Tag, ok: boolean, daysAgo = 0): Attempt => ({ area, tag, ok, at: NOW - daysAgo * DAY })

test('append then read through a fresh reader round-trips', () => {
  const s = memory()
  assert.equal(appendAttempt(s, ev('grammar', 'past-tense', false)), true)
  assert.equal(appendAttempt(s, ev('grammar', 'article', true)), true)
  const again = { getItem: (k: string) => s.map.get(k) ?? null, setItem: () => {} }
  assert.deepEqual(readAttempts(again), [ev('grammar', 'past-tense', false), ev('grammar', 'article', true)])
})

test('corrupt or wrongly shaped storage reads as empty', () => {
  const s = memory()
  s.map.set(KEY, '{not json')
  assert.deepEqual(readAttempts(s), [])
  s.map.set(KEY, JSON.stringify([{ area: 'grammar' }]))
  assert.deepEqual(readAttempts(s), [])
  s.map.set(KEY, '{"a":1}')
  assert.deepEqual(readAttempts(s), [])
})

test('the log is capped and a throwing store returns false', () => {
  const s = memory()
  for (let i = 0; i < 520; i++) appendAttempt(s, ev('grammar', 'article', true, i / 1000))
  assert.equal(readAttempts(s).length, 500)
  assert.equal(appendAttempt({ getItem: () => null, setItem: () => { throw new Error('quota') } }, ev('grammar', 'article', true)), false)
})

test('a recurring weak area outranks clean ones and names its most-missed tag', () => {
  const events = [
    ...Array.from({ length: 6 }, () => ev('grammar', 'past-tense', false, 1)),
    ev('grammar', 'article', false, 1),
    ...Array.from({ length: 6 }, () => ev('vocabulary', 'word-meaning', true, 1)),
  ]
  const p = foldProfile(events, NOW)
  assert.ok(p.grammar.weakness > 0.8)
  assert.ok(p.vocabulary.weakness < 0.3)
  assert.equal(p.grammar.topTag, 'past-tense')
  assert.equal(p.vocabulary.topTag, null)
  assert.equal(statusOf(p.grammar), 'needs work')
  assert.equal(statusOf(p.vocabulary), 'steady')
  const rec = nextPractice(p)
  assert.deepEqual([rec.area, rec.exercise], ['grammar', 'conversation'])
  assert.equal(rec.reason, 'Grammar needs the most practice, mostly past-tense.')
})

test('older errors weigh less than recent ones', () => {
  const recent = foldProfile([ev('expression', 'naturalness', false, 0), ev('expression', 'naturalness', true, 60)], NOW)
  const old = foldProfile([ev('expression', 'naturalness', false, 60), ev('expression', 'naturalness', true, 0)], NOW)
  assert.ok(recent.expression.weakness > old.expression.weakness)
})

test('cold start is deterministic and thin data stays near neutral', () => {
  const cold = foldProfile([], NOW)
  assert.ok(AREAS.every((a) => cold[a].weakness === 0.5 && cold[a].state === 'new' && cold[a].samples === 0))
  const rec = nextPractice(cold)
  assert.deepEqual([rec.area, rec.exercise], ['grammar', 'conversation'])
  assert.equal(rec.reason, 'Nothing practiced yet. Start with Grammar.')
  const thin = foldProfile([ev('confidence', 'tone', false)], NOW)
  assert.equal(thin.confidence.state, 'new')
  assert.ok(thin.confidence.weakness > 0.5 && thin.confidence.weakness < 0.7)
  const firm = foldProfile(Array.from({ length: 20 }, () => ev('confidence', 'tone', false)), NOW)
  assert.ok(firm.confidence.weakness > 0.9)
})

test('nextPractice maps every area to its fixed exercise', () => {
  for (const area of AREAS) {
    const events = Array.from({ length: 8 }, () => ev(area, area === 'grammar' ? 'article' : area === 'vocabulary' ? 'word-meaning' : area === 'construction' ? 'word-order' : area === 'expression' ? 'naturalness' : area === 'articulation' ? 'pronunciation' : 'tone', false))
    const rec = nextPractice(foldProfile(events, NOW))
    assert.deepEqual([rec.area, rec.exercise], [area, AREA_EXERCISE[area]])
  }
  assert.deepEqual(AREAS.map((a) => AREA_EXERCISE[a]), ['conversation', 'wordContext', 'builder', 'natural', 'articulation', 'tone'])
})
