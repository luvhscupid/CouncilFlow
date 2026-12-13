import gsap from 'gsap'
import { ScrollTrigger } from 'gsap/ScrollTrigger'
import { useGSAP } from '@gsap/react'
import Atmosphere from './components/Atmosphere'
import Nav from './components/Nav'
import Hero from './components/Hero'
import Witness from './components/Witness'
import { Practice } from './components/Learn'
import Architecture from './components/Architecture'
import Models from './components/Models'
import { Compare, How, Capabilities, Trust, Evolution, UseCases, Start, Community, FAQ, Footer } from './components/Sections'

export default function App() {
  // Every section below the hero reveals its heading, lead and blocks once, as they scroll in. Reduced motion never creates these.
  useGSAP(() => {
    gsap.matchMedia().add('(prefers-reduced-motion: no-preference)', () => {
      gsap.utils.toArray<HTMLElement>('main > section:not(#top) > div > *').forEach((el) => {
        gsap.from(el, { opacity: 0, y: 24, duration: 0.6, ease: 'power2.out', clearProps: 'opacity,transform', scrollTrigger: { trigger: el, start: 'top 88%', once: true } })
      })
      // Web fonts and the lazy Chamber change page height after the triggers are measured.
      document.fonts.ready.then(() => ScrollTrigger.refresh())
    })
  })

  return (
    <>
      <Atmosphere />
      <Nav />
      <main id="main">
        <Hero />
        <Compare />
        <How />
        <Witness />
        <Practice />
        <Architecture />
        <Capabilities />
        <Models />
        <Trust />
        <Evolution />
        <UseCases />
        <Start />
        <Community />
        <FAQ />
      </main>
      <Footer />
    </>
  )
}
