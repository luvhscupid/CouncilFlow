import { useRef } from 'react'
import { gsap, useGSAP, reduced } from '../lib/motion'
import { limits, TRUST } from '../content'

export default function Limits() {
  const root = useRef<HTMLElement>(null)
  useGSAP(
    () => {
      if (reduced) return
      gsap.from('.lim', { y: 24, opacity: 0, stagger: 0.12, duration: 0.7, ease: 'power3.out',
        scrollTrigger: { trigger: root.current, start: 'top 80%' } })
    },
    { scope: root },
  )
  return (
    <section id="limits" ref={root} aria-labelledby="limits-h" className="section !py-16">
      <div className="wrap">
        <div className="card border-amber/40 p-8" style={{ borderColor: 'color-mix(in oklab, var(--color-amber) 40%, transparent)' }}>
          <h2 id="limits-h" className="kicker !text-amber m-0">{limits.kicker}</h2>
          <ul className="m-0 mt-5 grid list-none gap-3 p-0 md:grid-cols-3">
            {limits.items.map((t) => (
              <li key={t} className="lim text-lg leading-snug text-ink">{t}</li>
            ))}
          </ul>
          <p className="mb-0 mt-6"><a href={TRUST}>{limits.link}</a></p>
        </div>
      </div>
    </section>
  )
}
