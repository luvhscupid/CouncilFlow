import { useState } from 'react'
import { archNodes, archEdges, blob, type ArchNode } from '../content'

const POS: Record<string, [number, number]> = {
  planner: [16, 13], worker: [50, 13], verifier: [84, 13],
  memory: [13, 45], lead: [50, 45], headroom: [87, 45],
  cf: [50, 70],
  rundir: [17, 91], registry: [50, 91], router: [83, 91],
}
const ring: Record<ArchNode['group'], string> = {
  role: 'border-cyan/70', helper: 'border-frost/70', state: 'border-violet/70', infra: 'border-silver/50 border-dashed',
}
const groupName: Record<ArchNode['group'], string> = { role: 'Role', helper: 'Helper', state: 'Record', infra: 'Service' }

export default function Architecture() {
  const [sel, setSel] = useState('lead')
  const [deep, setDeep] = useState(false)
  const node = archNodes.find((n) => n.id === sel)!
  const linked = new Set(archEdges.filter(([a, b]) => a === sel || b === sel).flatMap(([a, b]) => [a, b]))

  return (
    <section id="architecture" aria-labelledby="arch-h" className="border-t border-seam/60 py-20 md:py-28">
      <div className="mx-auto max-w-7xl px-5 md:px-10">
        <p className="text-sm text-silver">Describes 2.x on the councilflow-2.2-trust-upgrade branch</p>
        <h2 id="arch-h" className="mt-2 text-4xl font-bold md:text-6xl">Architecture</h2>
        <p className="measure mt-4 text-silver">Four roles, one helper script and a folder of files. There is no server, no daemon and no extra runtime: everything runs inside your Claude Code session with its own subagents.</p>

        <div className="mt-12 grid grid-cols-1 gap-8 lg:grid-cols-[1.4fr_1fr]">
          <div className="relative hidden aspect-[16/11] rounded-2xl border border-seam bg-graphite/40 md:block">
            <svg className="absolute inset-0 size-full" viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
              {archEdges.map(([a, b]) => {
                const on = a === sel || b === sel
                return <line key={a + b} x1={POS[a][0]} y1={POS[a][1]} x2={POS[b][0]} y2={POS[b][1]} vectorEffect="non-scaling-stroke"
                  stroke={on ? 'var(--color-cyan)' : 'var(--color-seam)'} strokeWidth={on ? 1.75 : 1} />
              })}
            </svg>
            {archEdges.filter(([a, b]) => a === sel || b === sel).map(([a, b, l]) => (
              <span key={l} aria-hidden="true" style={{ left: `${(POS[a][0] + POS[b][0]) / 2}%`, top: `${(POS[a][1] + POS[b][1]) / 2}%` }}
                className="absolute -translate-1/2 rounded bg-obsidian px-1.5 py-0.5 text-xs whitespace-nowrap text-cyan">{l}</span>
            ))}
            {archNodes.map((n) => (
              <button key={n.id} onClick={() => setSel(n.id)} aria-pressed={sel === n.id}
                style={{ left: `${POS[n.id][0]}%`, top: `${POS[n.id][1]}%` }}
                className={`absolute min-h-11 -translate-1/2 rounded-lg border bg-obsidian px-3 py-2 text-sm whitespace-nowrap transition-[opacity,box-shadow] ${ring[n.group]}
                  ${sel === n.id ? 'shadow-[0_0_28px_-6px_var(--color-cyan)] text-frost' : linked.has(n.id) ? 'text-frost' : 'text-silver opacity-70 hover:opacity-100'}`}>
                {n.name}
              </button>
            ))}
          </div>

          {/* Small screens: the same components as a list. */}
          <div role="group" aria-label="Components" className="flex flex-wrap gap-2 md:hidden">
            {archNodes.map((n) => (
              <button key={n.id} onClick={() => setSel(n.id)} aria-pressed={sel === n.id}
                className={`min-h-11 rounded-lg border px-3 text-sm ${ring[n.group]} ${sel === n.id ? 'bg-cyan/10 text-frost' : 'text-silver'}`}>{n.name}</button>
            ))}
          </div>

          <div className="rounded-2xl border border-seam p-6" aria-live="polite">
            <div className="flex items-center justify-between gap-3">
              <p className="text-sm text-silver">{groupName[node.group]}</p>
              <div role="group" aria-label="Detail level" className="flex rounded-full border border-seam p-1 text-sm">
                {['Plain', 'Technical'].map((l, k) => (
                  <button key={l} aria-pressed={deep === !!k} onClick={() => setDeep(!!k)}
                    className={`min-h-9 rounded-full px-3 ${deep === !!k ? 'bg-frost text-obsidian' : 'text-silver hover:text-frost'}`}>{l}</button>
                ))}
              </div>
            </div>
            <h3 className="mt-4 text-3xl font-bold">{node.name}</h3>
            <p className="mt-3 text-silver">{deep ? node.deep : node.plain}</p>
            <p className="mt-5 text-sm text-silver">Source: {node.path.includes('<') ? <code className="font-mono">{node.path}</code> : <a href={blob(node.path)} className="font-mono text-cyan underline decoration-cyan/40 underline-offset-4 hover:decoration-cyan">{node.path}</a>}</p>
            <ul className="mt-6 flex flex-wrap gap-x-5 gap-y-2 text-xs text-silver" aria-label="Legend">
              {(Object.keys(ring) as ArchNode['group'][]).map((g) => <li key={g} className="flex items-center gap-2"><span className={`inline-block h-3 w-5 rounded border ${ring[g]}`} />{groupName[g]}</li>)}
            </ul>
          </div>
        </div>
      </div>
    </section>
  )
}
