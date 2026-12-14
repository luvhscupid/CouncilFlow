import { lazy, Suspense, useRef } from 'react'
import { gsap, useGSAP, reduced } from '../lib/motion'
import { HEADLINE, hero } from '../content'
import Terminal from './Terminal'

const ParticleField = lazy(() => import('./ParticleField'))
const words = HEADLINE.split(' ') // split at runtime; the string is stored whole
const showParticles = !reduced && window.innerWidth >= 640

export default function Hero() {
  const root = useRef<HTMLElement>(null)
  useGSAP(
    () => {
      if (reduced) return
      const tl = gsap.timeline({ defaults: { ease: 'power4.out' } })
      tl.from('.w', { yPercent: 115, rotate: 4, opacity: 0, duration: 1.1, stagger: 0.09 })
        .from('.hero-in', { y: 24, opacity: 0, duration: 0.8, stagger: 0.12 }, '-=0.6')
        .from('.hero-term', { y: 60, opacity: 0, scale: 0.96, duration: 1.1 }, '-=0.9')
      gsap.to('.hero-term', { yPercent: -6, ease: 'none',
        scrollTrigger: { trigger: root.current, start: 'top top', end: 'bottom top', scrub: true } })
    },
    { scope: root },
  )
  return (
    <section id="top" ref={root} aria-labelledby="hero-h" className="relative flex min-h-screen items-center overflow-hidden pb-20 pt-32">
      <div className="aurora" aria-hidden />
      <div className="grid-bg" aria-hidden />
      {showParticles && (
        <Suspense fallback={null}>
          <ParticleField />
        </Suspense>
      )}
      <div className="wrap relative grid items-center gap-14 lg:grid-cols-[1.15fr_1fr]">
        <div>
          <p className="kicker hero-in">{hero.kicker}</p>
          <h1 id="hero-h" className="m-0 mt-5 text-[clamp(2.6rem,7vw,5.4rem)] font-bold leading-[1.02] tracking-[-0.04em]">
            {words.map((w, i) => (
              <span key={i} className="inline-block overflow-hidden pb-[0.12em] align-top">
                <span className={`w inline-block ${i >= words.length - 2 ? 'grad-text' : ''}`}>{w}</span>
                {i < words.length - 1 ? '\u00a0' : ''}
              </span>
            ))}
          </h1>
          <p className="hero-in mt-7 max-w-xl text-lg text-muted">{hero.sub}</p>
          <p className="hero-in mt-9 flex flex-wrap gap-4">
            <a className="btn btn-primary" href="#install">{hero.cta}</a>
            <a className="btn btn-ghost" href="#loop">{hero.ctaSecondary}</a>
          </p>
        </div>
        <div className="hero-term flex justify-center lg:justify-end">
          <Terminal />
        </div>
      </div>
    </section>
  )
}
