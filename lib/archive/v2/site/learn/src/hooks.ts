import { useSyncExternalStore } from 'react'
import type { Area, Tag } from './content.ts'
import { TAG_AREA } from './content.ts'
import { appendAttempt } from './profile.ts'
import type { Store } from './profile.ts'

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

// localStorage can throw (blocked storage); fall back to memory so the app still runs for the session.
function pickStore(): Store {
  try {
    const probe = '__learn_probe__'
    window.localStorage.setItem(probe, '1')
    window.localStorage.removeItem(probe)
    return window.localStorage
  } catch {
    const m = new Map<string, string>()
    return { getItem: (k) => m.get(k) ?? null, setItem: (k, v) => void m.set(k, v) }
  }
}

export const store: Store = pickStore()

export function record(tag: Tag, ok: boolean, area: Area = TAG_AREA[tag]) {
  appendAttempt(store, { area, tag, ok, at: Date.now() })
}
