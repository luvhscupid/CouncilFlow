import { useState } from 'react'
import type { FormEvent } from 'react'
import type { ContextSet, NaturalPair, ToneSet } from './content.ts'
import { ARTICULATION_PHRASES, CONTEXT_SETS, NATURAL_PAIRS, POLITENESS_MARKERS, TONE_REASON, TONE_SETS } from './content.ts'
import { diffTokens, matchRatio, tokenize } from './engine.ts'
import { record } from './hooks.ts'
import { Marked, NextButton, Rounds, choice, field, ghost, primary, useLogOnce } from './exercises.tsx'
import type { ExProps, ItemProps } from './exercises.tsx'

const ranges = (text: string, ops: ReturnType<typeof diffTokens>, kind: 'delete' | 'insert'): [number, number][] =>
  ops.filter((o) => o.op === kind).map((o) => [o.start, o.end])

const NODES: [number, number][] = [[180, 44], [62, 240], [298, 240]]

function WordContext({ item, last, onNext }: ItemProps<ContextSet>) {
  const [active, setActive] = useState(0)
  const [picked, setPicked] = useState<number | null>(null)
  const q = item.question
  const pick = (i: number) => {
    if (picked !== null) return
    setPicked(i)
    record('word-meaning', i === q.answer)
  }
  return (
    <div>
      <p className="text-xl">The word <strong className="text-cyan">{item.word}</strong> changes meaning with its sentence. Hover or focus a sentence to see its meaning.</p>
      <svg viewBox="0 0 360 290" className="mx-auto mt-4 w-full max-w-md" role="img" aria-label={`${item.word} linked to ${item.contexts.length} meanings`}>
        {NODES.map(([x, y], i) => (
          <line key={i} x1="180" y1="142" x2={x} y2={y} strokeWidth={active === i ? 2.5 : 1} className={active === i ? 'stroke-violet' : 'stroke-silver/50'} />
        ))}
        <circle cx="180" cy="142" r="38" className="fill-graphite stroke-cyan" strokeWidth="2" />
        <text x="180" y="147" textAnchor="middle" className="fill-frost font-display text-[20px] font-bold">{item.word}</text>
        {item.contexts.map((c, i) => (
          <g key={c.meaning}>
            <rect x={NODES[i][0] - 58} y={NODES[i][1] - 18} width="116" height="36" rx="8" strokeWidth={active === i ? 2.5 : 1} className={active === i ? 'fill-violet/25 stroke-violet' : 'fill-graphite stroke-silver/50'} />
            <text x={NODES[i][0]} y={NODES[i][1] + 5} textAnchor="middle" className="fill-frost font-sans text-[14px]">{c.meaning}</text>
          </g>
        ))}
      </svg>
      <ul className="mt-2 space-y-2">
        {item.contexts.map((c, i) => (
          <li key={c.sentence}>
            <button className={`${choice} ${active === i ? 'border-violet' : ''}`} aria-pressed={active === i} onMouseEnter={() => setActive(i)} onFocus={() => setActive(i)} onClick={() => setActive(i)}>{c.sentence}</button>
          </li>
        ))}
      </ul>
      <p aria-live="polite" className="mt-2 text-silver">In "{item.contexts[active].sentence}" the word means: <span className="text-frost">{item.contexts[active].meaning}</span>.</p>
      <h3 className="mt-8 text-xl font-semibold">What does {item.word} mean here?</h3>
      <p className="mt-2 text-lg">{q.sentence}</p>
      <div role="group" aria-label="Meanings" className="mt-3 grid gap-2">
        {q.options.map((o, i) => (
          <button key={o} className={`${choice} ${picked !== null && i === q.answer ? 'border-violet' : ''}`} disabled={picked !== null} onClick={() => pick(i)}>{o}</button>
        ))}
      </div>
      <div aria-live="polite">
        {picked !== null && <p className="mt-4 text-lg"><span className="font-semibold text-violet">{picked === q.answer ? 'Correct.' : 'Not quite.'}</span> Here {item.word} means {q.options[q.answer]}.</p>}
      </div>
      {picked !== null && <NextButton last={last} onNext={onNext} />}
    </div>
  )
}

