// Pure rule engine. Rules fire only when every word involved is in a content.ts table, so unknown words are never judged.
import type { Intent, Tag } from './content.ts'
import {
  ADVERBS, CLAUSE_OPENERS, CONSONANT_SOUND, DETERMINERS, MASS_FOLLOW, MASS_NOUNS, OBJECT_CUES, OVERGENERALISED,
  PAST_UNITS, PL_NOUNS, PRONOUN_PL, PRONOUN_SG, SG_NOUNS, VERBS, VOWEL_SOUND,
} from './content.ts'

export type Token = { text: string; start: number; end: number }
export type GrammarError = { tag: Tag; start: number; end: number; wrong: string; fix: string; corrected: string }
export type Verdict = 'correct' | 'error' | 'off-intent'
export type DiffOp = { op: 'equal' | 'delete' | 'insert'; text: string; start: number; end: number; bStart?: number; bEnd?: number }

export function tokenize(text: string): Token[] {
  return [...text.matchAll(/[\p{L}\p{N}]+(?:['’][\p{L}]+)*/gu)].map((m) => ({ text: m[0], start: m.index, end: m.index + m[0].length }))
}

const low = (s: string) => s.toLowerCase().replace(/’/g, "'")

export function normalize(text: string): string {
  return low(text)
    .replace(/\bcan't\b/g, 'can not').replace(/\bwon't\b/g, 'will not').replace(/\blet's\b/g, 'let us')
    .replace(/n't\b/g, ' not').replace(/'re\b/g, ' are').replace(/'m\b/g, ' am').replace(/'ll\b/g, ' will')
    .replace(/'ve\b/g, ' have').replace(/'d\b/g, ' would').replace(/'s\b/g, ' is')
    .replace(/[^\p{L}\p{N}\s]/gu, ' ').replace(/\s+/g, ' ').trim()
}

const BASE = new Map(VERBS.map((v) => [v[0], v]))
const THIRD = new Map(VERBS.map((v) => [v[1], v]))
const PAST = new Map(VERBS.map((v) => [v[2], v]))
const set = (a: string[]) => new Set(a)
const [SG_PRON, PL_PRON, SG_N, PL_N, DET, ADV, OBJ, OPEN, UNITS, MASS, FOLLOW] =
  [PRONOUN_SG, PRONOUN_PL, SG_NOUNS, PL_NOUNS, DETERMINERS, ADVERBS, OBJECT_CUES, CLAUSE_OPENERS, PAST_UNITS, MASS_NOUNS, MASS_FOLLOW].map(set)

type Kind = 'i' | 'sg' | 'pl'
const BE_PAST: Record<Kind, string> = { i: 'was', sg: 'was', pl: 'were' }
const BE_NOW: Record<Kind, string> = { i: 'am', sg: 'is', pl: 'are' }

// The agreement fix for `w` after a subject of this kind, or null when `w` is fine or not a judged verb.
function agreementFix(kind: Kind, w: string): string | null {
  if (kind === 'sg') {
    if (w === "don't") return "doesn't"
    if (w === 'am' || w === 'are') return 'is'
    if (w === 'were') return 'was'
    return BASE.get(w)?.[1] ?? null
  }
  if (w === "doesn't") return "don't"
  if (w === 'is' || w === 'are' || w === 'am') return w === BE_NOW[kind] ? null : BE_NOW[kind]
  if (w === 'was' && kind === 'pl') return 'were'
  return THIRD.get(w)?.[0] ?? null
}

function matchCase(wrong: string, fix: string) {
  return fix && wrong[0] !== wrong[0].toLowerCase() ? fix[0].toUpperCase() + fix.slice(1) : fix
}

function applyFixes(text: string, errs: Pick<GrammarError, 'start' | 'end' | 'fix'>[]): string {
  let out = text
  for (const e of [...errs].sort((a, b) => b.start - a.start)) {
    let [s, t] = [e.start, e.end]
    if (!e.fix) {
      if (/\s/.test(out[t] ?? '')) t++
      else if (s > 0 && /\s/.test(out[s - 1])) s--
    }
    out = out.slice(0, s) + e.fix + out.slice(t)
    if (!e.fix && s === 0) out = out.charAt(0).toUpperCase() + out.slice(1)
  }
  return out
}

// Rule scan only; intents are not involved.
export function scanErrors(text: string): GrammarError[] {
  const toks = tokenize(text)
  const w = toks.map((t) => low(t.text))
  const sentence: number[] = []
  let s = 0
  toks.forEach((t, i) => {
    if (i && /[.!?;]/.test(text.slice(toks[i - 1].end, t.start))) s++
    sentence.push(s)
  })
  const past = (i: number) => w.some((x, j) => sentence[j] === sentence[i] && (x === 'yesterday' || x === 'ago' || (x === 'last' && UNITS.has(w[j + 1] ?? ''))))
  const clauseStart = (i: number) => i === 0 || /[,.;!?]/.test(text.slice(toks[i - 1].end, toks[i].start)) || OPEN.has(w[i - 1])
  const subject = (i: number): Kind | null => {
    if (w[i] === 'i') return OBJ.has(w[i - 1]) || w[i - 1] === 'and' ? null : 'i'
    if (SG_PRON.has(w[i]) || PL_PRON.has(w[i])) return OBJ.has(w[i - 1]) || w[i - 1] === 'and' ? null : SG_PRON.has(w[i]) ? 'sg' : 'pl'
    const head = clauseStart(i) || (DET.has(w[i - 1]) && clauseStart(i - 1))
    if (!head) return null
    return SG_N.has(w[i]) ? 'sg' : PL_N.has(w[i]) ? 'pl' : null
  }

  const found: Omit<GrammarError, 'corrected'>[] = []
  const flagged = new Set<number>()
  const flag = (i: number, tag: Tag, fix: string) => {
    flagged.add(i)
    found.push({ tag, start: toks[i].start, end: toks[i].end, wrong: toks[i].text, fix: matchCase(toks[i].text, fix) })
  }

  toks.forEach((_, i) => {
    // Forms like "goed" are never words.
    if (OVERGENERALISED[w[i]]) flag(i, 'past-tense', OVERGENERALISED[w[i]])

    // "did went", "didn't went", "did you went": the main verb after "did" stays in the base form.
    if (w[i] === 'did' || w[i] === "didn't") {
      let j = i + 1
      if (w[j] === 'not') j++
      if (SG_PRON.has(w[j]) || PL_PRON.has(w[j]) || w[j] === 'i') j++
      const v = PAST.get(w[j] ?? '')
      if (v) flag(j, 'past-tense', v[0])
    }

    // article
    if ((w[i] === 'a' || w[i] === 'an') && w[i + 1] && /^\s+$/.test(text.slice(toks[i].end, toks[i + 1].start))) {
      const n = w[i + 1]
      if (MASS.has(n) && (i + 2 >= toks.length || FOLLOW.has(w[i + 2]))) flag(i, 'article', '')
      else if (/^[a-z]/.test(n) && !(toks[i + 1].text.length > 1 && toks[i + 1].text === toks[i + 1].text.toUpperCase())) {
        const vowel = VOWEL_SOUND.test(n) || (/^[aeiou]/.test(n) && !CONSONANT_SOUND.test(n))
        if (w[i] === 'a' && vowel) flag(i, 'article', 'an')
        if (w[i] === 'an' && !vowel) flag(i, 'article', 'a')
      }
    }

    // A subject followed by a verb, allowing one adverb in between.
    const kind = subject(i)
    if (!kind) return
    const j = i + 1 + (ADV.has(w[i + 1]) ? 1 : 0)
    if (j >= toks.length) return
    const v = w[j]
    if (past(i)) {
      if (v === 'am' || v === 'is' || v === 'are') return flag(j, 'past-tense', BE_PAST[kind])
      const verb = BASE.get(v) ?? THIRD.get(v)
      if (verb) return flag(j, 'past-tense', verb[2])
    }
    const fix = agreementFix(kind, v)
    if (fix) flag(j, 'subject-verb', fix)
  })

  return found
    .filter((e, k) => found.findIndex((o) => o.start === e.start) === k)
    .sort((a, b) => a.start - b.start)
    .map((e) => ({ ...e, corrected: applyFixes(text, [e]) }))
}

export function checkAnswer(intent: Intent, text: string): { verdict: Verdict; errors: GrammarError[]; corrected: string } {
  const errors = scanErrors(text)
  const corrected = applyFixes(text, errors)
  if (errors.length) return { verdict: 'error', errors, corrected }
  const norm = ` ${normalize(text)} `
  const exact = intent.accepts.some((a) => ` ${normalize(a)} ` === norm)
  const grouped = intent.must.every((g) => g.some((syn) => norm.includes(` ${normalize(syn)} `)))
  return { verdict: exact || grouped ? 'correct' : 'off-intent', errors, corrected }
}

// Word-level LCS. Equal and delete ranges index into `a`; insert ranges index into `b`; equal ops also carry the `b` range.
export function diffTokens(a: string, b: string): DiffOp[] {
  const [ta, tb] = [tokenize(a), tokenize(b)]
  const [wa, wb] = [ta.map((t) => low(t.text)), tb.map((t) => low(t.text))]
  const lcs = Array.from({ length: ta.length + 1 }, () => new Array<number>(tb.length + 1).fill(0))
  for (let i = ta.length - 1; i >= 0; i--)
    for (let j = tb.length - 1; j >= 0; j--)
      lcs[i][j] = wa[i] === wb[j] ? lcs[i + 1][j + 1] + 1 : Math.max(lcs[i + 1][j], lcs[i][j + 1])
  const ops: DiffOp[] = []
  let i = 0
  let j = 0
  while (i < ta.length || j < tb.length) {
    if (i < ta.length && j < tb.length && wa[i] === wb[j] && lcs[i][j] === lcs[i + 1][j + 1] + 1) {
      ops.push({ op: 'equal', text: ta[i].text, start: ta[i].start, end: ta[i].end, bStart: tb[j].start, bEnd: tb[j].end })
      i++
      j++
    } else if (i < ta.length && (j >= tb.length || lcs[i + 1][j] >= lcs[i][j + 1])) {
      ops.push({ op: 'delete', text: ta[i].text, start: ta[i].start, end: ta[i].end })
      i++
    } else {
      ops.push({ op: 'insert', text: tb[j].text, start: tb[j].start, end: tb[j].end })
      j++
    }
  }
  return ops
}

// Share of the target's words found, in order, in what was said. Token match only; this is not pronunciation scoring.
export function matchRatio(target: string, said: string): number {
  const n = tokenize(target).length
  return n ? diffTokens(target, said).filter((o) => o.op === 'equal').length / n : 0
}
