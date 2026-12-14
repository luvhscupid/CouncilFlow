import { useRef } from 'react'
import { gsap, useGSAP, reduced } from '../lib/motion'
import { story, EXAMPLE, type Line } from '../content'

const tone: Record<string, string> = {
  ok: 'text-accent',
  bad: 'text-fail',
  dim: 'text-muted',
  hi: 'text-ink font-semibold',
  add: 'text-accent bg-accent/10',
  del: 'text-fail bg-fail/10',
}
const Panel = ({ lines }: { lines: Line[] }) => (
  <pre className="m-0 overflow-x-auto font-mono text-[0.8rem] leading-7 sm:text-sm">
    {lines.map((l, i) => (
      <div key={i} className={`pl whitespace-pre ${l.c ? tone[l.c] : 'text-ink/85'}`}>{l.t}</div>
    ))}
  </pre>
)

export default function Story() {
  const root = useRef<HTMLElement>(null)
  const pin = useRef<HTMLDivElement>(null)
  const n = story.steps.length

  useGSAP(
    () => {
      if (reduced) return
      const panels = gsap.utils.toArray<HTMLElement>('.sp-panel')
      const items = gsap.utils.toArray<HTMLElement>('.sp-item')
      gsap.set(panels.slice(1), { opacity: 0, y: 30 })
      gsap.set(items.slice(1), { opacity: 0.6 })
      gsap.set(items[0], { x: 10 })
      const tl = gsap.timeline({
        defaults: { ease: 'power2.out' },
        scrollTrigger: { trigger: pin.current, start: 'top top', end: `+=${n * 75}%`, pin: true, scrub: 0.6, anticipatePin: 1 },
      })
      tl.to('.sp-bar', { scaleY: 1, ease: 'none', duration: n }, 0)
      for (let i = 1; i < n; i++) {
        tl.to(panels[i - 1], { opacity: 0, y: -30, duration: 0.25 }, i - 0.25)
          .to(items[i - 1], { opacity: 0.6, x: 0, duration: 0.25 }, i - 0.25)
          .to(panels[i], { opacity: 1, y: 0, duration: 0.3 }, i)
          .to(items[i], { opacity: 1, x: 10, duration: 0.3 }, i)
          .from(panels[i].querySelectorAll('.pl'), { x: -14, opacity: 0, stagger: 0.04, duration: 0.25 }, i + 0.05)
      }
      tl.to({}, { duration: 0.6 }, n - 0.6)
    },
    { scope: root },
  )

  return (
    <section id="story" ref={root} aria-labelledby="story-h" className="relative">
      <div ref={pin} className={`wrap ${reduced ? 'section' : 'flex min-h-screen flex-col justify-center pb-10 pt-24'}`}>
        <p className="kicker">{story.kicker}</p>
        <h2 id="story-h" className="h2">{story.title}</h2>

        {reduced ? (
          <ol className="m-0 mt-10 grid list-none gap-5 p-0">
            {story.steps.map((s, i) => (
              <li key={s.name} className="card p-6">
                <h3 className="m-0 mb-1 text-xl font-semibold">{i + 1}. {s.name} <span className="tag tag-amber ml-2 align-middle">{EXAMPLE}</span></h3>
                <p className="mb-4 mt-0 text-muted">{s.body}</p>
                <Panel lines={s.lines} />
              </li>
            ))}
          </ol>
        ) : (
          <div className="mt-8 grid items-stretch gap-6 lg:grid-cols-[18rem_1fr]">
            <div className="relative pl-5">
              <div className="absolute bottom-0 left-0 top-0 w-px bg-ink/15" aria-hidden>
                <div className="sp-bar h-full w-px origin-top bg-accent" style={{ transform: 'scaleY(0)' }} />
              </div>
              <ol className="m-0 grid list-none gap-3 p-0">
                {story.steps.map((s, i) => (
                  <li key={s.name} className="sp-item flex items-center gap-3 text-lg font-semibold">
                    <span className="mono grid h-7 w-7 place-items-center rounded-full border border-accent/60 text-xs text-accent">{i + 1}</span>
                    {s.name}
                  </li>
                ))}
              </ol>
            </div>
            <div className="relative min-h-[21rem]">
              {story.steps.map((s, i) => (
                <article key={s.name} className="sp-panel card absolute inset-0 flex flex-col p-6" aria-label={`Step ${i + 1}: ${s.name}`}>
                  <div className="mb-3 flex items-start justify-between gap-3">
                    <p className="m-0 max-w-md text-muted">{s.body}</p>
                    <span className="tag tag-amber shrink-0">{EXAMPLE}</span>
                  </div>
                  <Panel lines={s.lines} />
                </article>
              ))}
            </div>
          </div>
        )}
      </div>
    </section>
  )
}
