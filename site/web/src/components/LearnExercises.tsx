import { useEffect, useRef, useState } from 'react'
import { record } from '../hooks'
import { roleInfo } from '../sim'
import type { Role } from '../sim'
import {
  BYPASSES, CANONICAL, CONCEPT_LABEL, DECOYS, PATHS, SCENARIOS, TRACE, VALID,
  diffRecords, downstream, flatten, gradeFreeText, nextPractice, scenarioFor, scoreOrder, validateRun,
} from '../learn'
import type { Concept, Grade, Profile, RunRecord, TraceId } from '../learn'

export const PRIMARY = 'btn inline-flex min-h-11 items-center justify-center rounded-full border border-cyan bg-cyan px-5 text-sm font-semibold text-obsidian hover:bg-frost disabled:hover:bg-cyan'
export const GHOST = 'btn inline-flex min-h-11 items-center justify-center rounded-full border border-seam px-5 text-sm font-semibold hover:border-silver'
const lead = 'measure text-silver'

const Item = ({ children }: { children: React.ReactNode }) => <li className="border-b border-seam py-4">{children}</li>
const Mark = ({ tone, children }: { tone: 'violet' | 'amber'; children: React.ReactNode }) => <mark className={`sweep sweep-${tone}`}>{children}</mark>

// ---- 01 Order the chain -------------------------------------------------------------------------------------

const START = ['worker', 'verifier', 'owner', 'planner', 'lead']
const roleName = (r: string) => (r === 'planner' ? 'Planner (when required)' : roleInfo[r as Role].name)

export function OrderEx() {
  const [order, setOrder] = useState(START)
  const [result, setResult] = useState<ReturnType<typeof scoreOrder> | null>(null)
  const [checked, setChecked] = useState('')
  const refocus = useRef<{ id: string; dir: 'up' | 'down' } | null>(null)

  // Reordering moves DOM nodes, so put focus back on the button the visitor just used.
  useEffect(() => {
    const f = refocus.current
    if (!f) return
    refocus.current = null
    const other = f.dir === 'up' ? 'down' : 'up'
    const el = [`mv-${f.id}-${f.dir}`, `mv-${f.id}-${other}`].map((i) => document.getElementById(i) as HTMLButtonElement | null).find((e) => e && !e.disabled)
    el?.focus()
  }, [order])

  const move = (i: number, d: -1 | 1) => {
    const next = [...order]
    ;[next[i], next[i + d]] = [next[i + d], next[i]]
    refocus.current = { id: order[i], dir: d < 0 ? 'up' : 'down' }
    setOrder(next)
  }
  const check = () => {
    const r = scoreOrder(order)
    setResult(r)
    if (checked !== order.join()) r.concepts.forEach((c) => record(c.concept, c.ok, 'order'))
    setChecked(order.join())
  }
  const failed = result?.concepts.filter((c) => !c.ok) ?? []

  return (
    <div>
      <h3 className="text-2xl font-bold">Order the chain</h3>
      <p className={`${lead} mt-2`}>Put the five parties in the order a task passes through them, from the Owner handing it over to the Verifier judging it. Use the Up and Down buttons.</p>
      <ol className="mt-6 max-w-2xl border-t border-seam">
        {order.map((r, i) => {
          const off = result && checked === order.join() && result.wrong.includes(r)
          return (
            <li key={r} className="flex items-center gap-3 border-b border-seam py-2">
              <span aria-hidden="true" className="w-6 font-mono text-silver">{i + 1}</span>
              <span className="flex-1">{roleName(r)}{off && <span className="ml-2 text-sm text-amber">Wrong slot</span>}</span>
              <button id={`mv-${r}-up`} type="button" disabled={i === 0} onClick={() => move(i, -1)} aria-label={`Move ${roleName(r)} up, now position ${i + 1} of 5`} className={`${GHOST} min-w-16`}>Up</button>
              <button id={`mv-${r}-down`} type="button" disabled={i === order.length - 1} onClick={() => move(i, 1)} aria-label={`Move ${roleName(r)} down, now position ${i + 1} of 5`} className={`${GHOST} min-w-16`}>Down</button>
            </li>
          )
        })}
      </ol>
      <div className="mt-6 flex flex-wrap items-center gap-3">
        <button type="button" onClick={check} className={PRIMARY}>Check order</button>
      </div>
      <div aria-live="polite" className="measure mt-6">
        {result && checked === order.join() && (result.ok
          ? <p className="text-violet">Correct. The Owner hands the task to the Lead, the Lead pins the criteria first, the Planner runs only when the size gate requires it, the Worker builds, and the Verifier judges last.</p>
          : <div>
              <p className="text-amber">Not yet: {result.wrong.length} slot{result.wrong.length === 1 ? ' is' : 's are'} wrong.</p>
              {failed.map((f) => <p key={f.concept} className="mt-2 text-silver"><span className="font-semibold text-amber">Missed: {CONCEPT_LABEL[f.concept]}.</span> {CANONICAL[f.concept]}</p>)}
            </div>)}
      </div>
    </div>
  )
}

