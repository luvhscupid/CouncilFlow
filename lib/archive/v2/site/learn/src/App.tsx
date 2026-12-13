import { useEffect, useRef, useState } from 'react'
import type { ComponentType } from 'react'
import gsap from 'gsap'
import { useGSAP } from '@gsap/react'
import type { ExerciseId } from './content.ts'
import { foldProfile, readAttempts } from './profile.ts'
import { store, useReducedMotion } from './hooks.ts'
import Atmosphere from './Atmosphere.tsx'
import Home from './Home.tsx'
import { BuilderExercise, ConversationExercise } from './exercises.tsx'
import type { ExProps } from './exercises.tsx'
import { ArticulationExercise, NaturalExercise, ToneExercise, WordContextExercise } from './exercises2.tsx'

gsap.registerPlugin(useGSAP)

const VIEWS: Record<ExerciseId, ComponentType<ExProps>> = {
  conversation: ConversationExercise, builder: BuilderExercise, wordContext: WordContextExercise,
  natural: NaturalExercise, tone: ToneExercise, articulation: ArticulationExercise,
}

const load = () => foldProfile(readAttempts(store), Date.now())

export default function App() {
  const [view, setView] = useState<ExerciseId | null>(null)
  const [profile, setProfile] = useState(load)
  const reduced = useReducedMotion()
  const stage = useRef<HTMLDivElement>(null)
  const mounted = useRef(false)

  // One transition for every screen. Leaving fades out; entering (below) fades in, keyed by the view.
  const go = (next: ExerciseId | null) => {
    const swap = () => {
      setProfile(load())
      setView(next)
      scrollTo(0, 0)
    }
    if (reduced || !stage.current) swap()
    else gsap.to(stage.current, { opacity: 0, y: -12, duration: 0.25, ease: 'power1.in', onComplete: swap })
  }

  useGSAP(() => {
    const mm = gsap.matchMedia()
    mm.add('(prefers-reduced-motion: no-preference)', () => {
      if (stage.current) gsap.fromTo(stage.current, { opacity: 0, y: 16 }, { opacity: 1, y: 0, duration: 0.45, ease: 'power2.out' })
    })
    mm.add('(prefers-reduced-motion: reduce)', () => {
      if (stage.current) gsap.set(stage.current, { opacity: 1, y: 0 })
    })
  }, { dependencies: [view] })

  // Move focus to the new screen's heading so keyboard and screen-reader users land in the right place.
  useEffect(() => {
    if (mounted.current) stage.current?.querySelector<HTMLElement>('h1, h2')?.focus({ preventScroll: true })
    mounted.current = true
  }, [view])

  const View = view ? VIEWS[view] : null
  return (
    <>
      <Atmosphere />
      <div ref={stage}>
        {View ? <View key={view} onExit={() => go(null)} /> : <Home profile={profile} onStart={go} />}
      </div>
    </>
  )
}
