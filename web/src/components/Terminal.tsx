import { useRef } from 'react'
import { gsap, useGSAP, reduced } from '../lib/motion'
import { terminal, hero, EXAMPLE } from '../content'

const rows = [{ tag: '$', text: terminal.cmd, tone: 'cmd' }, ...terminal.lines]
const total = rows.reduce((n, r) => n + r.text.length, 0)

export default function Terminal() {
  const root = useRef<HTMLDivElement>(null)
  const spans = useRef<(HTMLSpanElement | null)[]>([])

  useGSAP(
    () => {
      if (reduced) return
      const p = { n: 0 }
      const paint = () => {
        let left = Math.floor(p.n)
        rows.forEach((r, i) => {
          const take = Math.max(0, Math.min(r.text.length, left))
          left -= r.text.length
          const el = spans.current[i]
          if (el) el.textContent = r.text.slice(0, take)
        })
      }
      paint()
      gsap.to(p, { n: total, duration: 4.2, delay: 1.4, ease: 'none', onUpdate: paint })
    },
    { scope: root },
  )

  const full = rows.map((r) => `${r.tag} ${r.text}`).join('. ')
  return (
    <div ref={root} className="card relative w-full max-w-xl overflow-hidden shadow-[0_30px_120px_-30px_var(--color-glow)]">
      <div className="flex items-center justify-between border-b border-ink/10 px-4 py-2.5">
        <span className="flex gap-1.5" aria-hidden>
          <i className="h-2.5 w-2.5 rounded-full bg-fail/80" /><i className="h-2.5 w-2.5 rounded-full bg-amber/80" /><i className="h-2.5 w-2.5 rounded-full bg-accent/80" />
        </span>
        <span className="mono text-xs text-muted">{hero.terminalTitle}</span>
        <span className="tag tag-amber">{EXAMPLE}</span>
      </div>
      <p className="sr-only">{full}</p>
      <pre aria-hidden className="m-0 min-h-[13.5rem] overflow-x-auto p-5 font-mono text-[0.82rem] leading-7 sm:text-sm">
        {rows.map((r, i) => (
          <div key={i} className="whitespace-pre-wrap">
            <span className="text-muted">{r.tag === '$' ? '$ ' : r.tag.padEnd(9)}</span>
            <span ref={(el) => { spans.current[i] = el }} className={r.tone === 'ok' ? 'font-semibold text-accent' : r.tone === 'cmd' ? 'text-ink' : 'text-ink/85'}>{r.text}</span>
          </div>
        ))}
        <span className="caret" />
      </pre>
    </div>
  )
}
