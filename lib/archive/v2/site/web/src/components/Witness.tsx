import { useEffect, useState } from 'react'
import { scenarios, roleInfo, type Role, type Step } from '../sim'
import Evidence from './Evidence'

const POS: Record<Role, [number, number]> = {
  owner: [12, 50], lead: [38, 50], planner: [66, 15], worker: [88, 50], verifier: [66, 85],
}
const LINKS: [Role, Role][] = [['owner', 'lead'], ['lead', 'planner'], ['lead', 'worker'], ['lead', 'verifier'], ['owner', 'worker']]
const toneText = { pass: 'text-cyan', fail: 'text-coral', neutral: 'text-frost' }

export default function Witness() {
  const [sid, setSid] = useState(scenarios[1].id)
  const [i, setI] = useState(0)
  const [playing, setPlaying] = useState(false)
  const [role, setRole] = useState<Role | null>(null)
  const sc = scenarios.find((s) => s.id === sid)!
  const step = sc.steps[i]
  const last = i === sc.steps.length - 1

  useEffect(() => {
    if (!playing) return
    if (last) { setPlaying(false); return }
    const t = setTimeout(() => setI((n) => n + 1), 2400)
    return () => clearTimeout(t)
  }, [playing, i, last])

  const pick = (id: string) => { setSid(id); setI(0); setPlaying(false); setRole(null) }
  const go = (n: number) => { setI(n); setPlaying(false) }
  const files = sc.steps.slice(0, i + 1).filter((s) => s.file)
  const solo = sid === 'solo'
  const at = POS[step.to]

  return (
    <section id="witness" aria-labelledby="witness-h" className="relative border-t border-seam/60 py-20 md:py-28">
      <div className="mx-auto max-w-7xl px-5 md:px-10">
        <div className="grid grid-cols-1 gap-6 md:grid-cols-[1fr_auto] md:items-end">
          <div>
            <h2 id="witness-h" className="text-4xl font-bold md:text-6xl">Watch a task move through the council</h2>
            <p className="measure mt-4 text-silver">Step through a run, click any role to see what it may and may not do, and compare it with one agent doing everything alone.</p>
          </div>
          <p className="flex items-center gap-2 rounded-full border border-amber/40 px-4 py-2 text-sm text-amber" role="note">
            <span aria-hidden="true" className="size-2 rounded-full bg-amber" /> Simulation, scripted from the 2.x contract. Not a live run.
          </p>
        </div>

        <div role="group" aria-label="Scenario" className="mt-10 flex flex-wrap gap-2">
          {scenarios.map((s) => (
            <button key={s.id} aria-pressed={s.id === sid} onClick={() => pick(s.id)}
              className={`min-h-11 rounded-full border px-4 text-sm transition-colors ${s.id === sid ? 'border-cyan bg-cyan/10 text-frost' : 'border-seam text-silver hover:border-silver hover:text-frost'}`}>
              {s.label}
            </button>
          ))}
        </div>
        <p className="measure mt-3 text-sm text-silver">{sc.blurb}</p>

        <div className="mt-8 grid grid-cols-1 gap-6 lg:grid-cols-[1.35fr_1fr]">
          {/* Stage */}
          <div className="relative aspect-square overflow-hidden rounded-2xl border border-seam bg-graphite/60 sm:aspect-[16/10]">
            <div className="blueprint absolute inset-0 opacity-60" aria-hidden="true" />
            <svg className="absolute inset-0 size-full" viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
              {LINKS.map(([a, b]) => {
                const live = (step.from === a && step.to === b) || (step.from === b && step.to === a)
                const dim = solo ? !(a === 'owner' && b === 'worker') : a === 'owner' && b === 'worker'
                return <line key={a + b} x1={POS[a][0]} y1={POS[a][1]} x2={POS[b][0]} y2={POS[b][1]} vectorEffect="non-scaling-stroke"
                  stroke={live ? 'var(--color-cyan)' : 'var(--color-seam)'} strokeWidth={live ? 2 : 1} strokeDasharray={dim ? '3 5' : undefined} opacity={dim && !live ? 0.4 : 1} />
              })}
            </svg>
            {(Object.keys(POS) as Role[]).map((r) => {
              const inactive = solo ? r !== 'owner' && r !== 'worker' : false
              const active = step.from === r || step.to === r
              const verdict = step.from === 'verifier' && r === 'verifier' ? step.tone : undefined
              return (
                <button key={r} onClick={() => setRole(r)} aria-pressed={role === r}
                  aria-label={`${roleInfo[r].name}: show role details`}
                  style={{ left: `${POS[r][0]}%`, top: `${POS[r][1]}%` }}
                  className={`absolute grid -translate-1/2 place-items-center gap-1 rounded-xl p-2 transition-opacity ${inactive ? 'opacity-30' : ''}`}>
                  <span className={`grid size-12 place-items-center rounded-full border-2 bg-obsidian font-display text-lg font-bold transition-[border-color,box-shadow] md:size-16 md:text-xl
                    ${verdict === 'fail' ? 'border-coral shadow-[0_0_24px_-4px_var(--color-coral)]' : verdict === 'pass' ? 'border-violet shadow-[0_0_24px_-4px_var(--color-violet)]' : active ? 'border-cyan shadow-[0_0_24px_-6px_var(--color-cyan)]' : role === r ? 'border-silver' : 'border-seam'}`}>
                    {roleInfo[r].name[0]}
                  </span>
                  <span className="text-xs text-silver md:text-sm">{r === 'owner' ? 'You' : roleInfo[r].name}</span>
                </button>
              )
            })}
            {/* The packet: travels to the receiving role on each step. */}
            <span aria-hidden="true" style={{ left: `${at[0]}%`, top: `${at[1]}%` }}
              className={`pointer-events-none absolute size-4 -translate-1/2 -mt-9 rounded-sm rotate-45 transition-[left,top] duration-700 ease-[cubic-bezier(.6,0,.2,1)] md:-mt-11 ${step.tone === 'fail' ? 'bg-coral' : step.tone === 'pass' ? 'bg-violet' : 'bg-cyan'}`} />
            {step.attempt && (
              <span className="absolute top-3 left-3 rounded-md border border-seam bg-obsidian/80 px-2 py-1 font-mono text-xs text-silver">attempt {step.attempt} of max 3</span>
            )}
          </div>

          {/* Inspector */}
          <div className="flex flex-col rounded-2xl border border-seam bg-graphite/40 p-5 md:p-6">
            <div className="flex flex-wrap items-center gap-2">
              <button onClick={() => (last ? (setI(0), setPlaying(true)) : setPlaying((p) => !p))}
                className="min-h-11 rounded-full bg-cyan px-5 font-semibold text-obsidian hover:bg-frost">
                {playing ? 'Pause' : last ? 'Replay' : i === 0 ? 'Play run' : 'Resume'}
              </button>
              <button onClick={() => go(Math.max(0, i - 1))} disabled={i === 0} className="min-h-11 rounded-full border border-seam px-4 text-silver hover:text-frost disabled:opacity-40">Back</button>
              <button onClick={() => go(Math.min(sc.steps.length - 1, i + 1))} disabled={last} className="min-h-11 rounded-full border border-seam px-4 text-silver hover:text-frost disabled:opacity-40">Next step</button>
              <span className="ml-auto text-sm text-silver" aria-live="polite">Step {i + 1} of {sc.steps.length}</span>
            </div>

            <div className="mt-6 min-h-44" aria-live="polite">
              {role ? (
                <RoleCard r={role} onClose={() => setRole(null)} />
              ) : (
                <StepCard step={step} />
              )}
            </div>

            <div className="mt-6 border-t border-seam pt-4">
              <h3 className="font-sans text-sm font-semibold text-silver">{solo ? 'Files the run leaves behind' : 'Run directory so far'}</h3>
              {files.length ? (
                <ul className="mt-2 flex flex-wrap gap-1.5">
                  {files.map((s, k) => <li key={k} className={`rounded-md border px-2 py-0.5 font-mono text-xs ${s.tone === 'fail' ? 'border-coral/50 text-coral' : 'border-seam text-silver'}`}>{s.file}</li>)}
                </ul>
              ) : <p className="mt-2 text-sm text-silver">{solo ? 'None. Nothing records what was promised or checked.' : 'Nothing written yet.'}</p>}
            </div>
            {last && (
              <p className={`mt-4 font-display text-2xl font-bold ${sc.outcome === 'verified' ? 'text-violet' : sc.outcome === 'escalated' ? 'text-coral' : 'text-silver'}`}>
                {sc.outcome === 'verified' ? 'Run ended verified.' : sc.outcome === 'escalated' ? 'Run ended escalated.' : 'Reported done. Checked by no one else.'}
              </p>
            )}
          </div>
        </div>

        <ol aria-label="Steps in this scenario" className="mt-6 flex gap-1 overflow-x-auto pb-2">
          {sc.steps.map((s, k) => (
            <li key={k} className="shrink-0">
              <button onClick={() => go(k)} aria-current={k === i ? 'step' : undefined} aria-label={`Step ${k + 1}: ${s.title}`}
                className={`h-11 w-9 rounded-md border text-xs transition-colors ${k === i ? 'border-cyan bg-cyan/15 text-frost' : k < i ? 'border-seam bg-seam/40 text-silver' : 'border-seam text-silver/60'} ${s.tone === 'fail' ? 'border-b-coral border-b-2' : s.tone === 'pass' ? 'border-b-violet border-b-2' : ''}`}>
                {k + 1}
              </button>
            </li>
          ))}
        </ol>

        <Evidence />
      </div>
    </section>
  )
}

