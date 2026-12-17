import { useRef, useState } from 'react'
import { gsap, useGSAP, reduced } from '../lib/motion'
import { install, INSTALL, RELEASES } from '../content'

export default function Install() {
  const root = useRef<HTMLElement>(null)
  const code = useRef<HTMLElement>(null)
  const [msg, setMsg] = useState('')

  useGSAP(
    () => {
      if (reduced) return
      gsap.from('.ins', { y: 30, opacity: 0, stagger: 0.1, duration: 0.8, ease: 'power3.out',
        scrollTrigger: { trigger: root.current, start: 'top 75%' } })
    },
    { scope: root },
  )

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(INSTALL)
      setMsg(install.copied)
    } catch {
      setMsg(install.selected)
      // Fallback: select the text so the visitor can press the copy shortcut.
      const el = code.current
      if (el) {
        const r = document.createRange()
        r.selectNodeContents(el)
        const s = window.getSelection()
        s?.removeAllRanges()
        s?.addRange(r)
      }
    }
    window.setTimeout(() => setMsg(''), 2000)
  }

  return (
    <section id="install" ref={root} aria-labelledby="install-h" className="section">
      <div className="wrap">
        <p className="kicker ins">{install.kicker}</p>
        <h2 id="install-h" className="h2 ins">{install.title}</h2>
        <p className="ins mt-6 max-w-2xl text-muted">{install.step1}</p>
        <div className="ins card mt-6 flex items-center justify-between gap-4 p-5 shadow-[0_0_80px_-30px_var(--color-glow)]">
          <pre className="m-0 overflow-x-auto font-mono text-base sm:text-xl"><span className="text-muted select-none">$ </span><code ref={code}>{INSTALL}</code></pre>
          <button type="button" className="btn btn-primary shrink-0" onClick={copy} aria-label={install.copy}>
            Copy
          </button>
        </div>
        <p className="sr-only" role="status" aria-live="polite">{msg}</p>
        <p aria-hidden className="mono mt-2 h-5 text-sm text-accent">{msg}</p>
        <p className="ins mt-2 text-muted">{install.note}</p>
        <ul className="ins mt-8 grid list-none gap-3 p-0 md:grid-cols-2">
          {install.more.map(([cmd, why]) => (
            <li key={cmd} className="card p-4">
              <code className="mono text-sm text-ink">{cmd}</code>
              <div className="text-sm text-muted">{why}</div>
            </li>
          ))}
        </ul>
        <p className="ins mt-8"><a className="btn btn-ghost" href={RELEASES}>{install.releases}</a></p>
      </div>
    </section>
  )
}
