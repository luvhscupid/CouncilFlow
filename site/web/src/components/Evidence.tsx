// Recorded evidence, imported verbatim from the repository at build time; nothing here is typed by hand.
import runsRaw from '../../../../reports/councilflow-2x-mission/live-run-2/run/runs.jsonl?raw'
import baseline from '../../../../reports/councilflow-2x-mission/live-run-2/run/slugify/baseline.json'
import verdict1 from '../../../../reports/councilflow-2x-mission/live-run-2/run/slugify/verdict-a1.json'
import { blob } from '../content'

type Ev = { event: string; ts: number; role?: string; attempt?: number; model?: string; effort?: string; seconds?: number; tokens?: number; verdict?: string; outcome?: string }
const events: Ev[] = runsRaw.split('\n').filter((l) => l.trim()).map((l) => JSON.parse(l))
const t0 = events[0].ts
const SRC = 'reports/councilflow-2x-mission/README.md'

function label(e: Ev) {
  if (e.event === 'start') return 'Criteria pinned'
  if (e.event === 'dispatch') return `${e.role === 'worker' ? 'Worker' : 'Verifier'} dispatched, attempt ${e.attempt}`
  if (e.event === 'verdict') return `Verdict ${e.verdict}, attempt ${e.attempt}`
  if (e.event === 'end') return `Run ended ${e.outcome}`
  return e.event
}

export default function Evidence() {
  const fix = verdict1.corrections[0]
  return (
    <div className="mt-20 grid grid-cols-1 gap-10 border-t border-violet/30 pt-12 lg:grid-cols-[1fr_1.2fr]">
      <div>
        <p className="flex items-center gap-2 text-sm text-violet"><span aria-hidden="true" className="size-2 rounded-full bg-violet" /> Recorded run, not a simulation</p>
        <h3 className="mt-3 text-3xl font-bold md:text-4xl">The real thing: slugify, verified on attempt 2</h3>
        <p className="measure mt-4 text-silver">
          A real <code className="font-mono text-frost">/councilflow:flow</code> session in a disposable repository on Claude Code 2.1.332, 2026-12-01.
          The owner staged an incomplete first attempt. The command check and the Verifier both caught it, a fresh Worker fixed it, and the run ended verified only after every gate passed.
          The data below is read from the sanitized run files in the repository.
        </p>
        <h4 className="mt-8 font-sans text-sm font-semibold text-silver">Pinned criteria</h4>
        <ul className="mt-3 space-y-3">
          {baseline.criteria.map((c) => (
            <li key={c.id} className="border-l-2 border-seam pl-4">
              <span className="font-semibold">{c.id}</span> <span className="text-silver">{c.text}</span>
            </li>
          ))}
        </ul>
        <p className="mt-4 break-all font-mono text-xs text-silver">sha256 {baseline.criteria_sha256}</p>
        <a className="mt-6 inline-flex min-h-11 items-center text-cyan underline decoration-cyan/40 underline-offset-4 hover:decoration-cyan" href={blob(SRC)}>Read the full mission report on GitHub</a>
      </div>

      <div>
        <h4 className="font-sans text-sm font-semibold text-silver">Event log (runs.jsonl)</h4>
        <ol className="relative mt-4 space-y-4 border-l border-seam pl-6">
          {events.map((e, k) => (
            <li key={k} className="relative">
              <span aria-hidden="true" className={`absolute top-2 -left-[29px] size-2.5 rounded-full ${e.verdict === 'FAIL' ? 'bg-coral' : e.verdict === 'PASS' || e.outcome === 'verified' ? 'bg-violet' : 'bg-cyan'}`} />
              <p className="flex flex-wrap items-baseline gap-x-3">
                <span className="font-mono text-xs text-silver">+{(e.ts - t0).toFixed(0)}s</span>
                <span className={e.verdict === 'FAIL' ? 'text-coral' : ''}>{label(e)}</span>
              </p>
              {e.event === 'dispatch' && <p className="text-sm text-silver">{e.model} / {e.effort}, {e.seconds}s, {e.tokens?.toLocaleString('en')} tokens as logged by the Lead</p>}
              {e.verdict === 'FAIL' && <p className="mt-1 text-sm text-silver">Correction for {fix.criterion} at <code className="font-mono">{fix.location}</code>: {fix.fix.split('. ')[0]}.</p>}
            </li>
          ))}
        </ol>
        <p className="mt-6 text-sm text-silver">One run, recorded once. These are not benchmarks and say nothing about cost or speed in general.</p>
      </div>
    </div>
  )
}
