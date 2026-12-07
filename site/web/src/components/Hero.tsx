import { lazy, Suspense, useRef } from 'react'
import gsap from 'gsap'
import { ScrollTrigger } from 'gsap/ScrollTrigger'
import { useGSAP } from '@gsap/react'
import { REPO_URL } from '../content'

gsap.registerPlugin(ScrollTrigger, useGSAP)
const Chamber = lazy(() => import('./Chamber'))

const LINES = ['Your coding agent', 'doesn\'t get to grade', 'its own work.']

export default function Hero() {
  const root = useRef<HTMLElement>(null)

  // The site's one orchestrated moment: headline assembles, then the chamber recedes as you scroll.
  useGSAP(() => {
    gsap.matchMedia().add('(prefers-reduced-motion: no-preference)', () => {
      gsap.timeline({ defaults: { ease: 'expo.out' } })
        .from('[data-line] > span', { yPercent: 115, duration: 1.3, stagger: 0.12 })
        .from('[data-fade]', { opacity: 0, y: 16, duration: 0.9, stagger: 0.08 }, '-=0.8')
        .from('[data-chamber]', { opacity: 0, scale: 0.92, duration: 1.8 }, 0.2)
      gsap.to('[data-chamber]', { yPercent: -18, opacity: 0.25, ease: 'none', scrollTrigger: { trigger: root.current, start: 'top top', end: 'bottom top', scrub: true } })
      gsap.to('[data-headline]', { yPercent: -12, ease: 'none', scrollTrigger: { trigger: root.current, start: 'top top', end: 'bottom top', scrub: true } })
    })
  }, { scope: root })

  return (
    <section ref={root} id="top" aria-labelledby="hero-h" className="relative isolate min-h-svh overflow-hidden pt-24">
      <div className="blueprint absolute inset-0 -z-10" aria-hidden="true" />
      <div aria-hidden="true" className="absolute top-1/3 right-[-10%] -z-10 size-[42rem] rounded-full bg-violet/10 blur-[120px]" />
      <div className="mx-auto max-w-7xl px-5 pt-10 md:px-10 lg:pt-16">
        <h1 id="hero-h" data-headline className="relative z-10 text-[clamp(2.4rem,7.4vw,7rem)] leading-[0.92] font-extrabold tracking-[-0.045em]">
          {LINES.map((l) => <span key={l} data-line className="block overflow-hidden pb-[0.06em]"><span className="block">{l}</span></span>)}
        </h1>
      </div>
      <div className="mx-auto grid max-w-7xl grid-cols-1 items-start gap-2 px-5 pb-16 md:px-10 lg:grid-cols-[1fr_1fr]">
        <div className="relative z-10 pt-8 lg:pt-12">
          <p data-fade className="measure text-lg text-silver md:text-xl">
            CouncilFlow is a Claude Code plugin that runs a coding change through four roles. A Lead pins what done means, a fresh Worker builds it, and an independent Verifier checks it with real evidence. The run ends verified only when the files prove it.
          </p>
          <div data-fade className="mt-10 flex flex-wrap items-center gap-3">
            <a href="#witness" className="inline-flex min-h-12 items-center rounded-full bg-cyan px-7 font-semibold text-obsidian shadow-[0_0_40px_-10px_var(--color-cyan)] transition-colors hover:bg-frost">Explore CouncilFlow</a>
            <a href={REPO_URL} className="inline-flex min-h-12 items-center rounded-full border border-seam px-7 font-semibold transition-colors hover:border-silver">View on GitHub</a>
          </div>
          <p data-fade className="mt-6 text-sm text-silver">Not a model and not a runtime. It uses your host's own models, tools and subagents.</p>
        </div>
        {/* Rises behind the headline on large screens for layered depth. */}
        <div data-chamber className="relative h-[22rem] sm:h-[28rem] lg:-mt-56 lg:h-[36rem]">
          <Suspense fallback={null}><Chamber /></Suspense>
        </div>
      </div>
    </section>
  )
}