// ---- 02 Be the Lead -----------------------------------------------------------------------------------------

export function LeadEx({ profile }: { profile: Profile }) {
  // The weakest concept's scenario goes first; the order then stays fixed while the profile changes underneath.
  const [list] = useState(() => { const f = scenarioFor(profile); return [f, ...SCENARIOS.filter((s) => s.id !== f.id)] })
  const [n, setN] = useState(0)
  const [text, setText] = useState('')
  const [sent, setSent] = useState('')
  const [grade, setGrade] = useState<Grade | null>(null)
  const sc = list[n % list.length]

  const submit = () => {
    const g = gradeFreeText(sc, text)
    setGrade(g)
    setSent(text)
    // Submitting the same text again shows the result again without adding a second attempt.
    if (g.status === 'graded' && text !== sent) {
      g.credited.forEach((c) => record(c.concept, true, 'lead'))
      g.missed.forEach((m) => record(m.concept, false, 'lead'))
    }
  }
  const next = () => { setN(n + 1); setText(''); setSent(''); setGrade(null) }

  return (
    <div>
      <h3 className="text-2xl font-bold">Be the Lead</h3>
      <p className={`${lead} mt-2`}>Answer in your own words. Your answer is matched by concept, not exact wording, and nothing leaves your browser.</p>
      <p className="mt-6 max-w-2xl text-xl font-semibold text-frost">{sc.prompt}</p>
      <label htmlFor="lead-answer" className="mt-6 block text-sm font-semibold text-silver">Your answer</label>
      <textarea id="lead-answer" rows={5} value={text} onChange={(e) => setText(e.target.value)} aria-describedby="lead-hint"
        className="mt-2 block w-full max-w-2xl rounded-md border border-seam bg-graphite/60 p-3 text-base text-frost placeholder:text-silver/70" />
      <p id="lead-hint" className="mt-2 text-sm text-silver">A sentence or two is enough. Say what must happen and why.</p>
      <div className="mt-4 flex flex-wrap items-center gap-3">
        <button type="button" onClick={submit} disabled={!text.trim()} className={PRIMARY}>Submit answer</button>
        <button type="button" onClick={next} className={`${GHOST}`}>Next scenario</button>
      </div>
      <div aria-live="polite" className="mt-6 max-w-3xl">
        {grade?.status === 'no_grade' && <p className="text-silver">Say a little more. I could not find a claim about how CouncilFlow works in that answer yet, so nothing was recorded.</p>}
        {grade?.status === 'graded' && (
          <ul className="border-t border-seam">
            {grade.credited.map((c) => (
              <Item key={c.concept}>
                <p className="font-semibold text-violet">Credited: {CONCEPT_LABEL[c.concept]}</p>
                <p className="mt-1"><Mark tone="violet">{c.sentence}</Mark></p>
              </Item>
            ))}
            {grade.missed.map((m) => (
              <Item key={m.concept}>
                <p className="font-semibold text-amber">Missed: {CONCEPT_LABEL[m.concept]} <span className="font-normal text-silver">({profile[m.concept].misses} recorded miss{profile[m.concept].misses === 1 ? '' : 'es'})</span></p>
                <p className="mt-1 text-silver">{m.quote ? <>You wrote: <q>{m.quote}</q></> : 'Nothing in your answer touched this concept yet.'}</p>
                <p className="mt-1">The docs say: {m.canonical}</p>
              </Item>
            ))}
          </ul>
        )}
      </div>
    </div>
  )
}

// ---- 03 Valid versus bypassed -------------------------------------------------------------------------------

