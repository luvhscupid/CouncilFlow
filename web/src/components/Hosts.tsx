import { useRef } from 'react'
import { gsap, useGSAP, reduced } from '../lib/motion'
import { hosts } from '../content'

export default function Hosts() {
  const root = useRef<HTMLElement>(null)
  useGSAP(
    () => {
      if (reduced) return
      gsap.from('.hs', { y: 40, opacity: 0, stagger: 0.12, duration: 0.8, ease: 'power3.out',
        scrollTrigger: { trigger: root.current, start: 'top 75%' } })
    },
    { scope: root },
  )
  return (
    <section id="hosts" ref={root} aria-labelledby="hosts-h" className="section">
      <div className="wrap">
        <p className="kicker">{hosts.kicker}</p>
        <h2 id="hosts-h" className="h2">{hosts.title}</h2>
        <div className="mt-10 grid gap-5 md:grid-cols-2">
          {hosts.cards.map((c) => (
            <article key={c.name} className="hs card p-7">
              <div className="flex items-center justify-between">
                <h3 className="m-0 text-2xl font-semibold tracking-tight">{c.name}</h3>
                <span className={`tag ${c.badge === 'experimental' ? 'tag-amber' : 'tag-accent'}`}>{c.badge}</span>
              </div>
              <p className="mb-0 mt-3 text-muted">{c.body}</p>
            </article>
          ))}
        </div>
        <h3 className="hs mt-14 text-lg font-semibold text-muted">{hosts.modesTitle}</h3>
        <ul className="m-0 mt-4 grid list-none gap-5 p-0 md:grid-cols-3">
          {hosts.modes.map((m) => (
            <li key={m.name} className="hs card border-dashed p-6" style={{ borderStyle: 'dashed' }}>
              <div className="flex items-center justify-between gap-2">
                <span className="mono text-xl text-ink">{m.name}</span>
                <span className="tag tag-amber">{hosts.modesTag}</span>
              </div>
              <p className="mb-0 mt-3 text-muted">{m.body}</p>
            </li>
          ))}
        </ul>
      </div>
    </section>
  )
}
