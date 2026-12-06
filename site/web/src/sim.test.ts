// The scripted walkthroughs must not contradict the 2.x contract they illustrate.
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { scenarios } from './sim.ts'

test('every scenario starts and ends with the Owner', () => {
  for (const s of scenarios) {
    assert.equal(s.steps[0].from, 'owner', s.id)
    assert.equal(s.steps.at(-1)!.to, 'owner', s.id)
  }
})

test('council scenarios follow the contract', () => {
  for (const s of scenarios.filter((x) => x.id !== 'solo')) {
    assert.equal(s.steps[1].file, 'baseline.json', `${s.id}: criteria are pinned first`)
    const verdicts = s.steps.filter((x) => x.from === 'verifier')
    const attempts = new Set(s.steps.filter((x) => x.to === 'worker').map((x) => x.attempt))
    assert.ok(attempts.size <= 3, `${s.id}: at most three attempts`)
    assert.equal(verdicts.length, attempts.size, `${s.id}: every attempt gets an independent verdict`)
    for (const v of verdicts) {
      const i = s.steps.indexOf(v)
      assert.ok(s.steps.slice(0, i).some((x) => x.to === 'verifier' && x.attempt === v.attempt), 'verdict follows its dispatch')
    }
    const last = verdicts.at(-1)!
    assert.equal(s.outcome === 'verified', last.tone === 'pass', `${s.id}: verified only after a PASS`)
    if (s.outcome === 'escalated') assert.equal(attempts.size, 3)
  }
})

test('the solo contrast never shows a Verifier', () => {
  const solo = scenarios.find((x) => x.id === 'solo')!
  assert.ok(solo.steps.every((x) => x.from !== 'verifier' && x.to !== 'verifier'))
})