function RunColumn({ title, rec, diff }: { title: string; rec: RunRecord; diff: Set<string> }) {
  const f = flatten(rec)
  return (
    <div>
      <h4 className="font-sans text-sm font-semibold text-silver">{title}</h4>
      <ul className="mt-2 border-t border-seam font-mono text-sm">
        {PATHS.filter((p) => p in f || diff.has(p)).map((p) => (
          <li key={p} className="flex justify-between gap-3 border-b border-seam py-1.5">
            <span className="text-silver">{p}</span>{' '}
            <span className="text-right break-all">{diff.has(p) ? <Mark tone="amber"><span className="sr-only">Differs: </span>{f[p] ?? '(absent)'}</Mark> : f[p]}</span>
          </li>
        ))}
      </ul>
    </div>
  )
}

export function CompareEx() {
  const [id, setId] = useState(BYPASSES[0].id)
  const b = BYPASSES.find((x) => x.id === id)!
  const bad = b.patch(VALID)
  const diff = diffRecords(VALID, bad)
  const set = new Set(diff.map((d) => d.path))

  return (
    <div>
      <h3 className="text-2xl font-bold">Valid run, bypassed run</h3>
      <p className={`${lead} mt-2`}>Pick a way to bypass the chain. The bypassed run is the valid one with one or two fields changed, and those fields are highlighted. This one is a demonstration, so nothing is recorded.</p>
      <div role="group" aria-label="Bypass" className="mt-6 flex flex-wrap gap-2">
        {BYPASSES.map((x) => (
          <button key={x.id} type="button" aria-pressed={x.id === id} onClick={() => setId(x.id)}
            className={`btn min-h-11 rounded-full border px-4 text-sm ${x.id === id ? 'border-cyan text-frost' : 'border-seam text-silver hover:border-silver hover:text-frost'}`}>{x.title}</button>
        ))}
      </div>
      <div key={id} className="mt-8 grid grid-cols-1 gap-8 md:grid-cols-2">
        <RunColumn title="Valid run" rec={VALID} diff={set} />
        <RunColumn title={`Bypassed: ${b.title}`} rec={bad} diff={set} />
      </div>
      <h4 className="mt-10 font-sans text-sm font-semibold text-silver">What breaks</h4>
      <ul className="mt-2 max-w-3xl border-t border-seam">
        {validateRun(bad).map((v) => (
          <Item key={v.paths.join()}>
            <p className="font-semibold text-amber">{CONCEPT_LABEL[v.concept]}</p>
            <p className="mt-1">{v.why}</p>
            <p className="mt-2 font-mono text-sm text-silver">{diff.filter((d) => v.paths.includes(d.path)).map((d) => `${d.path}: ${d.a} becomes ${d.b}`).join('; ')}</p>
          </Item>
        ))}
      </ul>
    </div>
  )
}

// ---- 04 Judge the verdict -----------------------------------------------------------------------------------

type Card = { id: string; title: string; record: RunRecord; valid: boolean; concepts: Concept[] }
const CARDS: Card[] = [
  { id: 'valid', title: 'A clean run', record: VALID, valid: true, concepts: ['pinning'] },
  ...DECOYS.map((d) => ({ id: d.id, title: d.title, record: d.record, valid: true, concepts: [d.concept] })),
  ...BYPASSES.map((b) => { const record = b.patch(VALID); return { id: b.id, title: b.title, record, valid: false, concepts: validateRun(record).map((v) => v.concept) } }),
]

