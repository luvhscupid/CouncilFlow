import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { checkAnswer, diffTokens, matchRatio, normalize, scanErrors, tokenize } from './engine.ts'
import { AREAS, INTENTS, TAGS, TAG_AREA } from './content.ts'

const school = INTENTS[0]
const market = INTENTS[1]
const zoo = INTENTS[2]

test('tokenize keeps char offsets and apostrophes', () => {
  const t = tokenize("He don't like it.")
  assert.deepEqual(t.map((x) => x.text), ['He', "don't", 'like', 'it'])
  assert.deepEqual([t[1].start, t[1].end], [3, 8])
})

test('subject-verb: reports tag, span and corrected sentence', () => {
  const r = checkAnswer(school, 'She go to school every day')
  assert.equal(r.verdict, 'error')
  assert.equal(r.errors.length, 1)
  const e = r.errors[0]
  assert.deepEqual([e.tag, e.wrong, e.fix, e.start, e.end], ['subject-verb', 'go', 'goes', 4, 6])
  assert.equal(e.corrected, 'She goes to school every day')
  assert.equal(r.corrected, 'She goes to school every day')
})

test('subject-verb: don\'t, is/are, has/have, plural noun subjects, adverbs', () => {
  assert.deepEqual(scanErrors("He don't like tea").map((e) => [e.wrong, e.fix]), [["don't", "doesn't"]])
  assert.deepEqual(scanErrors('They is happy').map((e) => [e.wrong, e.fix]), [['is', 'are']])
  assert.deepEqual(scanErrors('I has a dog').map((e) => [e.wrong, e.fix]), [['has', 'have']])
  assert.deepEqual(scanErrors('The students goes home').map((e) => [e.wrong, e.fix]), [['goes', 'go']])
  assert.deepEqual(scanErrors('My sister often walk to work').map((e) => [e.wrong, e.fix]), [['walk', 'walks']])
  assert.equal(scanErrors('You was late')[0].fix, 'were')
})

test('article: a/an by sound, mass nouns, and case', () => {
  const a = scanErrors('I see a elephant')[0]
  assert.deepEqual([a.tag, a.wrong, a.fix, a.corrected], ['article', 'a', 'an', 'I see an elephant'])
  assert.equal(scanErrors('He is an university student')[0].fix, 'a')
  assert.equal(scanErrors('Wait an hour').length, 0)
  assert.equal(scanErrors('She has a one-way ticket').length, 0)
  const m = scanErrors('I need an advice')[0]
  assert.deepEqual([m.tag, m.wrong, m.fix, m.corrected], ['article', 'an', '', 'I need advice'])
  assert.equal(scanErrors('An advice is useful')[0].corrected, 'Advice is useful')
  assert.equal(scanErrors('It was a homework assignment').length, 0)
  assert.equal(scanErrors('A elephant sleeps')[0].fix, 'An')
})

test('past-tense: trigger words, overgeneralised and did+past', () => {
  const y = checkAnswer(market, 'Yesterday I go to the market')
  assert.equal(y.verdict, 'error')
  assert.deepEqual([y.errors[0].tag, y.errors[0].wrong, y.errors[0].fix], ['past-tense', 'go', 'went'])
  assert.equal(y.corrected, 'Yesterday I went to the market')
  assert.deepEqual(scanErrors('I goed home').map((e) => [e.tag, e.wrong, e.fix]), [['past-tense', 'goed', 'went']])
  assert.deepEqual(scanErrors('I did went home').map((e) => [e.tag, e.wrong, e.fix]), [['past-tense', 'went', 'go']])
  assert.deepEqual(scanErrors("Did you watched it?").map((e) => e.fix), ['watch'])
  assert.deepEqual(scanErrors('Last week she buys a hat').map((e) => [e.tag, e.fix]), [['past-tense', 'bought']])
  assert.deepEqual(scanErrors('We ate pizza two days ago').length, 0)
  assert.deepEqual(scanErrors('Yesterday it is cold').map((e) => e.fix), ['was'])
})

test('correct sentences and unknown words stay silent', () => {
  for (const s of ['She goes to school every day', 'Yesterday I went to the market', 'Let it go', 'He and she go home', 'I see an elephant', 'Yesterday I will not go', 'Colorless green ideas sleep furiously']) {
    assert.deepEqual(scanErrors(s), [], s)
  }
})

test('several phrasings of one intent are accepted', () => {
  for (const s of ['She goes to school every day', 'My sister walks to school', 'Mia takes the bus to school.', 'She attends school daily', "She goes to school every day!"]) {
    assert.equal(checkAnswer(school, s).verdict, 'correct', s)
  }
  for (const s of ['I went to the market yesterday', 'We visited the market last week', 'Yesterday I walked to the market']) {
    assert.equal(checkAnswer(market, s).verdict, 'correct', s)
  }
  assert.equal(checkAnswer(zoo, "There's an elephant!").verdict, 'correct')
})

test('off-intent answers are neither correct nor an error', () => {
  const r = checkAnswer(school, 'The weather is nice')
  assert.deepEqual([r.verdict, r.errors.length], ['off-intent', 0])
  assert.equal(checkAnswer(school, '').verdict, 'off-intent')
})

test('normalize expands contractions and strips punctuation', () => {
  assert.equal(normalize("I'm sure; she's here, isn't she?"), 'i am sure she is here is not she')
})

test('diffTokens: ranges, ordering and agreement with the engine span', () => {
  const ops = diffTokens('She go to school', 'She goes to school')
  assert.deepEqual(ops.map((o) => o.op), ['equal', 'delete', 'insert', 'equal', 'equal'])
  assert.deepEqual([ops[1].text, ops[1].start, ops[1].end], ['go', 4, 6])
  assert.deepEqual([ops[2].text, ops[2].start, ops[2].end], ['goes', 4, 8])
  assert.deepEqual([ops[3].start, ops[3].bStart], [7, 9])
})

test('diffTokens delete span equals the engine span for each grammar error', () => {
  const sentences = ['She go to school every day', 'I see a elephant', 'I need an advice', 'Yesterday I go to the market', 'I goed home', 'I did went home', 'They is happy']
  for (const s of sentences) {
    for (const e of scanErrors(s)) {
      const del = diffTokens(s, e.corrected).find((o) => o.op === 'delete')
      assert.ok(del, s)
      assert.deepEqual([del.start, del.end], [e.start, e.end], s)
    }
  }
})

test('matchRatio is a token match of target against transcript', () => {
  assert.equal(matchRatio('The weather is nice today', 'the weather is nice today'), 1)
  assert.equal(matchRatio('The weather is nice today', 'the weather is nice'), 0.8)
  assert.equal(matchRatio('The weather is nice today', 'banana'), 0)
})

test('content tables are consistent', () => {
  assert.deepEqual(Object.keys(TAG_AREA).sort(), [...TAGS].sort())
  assert.ok(Object.values(TAG_AREA).every((a) => AREAS.includes(a)))
})

test('engine, profile and content never touch the DOM or storage', () => {
  for (const f of ['engine.ts', 'profile.ts', 'content.ts']) {
    const src = readFileSync(new URL(`./${f}`, import.meta.url), 'utf8')
    assert.ok(!/\b(localStorage|sessionStorage|window|document|navigator)\b/.test(src), f)
  }
})
