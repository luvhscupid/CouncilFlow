import { useEffect, useState, useSyncExternalStore } from 'react'
import { appendAttempt, foldProfile, readAttempts } from './learn'
import type { Concept, ExerciseId, Profile, Store } from './learn'

const RM = '(prefers-reduced-motion: reduce)'

export function useReducedMotion() {
  return useSyncExternalStore(
    (cb) => {
      const m = matchMedia(RM)
      m.addEventListener('change', cb)
      return () => m.removeEventListener('change', cb)
    },
    () => matchMedia(RM).matches,
  )
}

/** Id of the section currently nearest the top of the viewport. */
export function useActiveSection(ids: string[]) {
  const [active, setActive] = useState('')
  useEffect(() => {
    const io = new IntersectionObserver(
      (entries) => entries.forEach((e) => e.isIntersecting && setActive(e.target.id)),
      { rootMargin: '-45% 0px -50% 0px' },
    )
    ids.forEach((id) => {
      const el = document.getElementById(id)
      if (el) io.observe(el)
    })
    return () => io.disconnect()
  }, [ids])
  return active
}

// localStorage can throw (blocked storage); fall back to memory so the exercises still work for the session.
function pickStore(): Store {
  try {
    const probe = '__cf_probe__'
    window.localStorage.setItem(probe, '1')
    window.localStorage.removeItem(probe)
    return window.localStorage
  } catch {
    const m = new Map<string, string>()
    return { getItem: (k) => m.get(k) ?? null, setItem: (k, v) => void m.set(k, v) }
  }
}

const store = pickStore()
const listeners = new Set<() => void>()
// Cached so useSyncExternalStore sees a stable reference until the log changes.
let snapshot: Profile = foldProfile(readAttempts(store), Date.now())

export function record(concept: Concept, ok: boolean, exercise: ExerciseId) {
  if (!appendAttempt(store, { concept, ok, at: Date.now(), exercise })) return
  snapshot = foldProfile(readAttempts(store), Date.now())
  listeners.forEach((l) => l())
}

export function useProfile(): Profile {
  return useSyncExternalStore((cb) => { listeners.add(cb); return () => { listeners.delete(cb) } }, () => snapshot)
}
