import { useRef } from 'react'
import { gsap, useGSAP, reduced } from '../lib/motion'
import { evidence, EXAMPLE } from '../content'

export default function EvidenceTree() {
  const root = useRef<HTMLElement>(null)
  useGSAP(
    () => {
      if (reduced) return
      gsap.set('.ev-seal', { opacity: 0, scale: 0.3, rotation: -20 })
      gsap.set('.ev-ring', { strokeDashoffset: 320 })
      const tl = gsap.timeline({ scrollTrigger: { trigger: root.current, start: 'top 60%', end: '+=70%', scrub: 0.6 } })
      tl.from('.ev-line', { opacity: 0, x: -18, stagger: 0.1, duration: 0.3, ease: 'power2.out' })
        .to('.ev-ring', { strokeDashoffset: 0, duration: 1.2, ease: 'none' })
        .to('.ev-seal', { opacity: 1, scale: 1, rotation: -8, duration: 0.8, ease: 'back.out(2.5)' }, '<0.6')
    },
    { scope: root },
  )
  return (
    <section id="evidence" ref={root} aria-labelledby="ev-h" className="section">
      <div className="wrap">
        <p className="kicker">{evidence.kicker}</p>
        <h2 id="ev-h" className="h2">{evidence.title}</h2>
        <div className="card relative mt-12 p-6 sm:p-10">
          <span className="tag tag-amber absolute right-4 top-4">{EXAMPLE}</span>
          <pre className="m-0 overflow-x-auto font-mono text-[0.8rem] leading-7 sm:text-sm">
            <div className="ev-line text-muted">{evidence.root}</div>
            {evidence.rows.map((r, i) => (
              <div key={r.name + i} className="ev-line whitespace-pre">
                <span className="text-muted">{r.d ? '   \u2514\u2500 ' : '\u251c\u2500 '}</span>
                <span className={r.name.endsWith('/') ? 'text-ink' : 'text-accent'}>{r.name}</span>
                {r.note && <span className="text-muted">{'   # ' + r.note}</span>}
              </div>
            ))}
          </pre>
          <div className="ev-seal pointer-events-none relative mx-auto mt-6 grid h-36 w-36 place-items-center sm:absolute sm:bottom-10 sm:right-10 sm:mx-0 sm:mt-0 sm:h-44 sm:w-44" aria-label={evidence.seal} role="img">
            <svg viewBox="0 0 120 120" className="absolute inset-0" aria-hidden>
              <circle className="ev-ring seal-ring" cx="60" cy="60" r="52" fill="#7cf0d41a" stroke="#7cf0d4" strokeWidth="3" strokeDasharray="320" transform="rotate(-90 60 60)" />
              <circle cx="60" cy="60" r="44" fill="none" stroke="#7cf0d4" strokeWidth="1" strokeDasharray="2 5" opacity=".6" />
            </svg>
            <span className="relative mono text-lg font-bold uppercase tracking-widest text-accent">{'\u2713 ' + evidence.seal}</span>
          </div>
        </div>
      </div>
    </section>
  )
}
