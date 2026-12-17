import gsap from 'gsap'
import { ScrollTrigger } from 'gsap/ScrollTrigger'
import { useGSAP } from '@gsap/react'
import Lenis from 'lenis'

gsap.registerPlugin(ScrollTrigger, useGSAP)

const mq = window.matchMedia('(prefers-reduced-motion: reduce)')
export const reduced = mq.matches
// shortcut: a live preference flip reloads the page, switch to live re-init if that proves annoying.
mq.addEventListener('change', (e) => {
  if (e.matches !== reduced) window.location.reload()
})

let lenis: Lenis | null = null
/** ONE Lenis instance, synced to ScrollTrigger. Never created under reduced motion. */
export function startLenis() {
  if (reduced || lenis) return
  lenis = new Lenis({ anchors: true })
  lenis.on('scroll', ScrollTrigger.update)
  gsap.ticker.add((t) => lenis?.raf(t * 1000))
  gsap.ticker.lagSmoothing(0)
}

export { gsap, ScrollTrigger, useGSAP }
