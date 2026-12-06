// Skill profile as a fold over an append-only attempt log. There is no mutable profile and no other write path.
import type { Area, ExerciseId, Tag } from './content.ts'
import { AREAS, AREA_EXERCISE, AREA_LABEL, TAGS } from './content.ts'

export type Store = { getItem(k: string): string | null; setItem(k: string, v: string): void }
export type Attempt = { area: Area; tag: Tag; ok: boolean; at: number }
export type AreaState = { weakness: number; samples: number; state: 'new' | 'known'; topTag: Tag | null }
export type Profile = Record<Area, AreaState>

export const KEY = 'learn.attempts.v1'
const CAP = 500
const DAY = 86_400_000
const K = 2

const valid = (e: unknown): e is Attempt => {
  const a = e as Attempt
  return !!a && AREAS.includes(a.area) && TAGS.includes(a.tag) && typeof a.ok === 'boolean' && Number.isFinite(a.at)
}

export function readAttempts(store: Store): Attempt[] {
  try {
    const raw = JSON.parse(store.getItem(KEY) ?? '[]')
    return Array.isArray(raw) && raw.every(valid) ? raw : []
  } catch {
    return []
  }
}

export function appendAttempt(store: Store, ev: Attempt): boolean {
  try {
    store.setItem(KEY, JSON.stringify([...readAttempts(store), ev].slice(-CAP)))
    return true
  } catch {
    return false
  }
}

export function foldProfile(events: Attempt[], now: number, halfLifeMs = 10 * DAY): Profile {
  return Object.fromEntries(AREAS.map((area) => {
    const mine = events.filter((e) => e.area === area)
    let [total, errors] = [0, 0]
    const byTag = new Map<Tag, number>()
    for (const e of mine) {
      const w = 2 ** (-Math.max(0, now - e.at) / halfLifeMs)
      total += w
      if (!e.ok) {
        errors += w
        byTag.set(e.tag, (byTag.get(e.tag) ?? 0) + w)
      }
    }
    const topTag = TAGS.filter((t) => byTag.has(t)).sort((a, b) => byTag.get(b)! - byTag.get(a)!)[0] ?? null
    // Smoothing toward 0.5 keeps thin data from producing a confident verdict.
    return [area, { weakness: (errors + 0.5 * K) / (total + K), samples: mine.length, state: mine.length < 3 ? 'new' : 'known', topTag }]
  })) as Profile
}

export function statusOf(a: AreaState): 'needs work' | 'steady' | 'new' {
  return a.state === 'new' ? 'new' : a.weakness >= 0.5 ? 'needs work' : 'steady'
}

export function nextPractice(p: Profile): { area: Area; exercise: ExerciseId; reason: string } {
  const area = AREAS.reduce((best, a) => (p[a].weakness > p[best].weakness ? a : best))
  const label = AREA_LABEL[area]
  const reason = AREAS.every((a) => p[a].samples === 0)
    ? `Nothing practiced yet. Start with ${label}.`
    : `${label} needs the most practice${p[area].topTag ? `, mostly ${p[area].topTag}` : ''}.`
  return { area, exercise: AREA_EXERCISE[area], reason }
}
