import type { CSSProperties } from 'react'
import { AREAS, AREA_LABEL, EXERCISES, EXERCISE_NAME } from './content.ts'
import type { ExerciseId } from './content.ts'
import { nextPractice, statusOf } from './profile.ts'
import type { Profile } from './profile.ts'
import { ghost, primary } from './exercises.tsx'

// Where each area's node sits on wide screens. On narrow screens they stack and alternate sides.
const SPOTS: Record<string, [string, string]> = {
  grammar: ['2%', '4%'], vocabulary: ['36%', '0%'], construction: ['68%', '8%'],
  expression: ['12%', '58%'], articulation: ['44%', '50%'], confidence: ['72%', '62%'],
}

export default function Home({ profile, onStart }: { profile: Profile; onStart: (e: ExerciseId) => void }) {
  const rec = nextPractice(profile)
  return (
    <main className="relative mx-auto flex min-h-svh max-w-6xl flex-col px-5 pt-8 pb-14 md:px-10">
      <header className="flex items-baseline justify-between gap-4">
        <p className="font-display text-xl font-bold">Fluent</p>
        <p className="text-sm text-silver">Your practice stays on this device.</p>
      </header>
      <h1 tabIndex={-1} className="mt-10 max-w-3xl text-[clamp(2.2rem,5vw,3.75rem)] leading-[0.98] font-extrabold tracking-[-0.04em]">Practice the patterns you actually miss.</h1>
      <p aria-live="polite" className="mt-4 max-w-xl text-xl text-silver">{rec.reason}</p>

      <div className="relative mt-8 lg:h-[19rem]">
        <div aria-hidden="true" className="orbit pointer-events-none absolute inset-0 hidden lg:block">
          <svg viewBox="0 0 800 420" className="size-full" preserveAspectRatio="none" fill="none">
            <ellipse cx="400" cy="210" rx="360" ry="170" className="stroke-seam" strokeWidth="1" />
            <ellipse cx="400" cy="210" rx="230" ry="100" className="stroke-seam" strokeWidth="1" />
          </svg>
        </div>
        <ol className="relative flex flex-col gap-6 lg:h-full">
          {AREAS.map((a, i) => {
            const p = profile[a]
            const status = statusOf(p)
            const strong = 0.35 + 0.65 * p.weakness
            return (
              <li
                key={a}
                style={{ '--x': SPOTS[a][0], '--y': SPOTS[a][1] } as CSSProperties}
                className="flex items-center gap-4 even:ml-auto lg:absolute lg:top-(--y) lg:left-(--x) lg:even:ml-0"
              >
                <span
                  aria-hidden="true"
                  className={`drift size-14 shrink-0 rounded-full ${a === rec.area ? 'pulse-glow' : ''}`}
                  style={{
                    animationDelay: `${i * -1.1}s`,
                    opacity: strong,
                    background: 'radial-gradient(circle at 35% 30%, oklch(0.97 0.04 205), var(--color-cyan) 42%, color-mix(in oklch, var(--color-cyan) 10%, transparent) 75%)',
                    boxShadow: `0 0 ${Math.round(10 + 44 * p.weakness)}px color-mix(in oklch, var(--color-cyan) ${Math.round(20 + 50 * p.weakness)}%, transparent)`,
                  }}
                />
                <span>
                  <span className="block font-display text-lg font-semibold">{AREA_LABEL[a]}</span>
                  <span className="block text-sm text-silver">
                    {status}{status !== 'new' && p.topTag ? `, mostly ${p.topTag}` : ''}
                  </span>
                </span>
              </li>
            )
          })}
        </ol>
      </div>

      <div className="mt-8 lg:mt-6">
        <button className={`${primary} min-h-12 py-3 text-center text-lg leading-snug`} onClick={() => onStart(rec.exercise)}>
          Practice {AREA_LABEL[rec.area]}: {EXERCISE_NAME[rec.exercise]}
        </button>
        <details className="mt-6">
          <summary className="inline-flex min-h-11 items-center text-silver underline decoration-silver/50 underline-offset-4 hover:text-frost">Or choose any exercise</summary>
          <ul className="mt-3 flex flex-wrap gap-2">
            {EXERCISES.map((e) => (
              <li key={e}><button className={ghost} onClick={() => onStart(e)}>{EXERCISE_NAME[e]}</button></li>
            ))}
          </ul>
        </details>
      </div>
    </main>
  )
}
