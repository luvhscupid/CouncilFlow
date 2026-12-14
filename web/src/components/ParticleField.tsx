import { useEffect, useRef } from 'react'

// Raw canvas, no gsap: lazy chunk. At most 70 particles, dpr capped at 1.5.
const MAX = 70

export default function ParticleField() {
  const ref = useRef<HTMLCanvasElement>(null)

  useEffect(() => {
    const cv = ref.current
    const ctx = cv?.getContext('2d')
    if (!cv || !ctx) return
    const dpr = Math.min(window.devicePixelRatio || 1, 1.5)
    let w = 0, h = 0, raf = 0, visible = true
    const mouse = { x: -999, y: -999 }
    const ps = Array.from({ length: MAX }, () => ({ x: Math.random(), y: Math.random(), vx: (Math.random() - 0.5) * 0.00018, vy: (Math.random() - 0.5) * 0.00018, r: 0.8 + Math.random() * 1.6, hue: Math.random() < 0.3 }))

    const size = () => {
      w = cv.clientWidth; h = cv.clientHeight
      cv.width = Math.round(w * dpr); cv.height = Math.round(h * dpr)
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
    }
    const frame = () => {
      raf = 0
      if (!visible || document.hidden) return
      ctx.clearRect(0, 0, w, h)
      for (const p of ps) {
        p.x += p.vx * 16; p.y += p.vy * 16
        if (p.x < 0 || p.x > 1) p.vx *= -1
        if (p.y < 0 || p.y > 1) p.vy *= -1
        const px = p.x * w, py = p.y * h
        const dx = px - mouse.x, dy = py - mouse.y, d = Math.hypot(dx, dy)
        if (d < 140) { p.x += (dx / d) * 0.0012; p.y += (dy / d) * 0.0012 }
      }
      for (let i = 0; i < ps.length; i++) {
        const a = ps[i]
        for (let j = i + 1; j < ps.length; j++) {
          const b = ps[j]
          const d = Math.hypot((a.x - b.x) * w, (a.y - b.y) * h)
          if (d < 130) {
            ctx.strokeStyle = `rgba(139,124,255,${0.22 * (1 - d / 130)})`
            ctx.lineWidth = 1
            ctx.beginPath(); ctx.moveTo(a.x * w, a.y * h); ctx.lineTo(b.x * w, b.y * h); ctx.stroke()
          }
        }
        ctx.fillStyle = a.hue ? 'rgba(124,240,212,0.9)' : 'rgba(232,235,242,0.65)'
        ctx.beginPath(); ctx.arc(a.x * w, a.y * h, a.r, 0, 6.283); ctx.fill()
      }
      raf = requestAnimationFrame(frame)
    }
    const kick = () => { if (!raf && visible && !document.hidden) raf = requestAnimationFrame(frame) }
    const io = new IntersectionObserver(([e]) => { visible = e.isIntersecting; kick() })
    io.observe(cv)
    const move = (e: PointerEvent) => { const r = cv.getBoundingClientRect(); mouse.x = e.clientX - r.left; mouse.y = e.clientY - r.top }
    window.addEventListener('pointermove', move)
    document.addEventListener('visibilitychange', kick)
    window.addEventListener('resize', size)
    size(); kick()
    return () => {
      cancelAnimationFrame(raf); io.disconnect()
      window.removeEventListener('pointermove', move)
      document.removeEventListener('visibilitychange', kick)
      window.removeEventListener('resize', size)
    }
  }, [])

  return <canvas ref={ref} aria-hidden className="absolute inset-0 h-full w-full" />
}