function Natural({ item, last, onNext }: ItemProps<NaturalPair>) {
  const [picked, setPicked] = useState<number | null>(null)
  const good = item.options[item.natural]
  const bad = item.options[1 - item.natural]
  const ops = diffTokens(bad, good)
  return (
    <div>
      <p className="text-xl">Which sentence sounds natural?</p>
      <div role="group" aria-label="Sentences" className="mt-4 grid gap-2">
        {item.options.map((o, i) => (
          <button key={o} className={`${choice} ${picked === i ? 'border-violet' : ''}`} disabled={picked !== null} onClick={() => { setPicked(i); record('naturalness', i === item.natural) }}>{o}</button>
        ))}
      </div>
      <div aria-live="polite">
        {picked !== null && (
          <div className="mt-5 space-y-2 text-lg">
            <p><span className="font-semibold text-violet">{picked === item.natural ? 'Correct.' : 'Not quite.'}</span> {item.reason}</p>
            <p><span className="text-silver">Less natural: </span><Marked text={bad} ranges={ranges(bad, ops, 'delete')} cls="hl-diff" /></p>
            <p><span className="text-silver">More natural: </span><Marked text={good} ranges={ranges(good, ops, 'insert')} cls="hl-diff" /></p>
            <p className="text-sm text-silver">Highlighted words are the ones that differ.</p>
          </div>
        )}
      </div>
      {picked !== null && <NextButton last={last} onNext={onNext} />}
    </div>
  )
}

function Tone({ item, last, onNext }: ItemProps<ToneSet>) {
  const [picked, setPicked] = useState<number | null>(null)
  const neutral = item.options.find((o) => o.level === 'neutral')!.text
  return (
    <div>
      <p className="text-xl">{item.situation} Which wording fits best?</p>
      <div role="group" aria-label="Wordings" className="mt-4 grid gap-2">
        {item.options.map((o, i) => (
          <button key={o.text} className={`${choice} ${picked === i ? 'border-violet' : ''}`} disabled={picked !== null} onClick={() => { setPicked(i); record('tone', o.level === item.best) }}>{o.text}</button>
        ))}
      </div>
      <div aria-live="polite">
        {picked !== null && (
          <div className="mt-5 space-y-3 text-lg">
            <p><span className="font-semibold text-violet">{item.options[picked].level === item.best ? 'Good choice.' : 'Not the best fit.'}</span> Best here: {item.best}. {TONE_REASON[item.best]}</p>
            <ul className="space-y-1">
              {item.options.map((o) => {
                const ops = diffTokens(neutral, o.text)
                const marks: [number, number][] = tokenize(o.text).filter((t) => POLITENESS_MARKERS.includes(t.text.toLowerCase())).map((t) => [t.start, t.end])
                const diffs = ranges(o.text, ops, 'insert').filter(([s]) => !marks.some(([m]) => m === s))
                return (
                  <li key={o.text}>
                    <span className="mr-2 font-mono text-sm text-silver">{o.level}</span>
                    <Marked text={o.text} ranges={[...marks, ...diffs]} cls="hl-tone" />
                  </li>
                )
              })}
            </ul>
            <p className="text-sm text-silver">Highlighted words differ from the neutral line or are politeness markers (please, could, would).</p>
          </div>
        )}
      </div>
      {picked !== null && <NextButton last={last} onNext={onNext} />}
    </div>
  )
}

