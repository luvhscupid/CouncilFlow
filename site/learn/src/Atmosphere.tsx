import { useEffect, useRef } from 'react'
import { useReducedMotion } from './hooks.ts'

const COUNT = 40
type P = { x: number; y: number; r: number; vx: number; vy: number; hue: 'c' | 'v' }

// Layered gradients plus a small field of slow particles. Reduced motion draws one still frame and never starts the loop.
export default function Atmosphere() {
  const ref = useRef<HTMLCanvasElement>(null)
  const reduced = useReducedMotion()

  useEffect(() => {
    const canvas = ref.current!
    const ctx = canvas.getContext('2d')
    if (!ctx) return
    let w = 0
    let h = 0
    const ps: P[] = Array.from({ length: COUNT }, (_, i) => ({
      x: Math.random(), y: Math.random(), r: 0.8 + Math.random() * 1.8,
      vx: (Math.random() - 0.5) * 0.00004, vy: -0.00002 - Math.random() * 0.00005, hue: i % 3 ? 'c' : 'v',
    }))
    const fit = () => {
      const dpr = Math.min(devicePixelRatio || 1, 2)
      w = canvas.clientWidth
      h = canvas.clientHeight
      canvas.width = w * dpr
      canvas.height = h * dpr
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
    }
    const draw = () => {
      ctx.clearRect(0, 0, w, h)
      for (const p of ps) {
        ctx.fillStyle = p.hue === 'c' ? 'rgba(120, 220, 235, 0.45)' : 'rgba(170, 140, 255, 0.4)'
        ctx.beginPath()
        ctx.arc(p.x * w, p.y * h, p.r, 0, Math.PI * 2)
        ctx.fill()
      }
    }
    let raf = 0
    let last = performance.now()
    const tick = (now: number) => {
      const dt = Math.min(now - last, 50)
      last = now
      for (const p of ps) {
        p.x = (p.x + p.vx * dt + 1) % 1
        p.y = (p.y + p.vy * dt + 1) % 1
      }
      draw()
      raf = requestAnimationFrame(tick)
    }
    const stop = () => cancelAnimationFrame(raf)
    const start = () => {
      stop()
      last = performance.now()
      raf = requestAnimationFrame(tick)
    }
    const onVisibility = () => (document.hidden ? stop() : start())

    fit()
    draw()
    const onResize = () => { fit(); draw() }
    addEventListener('resize', onResize)
    if (!reduced) {
      if (!document.hidden) start()
      document.addEventListener('visibilitychange', onVisibility)
    }
    return () => {
      stop()
      removeEventListener('resize', onResize)
      document.removeEventListener('visibilitychange', onVisibility)
    }
  }, [reduced])

  return (
    <div aria-hidden="true" className="atmosphere pointer-events-none fixed inset-0 -z-10">
      <canvas ref={ref} className="size-full" />
    </div>
  )
}
