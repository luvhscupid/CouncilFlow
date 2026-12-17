import { useRef } from 'react'
import { gsap, ScrollTrigger, useGSAP, reduced } from '../lib/motion'
import { nav, REPO } from '../content'

export default function Nav() {
  const root = useRef<HTMLElement>(null)
  useGSAP(
    () => {
      if (reduced) return
      gsap.fromTo('.progress', { scaleX: 0 }, { scaleX: 1, ease: 'none',
        scrollTrigger: { trigger: document.body, start: 'top top', end: 'bottom bottom', scrub: 0.3, refreshPriority: -1 } })
      ScrollTrigger.create({ start: 80, onUpdate: (s) => root.current?.classList.toggle('scrolled', s.scroll() > 80) })
    },
    { scope: root },
  )
  return (
    <header ref={root} className="fixed inset-x-0 top-0 z-50 backdrop-blur-md [&.scrolled]:bg-bg/70 transition-colors">
      <div className="wrap flex h-16 items-center justify-between">
        <a href="#top" className="flex items-center gap-2 font-semibold tracking-tight text-ink no-underline">
          <span aria-hidden className="inline-block h-3 w-3 rounded-full bg-accent shadow-[0_0_14px_var(--color-accent)]" />
          {nav.wordmark}
        </a>
        <nav aria-label="Primary" className="flex items-center gap-6 text-sm">
          <a href="#install" className="text-muted no-underline hover:text-ink">{nav.install}</a>
          <a href={REPO} className="text-muted no-underline hover:text-ink">{nav.github}</a>
        </nav>
      </div>
      <div className="progress h-px origin-left bg-accent" style={{ transform: 'scaleX(0)' }} aria-hidden />
    </header>
  )
}
