import { useEffect, useRef } from 'react'
import { useReducedMotion } from '../hooks'

// The hero's council chamber: four roles on a ring, one packet travelling
// Lead -> Planner -> Worker -> Verifier -> Lead. Decorative; the copy beside it says the same thing.
const ROLES = [
  { name: 'Lead', color: '#eef1f6' },
  { name: 'Planner', color: '#c9ced8' },
  { name: 'Worker', color: '#5ce1f0' },
  { name: 'Verifier', color: '#a88bff' },
]
const LEG = 2.6 // seconds per leg, including the dwell at a node

export default function Chamber() {
  const ref = useRef<HTMLCanvasElement>(null)
  const reduced = useReducedMotion()

  useEffect(() => {
    const canvas = ref.current!
    const ctx = canvas.getContext('2d')!
    let w = 0, h = 0, raf = 0, visible = true
    const mouse = { x: 0, y: 0 }
    const stars = Array.from({ length: 70 }, () => ({ x: Math.random(), y: Math.random(), z: 0.3 + Math.random() * 0.7, p: Math.random() * 6.28 }))

    const resize = () => {
      const dpr = Math.min(devicePixelRatio, 2)
      w = canvas.clientWidth; h = canvas.clientHeight
      canvas.width = w * dpr; canvas.height = h * dpr
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
    }

    const draw = (t: number) => {
      ctx.clearRect(0, 0, w, h)
      const cx = w / 2 + mouse.x * 14, cy = h / 2 + mouse.y * 10
      const r = Math.min(w, h) * 0.34

      // Constellation: depth-scaled points, linked when close.
      const pts = stars.map((s) => ({ x: s.x * w + mouse.x * 30 * s.z + Math.sin(t * 0.05 + s.p) * 8, y: s.y * h + mouse.y * 20 * s.z + Math.cos(t * 0.04 + s.p) * 8, z: s.z }))
      ctx.lineWidth = 1
      for (let i = 0; i < pts.length; i++) {
        for (let j = i + 1; j < pts.length; j++) {
          const d = Math.hypot(pts[i].x - pts[j].x, pts[i].y - pts[j].y)
          if (d < 110) { ctx.strokeStyle = `rgba(120,140,190,${0.12 * (1 - d / 110)})`; ctx.beginPath(); ctx.moveTo(pts[i].x, pts[i].y); ctx.lineTo(pts[j].x, pts[j].y); ctx.stroke() }
        }
        ctx.fillStyle = `rgba(200,210,235,${0.25 * pts[i].z})`
        ctx.fillRect(pts[i].x, pts[i].y, 1.5 * pts[i].z, 1.5 * pts[i].z)
      }

      // Ring and spokes.
      ctx.strokeStyle = 'rgba(150,165,210,0.22)'
      ctx.beginPath(); ctx.ellipse(cx, cy, r, r, 0, 0, Math.PI * 2); ctx.stroke()
      ctx.setLineDash([2, 6]); ctx.beginPath(); ctx.ellipse(cx, cy, r * 0.55, r * 0.55, 0, 0, Math.PI * 2); ctx.stroke(); ctx.setLineDash([])

      // Packet position: eased travel along the ring, dwelling at each node.
      const leg = Math.floor(t / LEG) % 4
      const f = (t % LEG) / LEG
      const move = Math.min(1, Math.max(0, (f - 0.25) / 0.75))
      const eased = move < 0.5 ? 4 * move ** 3 : 1 - (-2 * move + 2) ** 3 / 2
      const ang = -Math.PI / 2 + (leg + eased) * (Math.PI / 2)

      // Trail.
      for (let k = 0; k < 18; k++) {
        const a = ang - k * 0.035 * (move > 0 && move < 1 ? 1 : 0.2)
        ctx.fillStyle = `rgba(92,225,240,${0.5 * (1 - k / 18)})`
        ctx.beginPath(); ctx.arc(cx + Math.cos(a) * r, cy + Math.sin(a) * r, 3.2 * (1 - k / 18), 0, 7); ctx.fill()
      }

      ROLES.forEach((role, i) => {
        const a = -Math.PI / 2 + i * (Math.PI / 2)
        const x = cx + Math.cos(a) * r, y = cy + Math.sin(a) * r
        const here = leg === i && move === 0 || (leg + 1) % 4 === i && move === 1
        if (here) {
          const pulse = (f / 0.25) % 1
          ctx.strokeStyle = i === 3 ? `rgba(168,139,255,${1 - pulse})` : `rgba(92,225,240,${0.8 - pulse * 0.8})`
          ctx.lineWidth = 1.5
          ctx.beginPath(); ctx.arc(x, y, 14 + pulse * 26, 0, 7); ctx.stroke()
        }
        ctx.fillStyle = '#0e1016'; ctx.strokeStyle = role.color; ctx.lineWidth = 1.5
        ctx.beginPath(); ctx.arc(x, y, 11, 0, 7); ctx.fill(); ctx.stroke()
        ctx.fillStyle = role.color; ctx.beginPath(); ctx.arc(x, y, 3.5, 0, 7); ctx.fill()
        ctx.font = '500 13px "Hanken Grotesk", sans-serif'
        ctx.textAlign = Math.abs(Math.cos(a)) < 0.1 ? 'center' : Math.cos(a) > 0 ? 'left' : 'right'
        const ox = Math.cos(a) * 24, oy = Math.sin(a) * 24 + (Math.abs(Math.sin(a)) > 0.5 ? Math.sign(Math.sin(a)) * 6 : 4)
        ctx.fillText(role.name, x + ox, y + oy)
      })

      ctx.font = '400 11px "JetBrains Mono", monospace'; ctx.textAlign = 'center'; ctx.fillStyle = 'rgba(201,206,216,0.55)'
      ctx.fillText('pinned criteria', cx, cy - 4); ctx.fillText('sha256 2e0d7d60…', cx, cy + 12)
    }

    const loop = (now: number) => { if (visible) draw(now / 1000); raf = requestAnimationFrame(loop) }
    const onMove = (e: PointerEvent) => { mouse.x = e.clientX / innerWidth - 0.5; mouse.y = e.clientY / innerHeight - 0.5 }
    const io = new IntersectionObserver(([e]) => (visible = e.isIntersecting))
    const still = () => reduced && draw(LEG * 3 + LEG * 0.1) // packet resting at the Verifier
    const onResize = () => { resize(); still() }
    onResize(); io.observe(canvas); addEventListener('resize', onResize)
    if (!reduced) { addEventListener('pointermove', onMove); raf = requestAnimationFrame(loop) }
    document.fonts?.ready.then(still)
    return () => { cancelAnimationFrame(raf); io.disconnect(); removeEventListener('resize', onResize); removeEventListener('pointermove', onMove) }
  }, [reduced])

  return <canvas ref={ref} aria-hidden="true" className="size-full" />
}