export function JudgeEx({ profile }: { profile: Profile }) {
  // Start on a card that exercises the weakest concept, then step through the deck with a stride that visits every card.
  const [start] = useState(() => Math.max(0, CARDS.findIndex((c) => c.concepts.includes(nextPractice(profile).concept))))
  const [round, setRound] = useState(0)
  const [phase, setPhase] = useState<'view' | 'pick' | 'done'>('view')
  const [missed, setMissed] = useState(false)
  const [note, setNote] = useState('')
  const card = CARDS[(start + round * 5) % CARDS.length]
  const viol = validateRun(card.record)
  const offending = new Set(viol.flatMap((v) => v.paths))
  const f = flatten(card.record)
  const rec = (ok: boolean) => card.concepts.forEach((c) => record(c, ok, 'judge'))

  const accept = () => {
    rec(card.valid)
    setPhase('done')
    setNote(card.valid ? 'Correct: nothing here breaks a rule.' : 'That verdict should have been rejected.')
  }
  const reject = () => {
    if (card.valid) { rec(false); setPhase('done'); setNote('That verdict was valid: every rule holds, even though it may look unusual.'); return }
    setPhase('pick')
    setNote('Which field breaks a rule? Select it.')
  }
  const pick = (p: string) => {
    if (!offending.has(p)) { setMissed(true); setNote(`${p} is not the problem. Look at the other fields.`); return }
    rec(!missed)
    setPhase('done')
    setNote(missed ? 'Found it, after a wrong guess.' : 'Correct: that field breaks a rule.')
  }
  const next = () => { setRound(round + 1); setPhase('view'); setMissed(false); setNote('') }
  const pass = card.record.verdict.result === 'PASS'

  return (
    <div>
      <h3 className="text-2xl font-bold">Judge the verdict</h3>
      <p className={`${lead} mt-2`}>Each run record below ends in a Verifier verdict. Accept it if every rule holds, or reject it and point to the field that breaks one. Some records are valid and only look odd.</p>
      <p className="mt-6 font-mono text-sm text-silver">Record {round + 1}</p>
      <p className={`mt-1 text-2xl font-bold ${pass ? 'text-violet' : 'text-coral'}`}>Verdict: {card.record.verdict.result}</p>
      <ul key={card.id + round} className={`mt-4 grid grid-cols-1 gap-x-8 border-t border-seam font-mono text-sm md:grid-cols-2`}>
        {PATHS.filter((p) => p in f).map((p, i) => {
          const body = <><span className="text-silver">{p}</span>{' '}<span className="text-right break-all">{phase === 'done' && offending.has(p) ? <Mark tone="amber">{f[p]}</Mark> : f[p]}</span></>
          return (
            <li key={p} className="border-b border-seam">
              {phase === 'pick'
                ? <button type="button" autoFocus={i === 0} onClick={() => pick(p)} className="btn flex min-h-11 w-full items-center justify-between gap-3 text-left hover:text-cyan">{body}</button>
                : <div className="flex min-h-9 items-center justify-between gap-3 py-1">{body}</div>}
            </li>
          )
        })}
      </ul>
      <div className="mt-6 flex flex-wrap items-center gap-3">
        {phase === 'view' && <><button type="button" onClick={accept} className={PRIMARY}>Accept verdict</button><button type="button" onClick={reject} className={GHOST}>Reject verdict</button></>}
        {phase === 'done' && <button type="button" autoFocus onClick={next} className={PRIMARY}>Next record</button>}
      </div>
      <div aria-live="polite" className="measure mt-6">
        {note && <p className={phase === 'pick' ? 'text-silver' : 'text-frost'}>{note}</p>}
        {phase === 'done' && !card.valid && viol.map((v) => (
          <p key={v.paths.join()} className="mt-2 text-silver"><span className="font-semibold text-amber">{CONCEPT_LABEL[v.concept]}.</span> {v.why}</p>
        ))}
        {phase === 'done' && <p className="mt-2 text-sm text-silver">This record was: {card.title}.</p>}
      </div>
    </div>
  )
}

// ---- 05 Trace the tamper ------------------------------------------------------------------------------------

const POS: Record<TraceId, [number, number]> = { criteria: [50, 8], packet: [50, 32], check: [26, 62], mutation: [74, 62], verdict: [50, 90] }
const EDGES = TRACE.flatMap((n) => n.to.map((t) => [n.id, t] as const))
const nameOf = (id: TraceId) => TRACE.find((n) => n.id === id)!.label

