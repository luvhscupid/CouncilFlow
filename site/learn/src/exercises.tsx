import { useRef, useState } from 'react'
import type { ComponentType, FormEvent, ReactNode } from 'react'
import gsap from 'gsap'
import { useGSAP } from '@gsap/react'
import type { BuilderItem, Intent, Tag } from './content.ts'
import { BUILDER_ITEMS, INTENTS } from './content.ts'
import { checkAnswer, normalize } from './engine.ts'
import type { GrammarError } from './engine.ts'
import { record, useReducedMotion } from './hooks.ts'

gsap.registerPlugin(useGSAP)

export type ExProps = { onExit: () => void }
export type ItemProps<T> = { item: T; last: boolean; onNext: () => void }

const btn = 'inline-flex min-h-11 items-center justify-center rounded-lg px-5 font-semibold transition-colors'
export const primary = `${btn} bg-cyan text-obsidian hover:bg-frost disabled:bg-seam disabled:text-silver`
export const ghost = `${btn} border border-silver/50 text-frost hover:border-frost`
export const field = 'min-h-11 w-full rounded-lg border border-silver/60 bg-graphite px-4 text-frost'
export const choice = 'min-h-11 w-full rounded-lg border border-silver/50 bg-graphite px-4 py-2 text-left text-frost transition-colors hover:border-frost disabled:cursor-default'

// Wraps ranges of `text` in <mark>. Ranges must not overlap.
export function Marked({ text, ranges, cls }: { text: string; ranges: [number, number][]; cls: string }) {
  const out: ReactNode[] = []
  let pos = 0
  for (const [s, e] of [...ranges].sort((a, b) => a[0] - b[0])) {
    out.push(text.slice(pos, s), <mark key={s} className={cls}>{text.slice(s, e)}</mark>)
    pos = e
  }
  out.push(text.slice(pos))
  return <>{out}</>
}

// One session of up to three items with a progress indicator. Items are logged by the item component itself.
export function Rounds<T extends { id: string }>({ title, items, Item, onExit }: { title: string; items: T[]; Item: ComponentType<ItemProps<T>> } & ExProps) {
  const [run] = useState(() => {
    const o = Math.floor(Math.random() * items.length)
    return Array.from({ length: Math.min(3, items.length) }, (_, i) => items[(o + i) % items.length])
  })
  const [i, setI] = useState(0)
  const last = i === run.length - 1
  return (
    <section aria-labelledby="ex-title" className="mx-auto w-full max-w-2xl px-5 pt-8 pb-16">
      <div className="flex items-center justify-between gap-4">
        <h2 id="ex-title" tabIndex={-1} className="text-3xl font-bold">{title}</h2>
        <button className={ghost} onClick={onExit}>Back to home</button>
      </div>
      <div className="mt-5" role="progressbar" aria-label="Progress" aria-valuemin={1} aria-valuemax={run.length} aria-valuenow={i + 1} aria-valuetext={`Step ${i + 1} of ${run.length}`}>
        <div className="h-1.5 overflow-hidden rounded-full bg-seam">
          <div className="h-full origin-left bg-cyan transition-transform duration-500" style={{ transform: `scaleX(${(i + 1) / run.length})` }} />
        </div>
        <p className="mt-2 text-sm text-silver">Step {i + 1} of {run.length}</p>
      </div>
      <div className="mt-8">
        <Item key={run[i].id} item={run[i]} last={last} onNext={() => (last ? onExit() : setI(i + 1))} />
      </div>
    </section>
  )
}

export function NextButton({ last, onNext }: { last: boolean; onNext: () => void }) {
  return <button className={`${primary} mt-6`} onClick={onNext}>{last ? 'Continue' : 'Next'}</button>
}

// Logs the first result of an item only, so retries do not inflate the log.
export function useLogOnce() {
  const done = useRef(false)
  return (tag: Tag, ok: boolean) => {
    if (!done.current) {
      done.current = true
      record(tag, ok)
    }
  }
}

const label = (e: GrammarError) => `${e.tag}: "${e.wrong}" -> "${e.fix || 'remove'}"`

// Holds the wrong word for about 400 ms, then one timeline fades it out and slides the fix in.
// Reduced motion renders the static highlight and text label only.
function FixMark({ e }: { e: GrammarError }) {
  const reduced = useReducedMotion()
  const root = useRef<HTMLSpanElement>(null)
  useGSAP(() => {
    gsap.matchMedia().add('(prefers-reduced-motion: no-preference)', () => {
      if (!root.current?.querySelector('[data-fix]')) return
      gsap.timeline({ delay: 0.4 })
        .to('[data-wrong]', { opacity: 0, y: -8, duration: 0.3 })
        .fromTo('[data-fix]', { opacity: 0, y: 10 }, { opacity: 1, y: 0, duration: 0.4 }, '-=0.05')
    })
  }, { scope: root })
  return (
    <span ref={root}>
      <mark className="hl-error inline-grid">
        <span data-wrong className="[grid-area:1/1]">{e.wrong}</span>
        {!reduced && <span data-fix aria-hidden="true" className="[grid-area:1/1] opacity-0">{e.fix || '\u00a0'}</span>}
      </mark>
      <span className="ml-2 font-mono text-sm text-coral">{label(e)}</span>
    </span>
  )
}