function StepCard({ step }: { step: Step }) {
  return (
    <>
      <p className="text-sm text-silver">{roleInfo[step.from].name}{step.from !== step.to && <> to {roleInfo[step.to].name}</>}</p>
      <h3 className={`mt-1 text-2xl font-bold md:text-3xl ${toneText[step.tone ?? 'neutral']}`}>{step.title}</h3>
      <p className="mt-3 text-silver">{step.detail}</p>
      {step.file && <p className="mt-3 text-sm text-silver">Writes <code className="font-mono text-frost">{step.file}</code></p>}
    </>
  )
}

function RoleCard({ r, onClose }: { r: Role; onClose: () => void }) {
  const info = roleInfo[r]
  return (
    <>
      <div className="flex items-start justify-between gap-4">
        <h3 className="text-2xl font-bold md:text-3xl">{info.name}</h3>
        <button onClick={onClose} className="min-h-11 rounded-full border border-seam px-4 text-sm text-silver hover:text-frost">Back to the run</button>
      </div>
      <dl className="mt-3 space-y-3">
        <div><dt className="text-sm font-semibold text-cyan">Does</dt><dd className="text-silver">{info.does}</dd></div>
        <div><dt className="text-sm font-semibold text-coral">Never</dt><dd className="text-silver">{info.never}</dd></div>
      </dl>
    </>
  )
}