export function TraceEx({ profile }: { profile: Profile }) {
  const [start] = useState(() => Math.max(0, TRACE.findIndex((n) => n.concept === nextPractice(profile).concept)))
  const [round, setRound] = useState(0)
  const [sel, setSel] = useState<TraceId[]>([])
  const [done, setDone] = useState<{ ok: boolean } | null>(null)
  const node = TRACE[(start + round) % TRACE.length]
  const truth = downstream(node.id)
  const lit = new Set<TraceId>([node.id, ...truth])
  // Depth along the edges sets the delay, so the change visibly travels from the tampered stage outward.
  const depth = (id: TraceId): number => (id === node.id || !lit.has(id) ? 0 : 1 + Math.min(...TRACE.filter((n) => n.to.includes(id) && lit.has(n.id)).map((n) => depth(n.id))))

  const toggle = (id: TraceId) => setSel(sel.includes(id) ? sel.filter((x) => x !== id) : [...sel, id])
  const check = () => {
    const ok = sel.length === truth.length && truth.every((t) => sel.includes(t))
    setDone({ ok })
    record(node.concept, ok, 'trace')
  }
  const next = () => { setRound(round + 1); setSel([]); setDone(null) }

  return (
    <div>
      <h3 className="text-2xl font-bold">Trace the tamper</h3>
      <p className={`${lead} mt-2`}>Each stage of a run is bound to the ones before it by hash. Alter one stage and every record bound to it stops matching.</p>
      <p className="mt-6 max-w-2xl text-xl font-semibold">Someone alters the {node.label.toLowerCase()}. Select every stage that stops matching, then check.{truth.length === 0 && ' If nothing else is affected, select nothing.'}</p>
      <div className="relative mx-auto mt-8 h-[28rem] max-w-md">
        <svg className="absolute inset-0 size-full" viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
          {EDGES.map(([a, b]) => <line key={a + b} x1={POS[a][0]} y1={POS[a][1]} x2={POS[b][0]} y2={POS[b][1]} stroke="var(--color-seam)" strokeWidth="1.5" vectorEffect="non-scaling-stroke" />)}
          {done && EDGES.filter(([a, b]) => lit.has(a) && lit.has(b)).map(([a, b]) => (
            <line key={`${a}${b}${round}`} className="trace-live" pathLength={1} style={{ '--d': `${depth(a) * 0.3}s` } as React.CSSProperties}
              x1={POS[a][0]} y1={POS[a][1]} x2={POS[b][0]} y2={POS[b][1]} stroke="var(--color-amber)" strokeWidth="2" vectorEffect="non-scaling-stroke" />
          ))}
        </svg>
        {TRACE.map((n) => {
          const tampered = n.id === node.id
          const on = done ? lit.has(n.id) : sel.includes(n.id)
          const hit = done && lit.has(n.id) && !tampered
          return (
            <button key={n.id + round} type="button" disabled={tampered || !!done} aria-pressed={tampered ? undefined : on} onClick={() => toggle(n.id)}
              style={{ left: `${POS[n.id][0]}%`, top: `${POS[n.id][1]}%`, '--d': `${depth(n.id) * 0.3}s` } as React.CSSProperties}
              className={`btn absolute w-[8.5rem] -translate-x-1/2 -translate-y-1/2 rounded-lg border bg-obsidian px-2 py-2 text-center text-sm disabled:opacity-100 ${tampered ? 'node-tamper border-cyan' : on ? 'border-amber' : 'border-seam hover:border-silver'} ${hit ? 'node-hit' : ''}`}>
              <span className="block font-semibold">{n.label}</span>
              <span className={`block text-xs ${tampered ? 'text-cyan' : on ? 'text-amber' : 'text-silver'}`}>{tampered ? 'tampered' : on ? 'no longer matches' : 'still matches'}</span>
            </button>
          )
        })}
      </div>
      <div className="mt-6 flex flex-wrap items-center gap-3">
        {!done && <button type="button" onClick={check} className={PRIMARY}>Check answer</button>}
        {done && <button type="button" autoFocus onClick={next} className={PRIMARY}>Next tamper</button>}
      </div>
      <div aria-live="polite" className="measure mt-6">
        {done && (
          <p className={done.ok ? 'text-violet' : 'text-amber'}>
            {done.ok ? 'Correct. ' : `Not quite. You marked ${sel.length ? sel.map((t) => nameOf(t).toLowerCase()).join(', ') : 'nothing'}. `}
            {truth.length ? `Altering the ${node.label.toLowerCase()} breaks ${truth.map((t) => nameOf(t).toLowerCase()).join(', ')}.` : 'Nothing is bound to the verdict, so no other stage stops matching.'}
            {!done.ok && <> <span className="text-silver">{CONCEPT_LABEL[node.concept]}: {CANONICAL[node.concept]}</span></>}
          </p>
        )}
      </div>
      <ul className="mt-8 max-w-3xl border-t border-seam text-sm">
        {TRACE.map((n) => <li key={n.id} className="border-b border-seam py-2"><span className="font-semibold">{n.label}.</span> <span className="text-silver">{n.note}</span></li>)}
      </ul>
    </div>
  )
}
