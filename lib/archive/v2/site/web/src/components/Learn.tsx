import { useEffect, useRef, useState } from 'react'
import { useProfile, useReducedMotion } from '../hooks'
import { CONCEPTS, CONCEPT_LABEL, nextPractice } from '../learn'
import type { ExerciseId, Profile } from '../learn'
import { CompareEx, JudgeEx, LeadEx, OrderEx, PRIMARY, TraceEx } from './LearnExercises'

const EXERCISES: { id: ExerciseId; n: string; name: string }[] = [
  { id: 'order', n: '01', name: 'Order' },
  { id: 'lead', n: '02', name: 'Lead' },
  { id: 'compare', n: '03', name: 'Compare' },
  { id: 'judge', n: '04', name: 'Judge' },
  { id: 'trace', n: '05', name: 'Trace' },
]

const WORD = { new: 'text-silver', shaky: 'text-amber', steady: 'text-violet' } as const

function Progress({ profile }: { profile: Profile }) {
  // Bars start empty and fill on the first frame, so they animate in when the section first renders.
  const [on, setOn] = useState(false)
  useEffect(() => { const id = requestAnimationFrame(() => setOn(true)); return () => cancelAnimationFrame(id) }, [])
  return (
    <ul className="mt-4 border-t border-seam">
      {CONCEPTS.map((c) => {
        const p = profile[c]
        const detail = p.state === 'new' ? `new, ${p.samples} of 3 attempts` : p.state === 'shaky' ? `shaky, ${p.misses} missed of ${p.samples}` : `steady, ${p.samples} attempts`
        return (
          <li key={c} className="grid grid-cols-1 gap-x-6 gap-y-2 border-b border-seam py-3 md:grid-cols-[15rem_1fr_13rem] md:items-center">
            <span className="font-semibold">{CONCEPT_LABEL[c]}</span>
            <div aria-hidden="true" className="u-bar" style={{ '--u': on && p.state !== 'new' ? p.understanding : 0, '--fill': p.state === 'shaky' ? 'var(--color-amber)' : undefined } as React.CSSProperties}><i /></div>
            <span className={`font-mono text-sm md:text-right ${WORD[p.state]}`}>{detail}</span>
          </li>
        )
      })}
    </ul>
  )
}

export function Practice() {
  const profile = useProfile()
  const reduced = useReducedMotion()
  const [active, setActive] = useState<ExerciseId>('order')
  const [jump, setJump] = useState(0)
  const bench = useRef<HTMLDivElement>(null)
  const next = nextPractice(profile)
  const target = EXERCISES.find((e) => e.id === next.exercise)!

  // "Practice this next" switches exercise, then brings the new one into view and moves focus into it.
  useEffect(() => {
    if (!jump) return
    bench.current?.scrollIntoView({ behavior: reduced ? 'auto' : 'smooth', block: 'start' })
    bench.current?.focus({ preventScroll: true })
  }, [jump, reduced])

  return (
    <section id="practice" aria-labelledby="practice-h" className="border-t border-seam/60 py-20 md:py-28">
      <div className="mx-auto max-w-7xl px-5 md:px-10">
        <h2 id="practice-h" className="text-4xl font-bold md:text-6xl">Practice the chain of custody</h2>
        <p className="measure mt-4 text-silver">Reading about the rules is one thing. Here you apply them: order the roles, answer as the Lead, spot the bypass, judge a verdict and trace a tampered record. Everything runs in your browser, and your attempts stay in this browser only.</p>

        <div className="mt-12">
          <h3 className="font-sans text-sm font-semibold text-silver">Your progress</h3>
          <Progress profile={profile} />
          <div aria-live="polite" className="mt-6 flex flex-wrap items-center gap-x-6 gap-y-3">
            <p className="text-lg">{next.reason}</p>
            <button type="button" className={PRIMARY} onClick={() => { setActive(next.exercise); setJump((j) => j + 1) }}>Practice this next: {target.n} {target.name}</button>
          </div>
        </div>

        <div role="group" aria-label="Exercises" className="mt-14 flex flex-wrap gap-x-2 border-b border-seam">
          {EXERCISES.map((e) => (
            <button key={e.id} type="button" aria-pressed={e.id === active} onClick={() => setActive(e.id)}
              className={`btn -mb-px min-h-11 border-b-2 px-3 text-sm font-semibold ${e.id === active ? 'border-cyan text-frost' : 'border-transparent text-silver hover:text-frost'}`}>
              <span className="mr-2 font-mono text-cyan">{e.n}</span>{e.name}
            </button>
          ))}
        </div>

        <div key={active} ref={bench} tabIndex={-1} className="exercise-in mt-8 scroll-mt-24">
          {active === 'order' && <OrderEx />}
          {active === 'lead' && <LeadEx profile={profile} />}
          {active === 'compare' && <CompareEx />}
          {active === 'judge' && <JudgeEx profile={profile} />}
          {active === 'trace' && <TraceEx profile={profile} />}
        </div>
      </div>
    </section>
  )
}
