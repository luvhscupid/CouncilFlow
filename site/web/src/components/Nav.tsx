import { useState } from 'react'
import { useActiveSection } from '../hooks'
import { REPO_URL } from '../content'

// Nav items, and which page sections light each one up.
const LINKS = [
  { label: 'Product', href: '#compare', ids: ['compare', 'how', 'witness'] },
  { label: 'Practice', href: '#practice', ids: ['practice'] },
  { label: 'Architecture', href: '#architecture', ids: ['architecture', 'models', 'trust', 'evolution'] },
  { label: 'Capabilities', href: '#capabilities', ids: ['capabilities', 'use-cases'] },
  { label: 'Resources', href: '#start', ids: ['start', 'community', 'faq'] },
]
const IDS = LINKS.flatMap((l) => l.ids)

export default function Nav() {
  const active = useActiveSection(IDS)
  const [open, setOpen] = useState(false)
  const close = () => setOpen(false)

  return (
    <header className="fixed inset-x-0 top-0 z-50 border-b border-seam/60 bg-obsidian/75 backdrop-blur-md">
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:top-2 focus:left-2 focus:rounded focus:bg-frost focus:px-3 focus:py-2 focus:text-obsidian">Skip to content</a>
      <nav aria-label="Main" className="mx-auto flex h-16 max-w-7xl items-center gap-6 px-5 md:px-10">
        <a href="#top" className="flex items-center gap-2.5 font-display text-lg font-extrabold tracking-[0.18em]" onClick={close}>
          <svg aria-hidden="true" viewBox="0 0 24 24" className="size-6"><circle cx="12" cy="12" r="9" fill="none" stroke="var(--color-seam)" strokeWidth="1.5" />{[[12, 3], [21, 12], [12, 21], [3, 12]].map(([x, y], k) => <circle key={k} cx={x} cy={y} r="2.4" fill={k === 3 ? 'var(--color-violet)' : k === 2 ? 'var(--color-cyan)' : 'var(--color-frost)'} />)}</svg>
          COUNCILFLOW
        </a>
        <ul className="ml-auto hidden items-center gap-1 md:flex">
          {LINKS.map((l) => {
            const on = l.ids.includes(active)
            return (
              <li key={l.label}>
                <a href={l.href} aria-current={on ? 'true' : undefined}
                  className={`relative flex min-h-11 items-center px-3 text-sm transition-colors ${on ? 'text-frost' : 'text-silver hover:text-frost'}`}>
                  <span aria-hidden="true" className={`mr-0.5 font-mono text-cyan transition-opacity ${on ? 'opacity-100' : 'opacity-0'}`}>/</span>{l.label}
                  <span aria-hidden="true" className={`absolute inset-x-3 bottom-1.5 h-px origin-left bg-cyan transition-transform duration-300 ${on ? 'scale-x-100' : 'scale-x-0'}`} />
                </a>
              </li>
            )
          })}
          <li><a href={REPO_URL} className="flex min-h-11 items-center px-3 text-sm text-silver hover:text-frost">GitHub</a></li>
        </ul>
        <a href="#witness" className="hidden min-h-10 items-center rounded-full border border-cyan/60 px-4 text-sm font-semibold text-frost transition-colors hover:bg-cyan hover:text-obsidian md:inline-flex">Explore CouncilFlow</a>
        <button className="ml-auto min-h-11 rounded-md border border-seam px-3 text-sm md:hidden" aria-expanded={open} aria-controls="mobile-nav" onClick={() => setOpen((o) => !o)}>
          {open ? 'Close' : 'Menu'}
        </button>
      </nav>
      {open && (
        <ul id="mobile-nav" className="border-t border-seam px-5 pb-5 md:hidden">
          {[...LINKS, { label: 'GitHub', href: REPO_URL }].map((l) => (
            <li key={l.label}><a href={l.href} onClick={close} className="flex min-h-12 items-center border-b border-seam/60 text-lg">{l.label}</a></li>
          ))}
          <li><a href="#witness" onClick={close} className="mt-4 flex min-h-12 items-center justify-center rounded-full bg-cyan font-semibold text-obsidian">Explore CouncilFlow</a></li>
        </ul>
      )}
    </header>
  )
}
