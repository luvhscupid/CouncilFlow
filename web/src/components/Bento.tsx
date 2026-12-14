import { useRef, type ReactNode, type PointerEvent } from 'react'
import { gsap, useGSAP, reduced } from '../lib/motion'
import { bento } from '../content'

// Tiny looping SVG minis. Their CSS animations are switched off by prefers-reduced-motion.
const minis: Record<string, ReactNode> = {
  criteria: (
    <svg className="mini" viewBox="0 0 160 84" aria-hidden>
      {[0, 1, 2].map((i) => (
        <g key={i}>
          <rect className="s" x="14" y={14 + i * 22} width="12" height="12" rx="3" />
          <rect className="m-bar" x="36" y={16 + i * 22} width="100" height="8" rx="4" />
        </g>
      ))}
    </svg>
  ),
  verifier: (
    <svg className="mini" viewBox="0 0 160 84" aria-hidden>
      <circle className="s" cx="26" cy="42" r="14" /><circle className="s" cx="134" cy="42" r="14" stroke="#7cf0d4" />
      <line className="s" x1="40" y1="42" x2="120" y2="42" strokeDasharray="4 4" />
      <g transform="translate(20 0)"><circle className="m-ping" cx="26" cy="42" r="5" fill="#8b7cff" /></g>
    </svg>
  ),
  retry: (
    <svg className="mini" viewBox="0 0 160 84" aria-hidden>
      <g className="m-spin"><circle cx="80" cy="42" r="26" fill="none" stroke="#ffb454" strokeWidth="3" strokeDasharray="110 54" strokeLinecap="round" /></g>
      <text x="80" y="47" textAnchor="middle" fill="#e8ebf2" fontFamily="var(--font-mono)" fontSize="14">1/3</text>
    </svg>
  ),
  evidence: (
    <svg className="mini" viewBox="0 0 160 84" aria-hidden>
      {[0, 1, 2, 3].map((i) => (
        <rect key={i} className="m-bar" x={20 + (i % 2) * 16} y={10 + i * 18} width={90 - (i % 2) * 16} height="7" rx="3.5" style={{ animationDelay: `${i * 0.35}s`, fill: i === 3 ? '#7cf0d4' : '#9aa3b5' }} />
      ))}
    </svg>
  ),
  models: (
    <svg className="mini" viewBox="0 0 160 84" aria-hidden>
      <circle className="s" cx="80" cy="42" r="30" strokeDasharray="2 5" />
      <circle className="m-pulse" cx="80" cy="42" r="9" fill="#7cf0d4" />
      <g className="m-orbit"><circle cx="80" cy="12" r="4.5" fill="#8b7cff" /><circle cx="80" cy="72" r="4.5" fill="#ffb454" /></g>
    </svg>
  ),
  gates: (
    <svg className="mini" viewBox="0 0 160 84" aria-hidden>
      <rect x="92" y="10" width="6" height="64" rx="3" fill="#7cf0d4" />
      <rect className="m-block" x="20" y="32" width="26" height="20" rx="5" fill="#ff7a7a" />
    </svg>
  ),
}

export default function Bento() {
  const root = useRef<HTMLElement>(null)
  useGSAP(
    () => {
      if (reduced) return
      gsap.from('.bn', { y: 60, opacity: 0, scale: 0.95, stagger: 0.1, duration: 0.9, ease: 'power3.out',
        scrollTrigger: { trigger: root.current, start: 'top 75%' } })
    },
    { scope: root },
  )
  const glow = (e: PointerEvent<HTMLElement>) => {
    const r = e.currentTarget.getBoundingClientRect()
    e.currentTarget.style.setProperty('--mx', `${e.clientX - r.left}px`)
    e.currentTarget.style.setProperty('--my', `${e.clientY - r.top}px`)
  }
  return (
    <section id="features" ref={root} aria-labelledby="bento-h" className="section">
      <div className="wrap">
        <p className="kicker">{bento.kicker}</p>
        <h2 id="bento-h" className="h2">{bento.title}</h2>
        <ul className="m-0 mt-12 grid list-none gap-5 p-0 sm:grid-cols-2 lg:grid-cols-3">
          {bento.cards.map((c) => (
            <li key={c.id} className="bn card glow-card p-6 transition-transform duration-300 hover:-translate-y-1" onPointerMove={glow}>
              <div className="relative">{minis[c.id]}</div>
              <h3 className="relative m-0 mt-4 text-lg font-semibold">{c.title}</h3>
              <p className="relative mb-0 mt-2 text-sm text-muted">{c.body}</p>
            </li>
          ))}
        </ul>
      </div>
    </section>
  )
}
