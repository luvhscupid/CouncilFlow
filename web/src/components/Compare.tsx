import { useRef } from 'react'
import { gsap, useGSAP, reduced } from '../lib/motion'
import { compare } from '../content'

export default function Compare() {
  const root = useRef<HTMLElement>(null)
  useGSAP(
    () => {
      if (reduced) return
      const st = { trigger: root.current, start: 'top 70%', end: 'center 55%', scrub: 0.8 }
      gsap.from('.cmp-a', { xPercent: -14, opacity: 0, ease: 'none', scrollTrigger: st })
      gsap.from('.cmp-b', { xPercent: 14, opacity: 0, ease: 'none', scrollTrigger: st })
      gsap.from('.cmp-b li', { x: 20, opacity: 0, stagger: 0.15,
        scrollTrigger: { trigger: root.current, start: 'top 55%', toggleActions: 'play none none none' } })
      gsap.from('.cmp-a li', { x: -20, opacity: 0, stagger: 0.15,
        scrollTrigger: { trigger: root.current, start: 'top 55%', toggleActions: 'play none none none' } })
    },
    { scope: root },
  )
  return (
    <section id="compare" ref={root} aria-labelledby="cmp-h" className="section">
      <div className="wrap">
        <p className="kicker">{compare.kicker}</p>
        <h2 id="cmp-h" className="h2">{compare.title}</h2>
        <div className="mt-12 grid gap-6 md:grid-cols-2">
          <div className="cmp-a card p-8">
            <h3 className="m-0 text-xl font-semibold text-muted">{compare.without.title}</h3>
            <ul className="m-0 mt-6 grid list-none gap-4 p-0">
              {compare.without.items.map((t) => (
                <li key={t} className="flex gap-3 text-muted"><span aria-hidden className="text-fail">&times;</span>{t}</li>
              ))}
            </ul>
          </div>
          <div className="cmp-b card p-8 shadow-[0_0_90px_-40px_var(--color-accent)]" style={{ borderColor: 'color-mix(in oklab, var(--color-accent) 45%, transparent)' }}>
            <h3 className="m-0 text-xl font-semibold text-accent">{compare.with.title}</h3>
            <ul className="m-0 mt-6 grid list-none gap-4 p-0">
              {compare.with.items.map((t) => (
                <li key={t} className="flex gap-3 text-ink"><span aria-hidden className="text-accent">&#10003;</span>{t}</li>
              ))}
            </ul>
          </div>
        </div>
      </div>
    </section>
  )
}