type Rec = {
  lang: string; interimResults: boolean
  onresult: ((e: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void) | null
  onerror: ((e: { error: string }) => void) | null
  onend: (() => void) | null
  start(): void
}
const Speech = (window as unknown as { SpeechRecognition?: new () => Rec; webkitSpeechRecognition?: new () => Rec }).SpeechRecognition
  ?? (window as unknown as { webkitSpeechRecognition?: new () => Rec }).webkitSpeechRecognition

function Articulation({ item, last, onNext }: ItemProps<{ id: string; phrase: string }>) {
  const [note, setNote] = useState<string | null>(Speech ? null : 'Speech recognition is not available in this browser. Type what you would say instead.')
  const [listening, setListening] = useState(false)
  const [typed, setTyped] = useState('')
  const [said, setSaid] = useState<string | null>(null)
  const logOnce = useLogOnce()
  const target = item.phrase

  const evaluate = (s: string) => {
    setSaid(s)
    logOnce('pronunciation', matchRatio(target, s) >= 0.8)
  }
  const listen = () => {
    if (!Speech) return
    try {
      const r = new Speech()
      r.lang = 'en-US'
      r.interimResults = false
      r.onresult = (e) => evaluate(e.results[0][0].transcript)
      r.onerror = (e) => { setNote(`The microphone could not be used (${e.error}). Type what you said instead.`); setListening(false) }
      r.onend = () => setListening(false)
      setListening(true)
      r.start()
    } catch {
      setNote('The microphone could not be started. Type what you said instead.')
      setListening(false)
    }
  }
  const submit = (e: FormEvent) => {
    e.preventDefault()
    if (typed.trim()) evaluate(typed)
  }
  const ratio = said === null ? 0 : matchRatio(target, said)
  const ops = said === null ? [] : diffTokens(target, said)
  return (
    <div>
      <p className="text-xl">Say this phrase aloud.</p>
      <p className="mt-3 font-display text-3xl font-semibold text-cyan">{target}</p>
      {Speech && !note && (
        <button className={`${primary} mt-5`} onClick={listen} disabled={listening}>{listening ? 'Listening...' : 'Start microphone'}</button>
      )}
      {note && (
        <div className="mt-5">
          <p role="status" className="text-amber">{note}</p>
          <form onSubmit={submit} className="mt-3 flex flex-col gap-3 sm:flex-row">
            <label htmlFor="typed" className="sr-only">What you said</label>
            <input id="typed" className={field} value={typed} onChange={(e) => setTyped(e.target.value)} placeholder="Type the phrase as you said it" autoComplete="off" />
            <button className={primary} type="submit">Check</button>
          </form>
        </div>
      )}
      <div aria-live="polite">
        {said !== null && (
          <div className="mt-5 space-y-2 text-lg">
            <p><span className="font-semibold text-violet">{ratio >= 0.8 ? 'Clear.' : 'Close, try again.'}</span> {Math.round(ratio * tokenize(target).length)} of {tokenize(target).length} words matched. Matching is on the words only, not on how they sound.</p>
            <p><span className="text-silver">Target: </span><Marked text={target} ranges={ranges(target, ops, 'delete')} cls="hl-diff" /></p>
            <p><span className="text-silver">Heard: </span><Marked text={said} ranges={ranges(said, ops, 'insert')} cls="hl-diff" /></p>
            <p className="text-sm text-silver">Highlighted words were missed or extra.</p>
          </div>
        )}
      </div>
      <div className="mt-6 flex flex-wrap gap-3">
        {said !== null && ratio < 0.8 && <button className={ghost} onClick={() => { setSaid(null); setTyped('') }}>Try again</button>}
        {said !== null && <NextButton last={last} onNext={onNext} />}
      </div>
    </div>
  )
}

const PHRASES = ARTICULATION_PHRASES.map((phrase, i) => ({ id: `p${i}`, phrase }))

export const WordContextExercise = ({ onExit }: ExProps) => <Rounds title="Word in context" items={CONTEXT_SETS} Item={WordContext} onExit={onExit} />
export const NaturalExercise = ({ onExit }: ExProps) => <Rounds title="Natural or not" items={NATURAL_PAIRS} Item={Natural} onExit={onExit} />
export const ToneExercise = ({ onExit }: ExProps) => <Rounds title="Tone and wording" items={TONE_SETS} Item={Tone} onExit={onExit} />
export const ArticulationExercise = ({ onExit }: ExProps) => <Rounds title="Say it aloud" items={PHRASES} Item={Articulation} onExit={onExit} />
