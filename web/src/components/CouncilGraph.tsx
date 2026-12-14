import { useRef } from 'react'
import { gsap, ScrollTrigger, useGSAP, reduced } from '../lib/motion'
import { graph, EXAMPLE } from '../content'

const N = graph.nodes
const nodes = [
  { id: 'lead', x: 120, label: N.lead },
  { id: 'planner', x: 360, label: N.planner },
  { id: 'worker', x: 600, label: N.worker },
  { id: 'verifier', x: 840, label: N.verifier },
]
const Y = 190
const P = {
  e1: 'M195,190 H285',
  e2: 'M435,190 H525',
  e3: 'M675,190 H765',
  ret: 'M840,222 V300 Q840,340 800,340 H160 Q120,340 120,300 V222',
  retry: 'M840,158 V110 Q840,70 800,70 H640 Q600,70 600,110 V158',
}

// Static (final) state is the default render: nodes lit, "verified" shown, no packet.
// JS resets it and runs the loop only when motion is allowed.
export default function CouncilGraph() {
  const root = useRef<HTMLElement>(null)

  useGSAP(
    () => {
      if (reduced || !root.current) return
      const q = <T extends Element>(s: string) => root.current!.querySelector<T>(s)!
      const pk = q<SVGGElement>('#packet')
      const stamp = q<SVGGElement>('#stamp')
      const retryLbl = q<SVGTextElement>('#retry-lbl')
      const els = Array.from(root.current.querySelectorAll<SVGElement>('.node, .edge'))
      const paths = {
        e1: q<SVGPathElement>('#p-e1'), e2: q<SVGPathElement>('#p-e2'), e3: q<SVGPathElement>('#p-e3'),
        ret: q<SVGPathElement>('#p-ret'), retry: q<SVGPathElement>('#p-retry'),
      }
      const on = (sel: string, cls = 'on') => () => q(sel).classList.add(cls)
      const off = (sel: string, cls: string) => () => q(sel).classList.remove(cls)
      const reset = () => {
        els.forEach((e) => e.classList.remove('on', 'fail', 'amber'))
        gsap.set([stamp, retryLbl, pk], { opacity: 0 })
      }
      const move = (tl: gsap.core.Timeline, key: keyof typeof paths, dur: number, edge: string, to?: string, cls?: string) => {
        const path = paths[key]
        const len = path.getTotalLength()
        const o = { t: 0 }
        tl.call(() => { q(edge).classList.add('on'); if (cls) q(edge).classList.add(cls) })
        tl.to(o, { t: 1, duration: dur, ease: 'power2.inOut', onUpdate: () => {
          const pt = path.getPointAtLength(o.t * len)
          pk.setAttribute('transform', `translate(${pt.x} ${pt.y})`)
        } })
        if (to) tl.call(on(to, cls === 'amber' ? 'amber' : 'on'))
      }

      reset()
      const tl = gsap.timeline({ repeat: -1, repeatDelay: 0.6, paused: true })
      tl.call(reset)
        .set(pk, { opacity: 1, attr: { transform: 'translate(120 190)' } })
        .call(on('#n-lead'))
      move(tl, 'e1', 1.0, '#p-e1', '#n-planner')
      move(tl, 'e2', 0.8, '#p-e2', '#n-worker')
      move(tl, 'e3', 0.8, '#p-e3', '#n-verifier')
      tl.call(on('#n-verifier', 'fail')).to({}, { duration: 0.5 })
      tl.set(retryLbl, { opacity: 1 }).from(retryLbl, { y: 8, duration: 0.4 }, '<')
      tl.call(off('#n-verifier', 'on'))
      move(tl, 'retry', 1.4, '#p-retry', '#n-worker', 'amber')
      tl.call(off('#n-verifier', 'fail')).call(off('#p-e3', 'on'))
      move(tl, 'e3', 0.8, '#p-e3', '#n-verifier')
      move(tl, 'ret', 1.8, '#p-ret', '#n-lead')
      tl.fromTo(stamp, { opacity: 0, scale: 0.2, rotation: -18, transformOrigin: '50% 50%' },
        { opacity: 1, scale: 1, rotation: -5, duration: 0.7, ease: 'back.out(3)' })
        .to({}, { duration: 2.2 })
        .to([pk, stamp], { opacity: 0, duration: 0.5 })

      const st = ScrollTrigger.create({
        trigger: root.current, start: 'top 85%', end: 'bottom 5%',
        onToggle: (s) => (s.isActive ? tl.play() : tl.pause()),
      })
      return () => st.kill()
    },
    { scope: root },
  )

  return (
    <section id="loop" ref={root} aria-labelledby="loop-h" className="section">
      <div className="wrap">
        <p className="kicker">{graph.kicker}</p>
        <h2 id="loop-h" className="h2">{graph.title}</h2>
        <p className="mt-5 max-w-2xl text-muted">{graph.lead}</p>

        <div className="card relative mt-10 overflow-x-auto p-4 sm:p-8 shadow-[0_0_120px_-40px_var(--color-glow)]">
          <span className="tag tag-amber absolute right-4 top-4">{EXAMPLE}</span>
          <svg viewBox="0 0 960 400" role="img" aria-labelledby="g-t g-d" className="mx-auto block min-w-[720px] w-full">
            <title id="g-t">{graph.title_svg}</title>
            <desc id="g-d">{graph.desc}</desc>
            <defs>
              <filter id="glow" x="-200%" y="-200%" width="500%" height="500%"><feGaussianBlur stdDeviation="7" /></filter>
              <marker id="arr" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
                <path d="M0,0 L10,5 L0,10 z" fill="context-stroke" />
              </marker>
            </defs>

            <path className="edge on" id="p-ret" d={P.ret} markerEnd="url(#arr)" />
            <path className="edge on" id="p-e1" d={P.e1} markerEnd="url(#arr)" strokeDasharray="7 7" />
            <path className="edge on" id="p-e2" d={P.e2} markerEnd="url(#arr)" />
            <path className="edge on" id="p-e3" d={P.e3} markerEnd="url(#arr)" />
            <path className="edge on amber" id="p-retry" d={P.retry} markerEnd="url(#arr)" strokeDasharray="3 6" />

            <text x="240" y="160" textAnchor="middle" className="lbl">{graph.when}</text>
            <text id="retry-lbl" x="720" y="52" className="lbl amber-t" textAnchor="middle">{graph.retry}</text>

            {nodes.map((n) => (
              <g key={n.id} id={`n-${n.id}`} className="node on">
                <rect x={n.x - 75} y={Y - 32} width="150" height="64" rx="16" />
                <text x={n.x} y={Y + 6} textAnchor="middle" className="nt">{n.label}</text>
              </g>
            ))}

            <g id="stamp" transform="translate(480 262)" style={{ transformBox: 'fill-box', transformOrigin: 'center' }}>
              <rect x="-92" y="-24" width="184" height="48" rx="10" className="stamp" />
              <text x="0" y="8" textAnchor="middle" className="stamp-t">{`\u2713 ${graph.verified}`}</text>
            </g>

            <g id="packet" opacity="0" aria-hidden>
              <circle r="18" fill="#8b7cff" filter="url(#glow)" />
              <circle r="9" fill="#8b7cff" />
              <circle r="4" fill="#fff" />
            </g>
          </svg>
          <style>{`
            #loop .edge{fill:none;stroke:#2a3042;stroke-width:2.5;transition:stroke .4s,filter .4s}
            #loop .edge.on{stroke:#7cf0d4;filter:drop-shadow(0 0 5px #7cf0d4aa)}
            #loop .edge.on.amber{stroke:#ffb454;filter:drop-shadow(0 0 5px #ffb454aa)}
            #loop .node rect{fill:#0e1118;stroke:#2a3042;stroke-width:2;transition:stroke .4s,fill .4s,filter .4s}
            #loop .node.on rect{stroke:#7cf0d4;fill:#10201f;filter:drop-shadow(0 0 12px #7cf0d455)}
            #loop .node.amber rect{stroke:#ffb454;fill:#241b0e}
            #loop .node.fail rect{stroke:#ff7a7a;fill:#241214;filter:drop-shadow(0 0 12px #ff7a7a66)}
            #loop .nt{fill:#e8ebf2;font:600 22px var(--font-sans)}
            #loop .lbl{fill:#9aa3b5;font:500 14px var(--font-mono)}
            #loop .amber-t{fill:#ffb454}
            #loop .stamp{fill:#7cf0d41a;stroke:#7cf0d4;stroke-width:2.5;stroke-dasharray:8 4}
            #loop .stamp-t{fill:#7cf0d4;font:700 24px var(--font-mono);letter-spacing:.06em}
          `}</style>
        </div>

        <ul className="sr-only">
          {graph.alt.map((t) => <li key={t}>{t}</li>)}
        </ul>
        <ul className="m-0 mt-8 grid list-none gap-4 p-0 sm:grid-cols-2 lg:grid-cols-4">
          {graph.roles.map(([n, d]) => (
            <li key={n} className="card p-5">
              <h3 className="m-0 text-lg font-semibold">{n}</h3>
              <p className="mb-0 mt-2 text-sm text-muted">{d}</p>
            </li>
          ))}
        </ul>
      </div>
    </section>
  )
}
