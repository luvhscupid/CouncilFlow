import { useState } from 'react'
import { tiers, blob } from '../content'

const roles = [
  { role: 'Lead', how: 'Static: sonnet / medium, from the flow skill\'s frontmatter.' },
  { role: 'Planner', how: 'Static: sonnet / high, from the agent frontmatter. It recommends a Worker tier but never picks its own grader.' },
  { role: 'Worker', how: 'The higher of the Planner\'s recommendation and the risk floor from the routes.json tag table and risk rules. Nothing in a packet can lower the floor; only the owner changes risk rules.' },
  { role: 'Verifier', how: 'The router\'s Verifier tier, otherwise the Worker\'s tier.' },
]

export default function Models() {
  const [pick, setPick] = useState(tiers[1].examples[0])
  const hit = tiers.find((t) => t.examples.includes(pick))!

  return (
    <section id="models" aria-labelledby="models-h" className="border-t border-seam/60 py-20 md:py-28">
      <div className="mx-auto grid max-w-7xl grid-cols-1 gap-12 px-5 md:px-10 lg:grid-cols-[1fr_1.3fr]">
        <div>
          <h2 id="models-h" className="text-4xl font-bold md:text-6xl">Model intelligence</h2>
          <p className="measure mt-4 text-silver">CouncilFlow does not bring its own models. It decides which of your host's model tiers each role gets, and records which model actually ran.</p>
          <dl className="mt-8 divide-y divide-seam border-y border-seam">
            {roles.map((r) => (
              <div key={r.role} className="grid grid-cols-1 gap-1 py-4 sm:grid-cols-[7rem_1fr]">
                <dt className="font-semibold">{r.role}</dt><dd className="text-silver">{r.how}</dd>
              </div>
            ))}
          </dl>
          <p className="measure mt-6 text-sm text-silver">
            The effective model is confirmed only from Claude Code's own debug log (<code className="font-mono">cf.py host-evidence</code>). In the recorded live runs every final Worker and Verifier ran on claude-sonnet-5-5. Without that log, the model stays unverified.
          </p>
        </div>

        <div>
          <h3 className="text-2xl font-bold">Try the router tiers</h3>
          <p className="mt-2 text-silver">Pick a description of the work. These are the example phrases shipped in <a href={blob('plugins/councilflow/skills/flow/routes.json')} className="font-mono text-cyan underline decoration-cyan/40 underline-offset-4">routes.json</a>.</p>
          <div role="group" aria-label="Work description" className="mt-5 flex flex-wrap gap-2">
            {tiers.flatMap((t) => t.examples).map((e) => (
              <button key={e} onClick={() => setPick(e)} aria-pressed={pick === e}
                className={`min-h-10 rounded-full border px-3 text-sm transition-colors ${pick === e ? 'border-cyan bg-cyan/10 text-frost' : 'border-seam text-silver hover:text-frost'}`}>{e}</button>
            ))}
          </div>
          <div className="mt-8 overflow-x-auto">
            <table className="w-full min-w-[30rem] text-left">
              <caption className="sr-only">Router tiers and the model each sets</caption>
              <thead className="text-sm text-silver"><tr><th className="py-2 font-normal">Tier</th><th className="py-2 font-normal">Worker floor</th><th className="py-2 font-normal">Verifier</th></tr></thead>
              <tbody>
                {tiers.map((t) => (
                  <tr key={t.name} aria-current={t === hit ? 'true' : undefined} className={`border-t border-seam transition-colors ${t === hit ? 'bg-cyan/10' : ''}`}>
                    <td className={`py-3 pl-2 font-mono text-sm ${t === hit ? 'text-cyan' : 'text-silver'}`}>{t.name}</td>
                    <td className="py-3">{t.worker}</td><td className="py-3">{t.verifier}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="mt-6 text-sm text-silver">
            This picker only looks up the shipped examples. The real floor comes from the same fixed table plus rules for sensitive paths and risk keywords, which can only raise it. A tag outside the table is an error, never a guess.
          </p>
        </div>
      </div>
    </section>
  )
}