function Conversation({ item, last, onNext }: ItemProps<Intent>) {
  const [text, setText] = useState('')
  const [shown, setShown] = useState<{ text: string; errors: GrammarError[]; corrected: string; verdict: string } | null>(null)
  const [tries, setTries] = useState(0)
  const [done, setDone] = useState(false)
  const [round, setRound] = useState(0)

  function submit(ev: FormEvent) {
    ev.preventDefault()
    if (!text.trim()) return
    const r = checkAnswer(item, text)
    setTries(tries + 1)
    setRound(round + 1)
    setShown({ text, ...r })
    if (r.verdict === 'correct') {
      record(item.tag, true)
      setDone(true)
    } else if (r.verdict === 'error' && tries === 0) {
      for (const tag of new Set(r.errors.map((x) => x.tag))) record(tag, false)
    }
  }

  const first = shown?.errors[0]
  return (
    <div>
      <p className="text-xl text-frost">{item.prompt}</p>
      <form onSubmit={submit} className="mt-5 flex flex-col gap-3 sm:flex-row">
        <label htmlFor="answer" className="sr-only">Your answer</label>
        <input id="answer" className={field} value={text} onChange={(e) => setText(e.target.value)} placeholder="Type your answer in English" autoComplete="off" disabled={done} />
        <button className={primary} type="submit" disabled={done}>Check</button>
      </form>
      <div aria-live="polite" className="mt-6 space-y-3">
        {shown?.verdict === 'correct' && <p className="text-lg"><span className="font-semibold text-violet">Correct.</span> "{shown.text}" says what was asked, with no errors found.</p>}
        {shown?.verdict === 'off-intent' && (
          <p className="text-lg">That does not answer the prompt yet, and no grammar error was found, so nothing was recorded. Try again.
            {tries >= 2 && <span className="block text-silver">Example: {item.accepts[0]}</span>}</p>
        )}
        {shown?.verdict === 'error' && first && (
          <>
            <p className="text-lg" key={round}>
              {shown.text.slice(0, first.start)}<FixMark e={first} />{shown.text.slice(first.end)}
            </p>
            {shown.errors.length > 1 && <ul className="font-mono text-sm text-coral">{shown.errors.slice(1).map((e) => <li key={e.start}>{label(e)}</li>)}</ul>}
            <p className="text-silver">Corrected: <span className="text-frost">{shown.corrected}</span></p>
            {!done && (
              <div className="flex flex-wrap items-center gap-3">
                <button className={ghost} onClick={() => { setText(shown.corrected); setDone(true) }}>Use the correction</button>
                <span className="text-sm text-silver">or retype your answer above and check again.</span>
              </div>
            )}
          </>
        )}
      </div>
      {done && <NextButton last={last} onNext={onNext} />}
    </div>
  )
}

function Builder({ item, last, onNext }: ItemProps<BuilderItem>) {
  const [placed, setPlaced] = useState<number[]>([])
  const [ok, setOk] = useState<boolean | null>(null)
  const logOnce = useLogOnce()
  const add = (i: number) => ok === null && !placed.includes(i) && setPlaced([...placed, i])
  const check = () => {
    const good = item.accepted.some((a) => normalize(a) === normalize(placed.map((i) => item.bank[i]).join(' ')))
    setOk(good)
    logOnce('word-order', good)
  }
  return (
    <div>
      <p className="text-xl">{item.prompt}</p>
      <div
        role="group" aria-label="Your sentence"
        onDragOver={(e) => e.preventDefault()}
        onDrop={(e) => { e.preventDefault(); add(Number(e.dataTransfer.getData('text/plain'))) }}
        className="mt-5 flex min-h-16 flex-wrap items-center gap-2 rounded-lg border border-dashed border-silver/60 bg-graphite p-3"
      >
        {placed.length === 0 && <span className="text-silver">Tap or drag words here to build the sentence.</span>}
        {placed.map((i) => (
          <button key={i} className={`${ghost} bg-obsidian`} disabled={ok === true} onClick={() => setPlaced(placed.filter((p) => p !== i))} aria-label={`${item.bank[i]}, remove from sentence`}>{item.bank[i]}</button>
        ))}
      </div>
      <div role="group" aria-label="Word bank" className="mt-4 flex flex-wrap gap-2">
        {item.bank.map((w, i) => !placed.includes(i) && (
          <button key={i} className={ghost} draggable onDragStart={(e) => e.dataTransfer.setData('text/plain', String(i))} onClick={() => add(i)}>{w}</button>
        ))}
      </div>
      <div className="mt-5 flex flex-wrap gap-3">
        <button className={primary} disabled={placed.length !== item.bank.length || ok === true} onClick={check}>Check</button>
        <button className={ghost} disabled={ok === true} onClick={() => { setPlaced([]); setOk(null) }}>Clear</button>
      </div>
      <div aria-live="polite" className="mt-5">
        {ok === true && <p className="text-lg"><span className="font-semibold text-violet">Correct.</span> {item.accepted[0]}.</p>}
        {ok === false && <p className="text-lg">Not quite. That word order is not one of the accepted ones. Clear it and try again, for example: <span className="text-frost">{item.accepted[0]}.</span></p>}
      </div>
      {ok === true && <NextButton last={last} onNext={onNext} />}
      {ok === false && <button className={`${ghost} mt-4`} onClick={onNext}>{last ? 'Continue' : 'Skip to next'}</button>}
    </div>
  )
}

export const ConversationExercise = ({ onExit }: ExProps) => <Rounds title="Conversation" items={INTENTS} Item={Conversation} onExit={onExit} />
export const BuilderExercise = ({ onExit }: ExProps) => <Rounds title="Sentence builder" items={BUILDER_ITEMS} Item={Builder} onExit={onExit} />
