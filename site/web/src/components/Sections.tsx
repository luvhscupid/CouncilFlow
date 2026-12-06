import { useState } from 'react'
import { capabilities, maturityLabel, evolution, useCases, faq, blob, REPO_URL, type Maturity } from '../content'
import CopyCommand from './CopyCommand'
import GitHub from './GitHub'

const Section = ({ id, title, lead, children }: { id: string; title: string; lead?: string; children: React.ReactNode }) => (
  <section id={id} aria-labelledby={`${id}-h`} className="border-t border-seam/60 py-20 md:py-28">
    <div className="mx-auto max-w-7xl px-5 md:px-10">
      <h2 id={`${id}-h`} className="text-4xl font-bold md:text-6xl">{title}</h2>
      {lead && <p className="measure mt-4 text-silver">{lead}</p>}
      {children}
    </div>
  </section>
)
const link = 'text-cyan underline decoration-cyan/40 underline-offset-4 hover:decoration-cyan'

export function Compare() {
  const rows: [string, string, string][] = [
    ['Who defines done', 'The same agent, in its head. It can drift as the work goes on.', 'The Lead writes criteria before any work starts. cf.py hashes them; every packet and retry must match.'],
    ['Who makes the change', 'The agent that will also judge it.', 'A fresh Worker per attempt that sees only its packet.'],
    ['Who checks it', 'The same context, with a test it chose.', 'cf.py reruns the commands, then a separate Verifier with no edit tools judges each criterion.'],
    ['Does the test mean anything', 'Unknown.', 'The mutation check reverts the change and reruns each command. If it still passes, the Verifier has to say why.'],
    ['What proves it', 'The agent\'s own summary.', 'Files in the run directory. "Verified" is re-derived from them, never taken from a claim.'],
    ['When it fails', 'You find out later.', 'FAIL comes with corrections, a fresh Worker retries, and after three attempts it escalates to you.'],
  ]
  return (
    <Section id="compare" title="Same task, different chain of custody" lead="CouncilFlow doesn't make the model smarter. It changes who is allowed to say a change is finished. No speed or cost comparison has been measured, so none is claimed.">
      <div className="mt-12 overflow-hidden rounded-2xl border border-seam">
        <div className="hidden grid-cols-[13rem_1fr_1fr] border-b border-seam bg-graphite/60 md:grid">
          <span />
          <p className="p-5 font-display text-xl font-bold text-silver">One agent, alone</p>
          <p className="border-l border-seam p-5 font-display text-xl font-bold">With CouncilFlow</p>
        </div>
        <dl>
          {rows.map(([k, a, b]) => (
            <div key={k} className="grid border-b border-seam last:border-0 md:grid-cols-[13rem_1fr_1fr]">
              <dt className="p-5 pb-0 font-semibold md:pb-5">{k}</dt>
              <dd className="p-5 pt-2 text-silver md:pt-5"><span className="text-sm text-silver/70 md:hidden">Alone: </span>{a}</dd>
              <dd className="border-cyan/50 p-5 pt-0 md:border-l md:border-seam md:pt-5"><span className="text-sm text-cyan md:hidden">CouncilFlow: </span>{b}</dd>
            </div>
          ))}
        </dl>
      </div>
    </Section>
  )
}

export function How() {
  const steps = [
    ['Pin', 'Lead', 'You describe the task. The Lead writes 2 to 6 observable criteria, usually with a command each, and pins them.'],
    ['Plan', 'Planner, when required', 'For bigger or less checkable work, a read-only Planner drafts the Worker packet and lists risks. Small command-checked tasks skip it.'],
    ['Build', 'Worker', 'A fresh Worker implements the pinned criteria and reports what it changed and ran. It cannot approve itself.'],
    ['Verify', 'Verifier', 'cf.py reruns the commands and the mutation check, then an independent Verifier judges each criterion with evidence.'],
    ['Finish or retry', 'Lead', 'PASS: end verified, if the run directory proves every step. FAIL: a fresh Worker retries with the same criteria, up to three attempts.'],
  ]
  return (
    <Section id="how" title="How it works" lead="The 2.x loop is fixed. The Lead runs it with one cf.py command per step, so it is hard to skip a step by accident.">
      <ol className="mt-14 grid gap-px overflow-hidden rounded-2xl border border-seam bg-seam md:grid-cols-5">
        {steps.map(([t, who, body], k) => (
          <li key={t} className="relative bg-obsidian p-6">
            <span className="font-display text-6xl font-extrabold text-seam" aria-hidden="true">{k + 1}</span>
            <h3 className="mt-4 text-2xl font-bold">{t}</h3>
            <p className="text-sm text-cyan">{who}</p>
            <p className="mt-3 text-silver">{body}</p>
          </li>
        ))}
      </ol>
    </Section>
  )
}

const dot: Record<Maturity, string> = { implemented: 'bg-cyan', experimental: 'bg-amber', planned: 'border border-silver' }

export function Capabilities() {
  const [filter, setFilter] = useState<Maturity | 'all'>('all')
  const shown = capabilities.filter((c) => filter === 'all' || c.maturity === filter)
  return (
    <Section id="capabilities" title="Capabilities, with their maturity" lead="Implemented means it is in the code with tests or a recorded run behind it. Experimental means it exists but has limited validation. Planned means it does not exist yet.">
      <div role="group" aria-label="Filter by maturity" className="mt-10 flex flex-wrap gap-2">
        {(['all', 'implemented', 'experimental', 'planned'] as const).map((m) => (
          <button key={m} onClick={() => setFilter(m)} aria-pressed={filter === m}
            className={`flex min-h-11 items-center gap-2 rounded-full border px-4 text-sm ${filter === m ? 'border-frost text-frost' : 'border-seam text-silver hover:text-frost'}`}>
            {m !== 'all' && <span aria-hidden="true" className={`size-2 rounded-full ${dot[m]}`} />}
            {m === 'all' ? 'All' : maturityLabel[m]} <span className="text-silver/70">{m === 'all' ? capabilities.length : capabilities.filter((c) => c.maturity === m).length}</span>
          </button>
        ))}
      </div>
      <ul className="mt-8 divide-y divide-seam border-y border-seam">
        {shown.map((c) => (
          <li key={c.name} className="grid grid-cols-1 items-baseline gap-2 py-5 md:grid-cols-[17rem_9rem_1fr] md:gap-6">
            <h3 className="font-sans text-lg font-semibold">{c.name}</h3>
            <p className="flex items-center gap-2 text-sm text-silver"><span aria-hidden="true" className={`size-2 rounded-full ${dot[c.maturity]}`} />{maturityLabel[c.maturity]}</p>
            <div>
              <p className="text-silver">{c.what}</p>
              <a href={blob(c.src)} className="mt-1 inline-block font-mono text-xs text-silver/80 hover:text-cyan">{c.src}</a>
            </div>
          </li>
        ))}
      </ul>
    </Section>
  )
}

export function Trust() {
  const verified = [
    'The pinned criteria still match the log.',
    'Attempts are contiguous, and each earlier one failed.',
    'The Worker\'s report is valid, and command-only tasks have a passing command check.',
    'A mutation check ran, and every command that did not discriminate carries a regression-guard reason.',
    'A Verifier dispatch is recorded, its file hashes still match, and a PASS echoes its nonce.',
    'Classification, preflight, the Planner gate, the role bundles and the model evidence all hold.',
  ]
  const limits = [
    'There is no cryptography or signing. The nonce correlates a verdict with a dispatch; it does not prove who wrote it.',
    'The Verifier shares your OS user and filesystem. "Never edits" is an instruction, not a sandbox.',
    'Criterion commands run unsandboxed with your privileges. Read them in the cf.py start output.',
    'The Lead is trusted. The gates catch mistakes, shortcuts and other roles, not a malicious Lead.',
  ]
  const basis = [['observed', 'seen by the Verifier this run'], ['inference', 'reasoned from what it observed'], ['missing', 'no evidence found'], ['contradictory', 'observations conflict'], ['unverified_claim', 'only someone else asserts it']]
  return (
    <Section id="trust" title="What verified means, and what it doesn't" lead="A run ends verified only when cf.py end re-derives it from the run directory. If anything is missing, the answer is no, not a softer yes.">
      <div className="mt-12 grid grid-cols-1 gap-12 lg:grid-cols-2">
        <div>
          <h3 className="text-2xl font-bold text-violet">Required for verified</h3>
          <ul className="mt-5 space-y-3">{verified.map((v) => <li key={v} className="flex gap-3"><span aria-hidden="true" className="mt-2.5 h-px w-4 shrink-0 bg-violet" /><span className="text-silver">{v}</span></li>)}</ul>
          <h3 className="mt-12 text-2xl font-bold">Every result states its basis</h3>
          <p className="mt-3 text-silver">A PASS may rest only on the first two. The other three can only accompany FAIL or unverified, so a pass built on a missing or merely claimed fact is rejected.</p>
          <dl className="mt-5 grid gap-x-6 gap-y-2 sm:grid-cols-[auto_1fr]">
            {basis.map(([k, v], i) => <div key={k} className="contents"><dt className={`font-mono text-sm ${i < 2 ? 'text-violet' : 'text-coral'}`}>{k}</dt><dd className="text-silver">{v}</dd></div>)}
          </dl>
        </div>
        <div>
          <h3 className="text-2xl font-bold text-coral">When it fails</h3>
          <p className="mt-4 text-silver">A FAIL must list corrections and can never be re-rolled into a PASS. If an invalid verdict claimed FAIL, every re-dispatch of that attempt is locked to FAIL. A fresh Worker retries with the same criteria and the prior failure. After three failed attempts the run escalates to you with every record kept.</p>
          <h3 className="mt-12 text-2xl font-bold">When information is unavailable</h3>
          <p className="mt-4 text-silver">Unknown stays unknown. Without Claude Code's debug log, whether a skill loaded and which model ran are recorded as unverified. A missing tool log never blocks completion, and no event is ever manufactured to fill a gap.</p>
          <h3 className="mt-12 text-2xl font-bold">What is not enforced</h3>
          <ul className="mt-5 space-y-3">{limits.map((v) => <li key={v} className="flex gap-3"><span aria-hidden="true" className="mt-2.5 h-px w-4 shrink-0 bg-coral" /><span className="text-silver">{v}</span></li>)}</ul>
          <a href={blob('docs/councilflow-2.0.md')} className={`mt-6 inline-flex min-h-11 items-center ${link}`}>Read the trust boundaries in the 2.x contract</a>
        </div>
      </div>
    </Section>
  )
}

function Chain({ items, accent }: { items: string[]; accent: string }) {
  return (
    <ol className="mt-5 flex flex-wrap items-center gap-y-2 text-sm" aria-label="Role order">
      {items.map((r, k) => (
        <li key={k} className="flex items-center">
          <span className={`rounded-md border px-2.5 py-1 ${r === 'Owner' ? 'border-seam text-silver' : accent}`}>{r}</span>
          {k < items.length - 1 && <span aria-hidden="true" className="mx-1.5 h-px w-3 bg-seam" />}
        </li>
      ))}
    </ol>
  )
}

export function Evolution() {
  const { v1, v2, why, timeline } = evolution
  return (
    <Section id="evolution" title="From v1 to 2.x" lead="Two lines exist side by side. v1 is frozen and still installable for Codex. 2.x is the current line for Claude Code, and it reuses v1's router package.">
      <div className="mt-12 grid grid-cols-1 gap-6 lg:grid-cols-2">
        {[{ v: v1, accent: 'border-silver/40 text-silver', tone: 'text-silver' }, { v: v2, accent: 'border-cyan/60 text-frost', tone: 'text-cyan' }].map(({ v, accent, tone }) => (
          <article key={v.title} className="rounded-2xl border border-seam p-6 md:p-8">
            <h3 className="text-3xl font-bold">{v.title}</h3>
            <p className={`mt-1 text-sm ${tone}`}>{v.status}</p>
            <p className="mt-4 font-mono text-sm text-silver">{v.invoke}</p>
            <Chain items={v.chain} accent={accent} />
            <ul className="mt-6 space-y-2 text-silver">{v.notes.map((n) => <li key={n}>{n}</li>)}</ul>
          </article>
        ))}
      </div>
      <h3 className="mt-16 text-2xl font-bold">Why it changed</h3>
      <p className="measure mt-2 text-silver">From the 1.x assessment in the archived 2.0 design notes.</p>
      <dl className="mt-6 divide-y divide-seam border-y border-seam">
        {why.map(([was, now]) => (
          <div key={was} className="grid grid-cols-1 gap-2 py-4 md:grid-cols-2 md:gap-8">
            <dt className="text-silver"><span className="sr-only">In v1: </span>{was}</dt>
            <dd><span className="sr-only">In 2.x: </span>{now}</dd>
          </div>
        ))}
      </dl>
      <ol className="mt-12 grid grid-cols-1 gap-6 md:grid-cols-4">
        {timeline.map((t) => (
          <li key={t.date} className="border-t-2 border-violet/60 pt-4">
            <time className="font-mono text-sm text-violet">{t.date}</time>
            <p className="mt-2 text-silver">{t.label}</p>
          </li>
        ))}
      </ol>
    </Section>
  )
}

export function UseCases() {
  return (
    <Section id="use-cases" title="Where it fits" lead="Three of these are tasks CouncilFlow has actually run, with records in the repository. The others describe the intended use; they are not customer stories.">
      <ul className="mt-12 divide-y divide-seam border-y border-seam">
        {useCases.map((u) => (
          <li key={u.title} className="grid grid-cols-1 gap-3 py-7 md:grid-cols-[1fr_1.3fr_12rem] md:gap-8">
            <h3 className="font-sans text-xl font-semibold">{u.title}</h3>
            <p className="text-silver">{u.body}</p>
            <p className="text-sm">{u.evidence ? <a href={blob(u.evidence)} className="flex items-center gap-2 text-violet hover:underline"><span aria-hidden="true" className="size-2 rounded-full bg-violet" />{u.who}</a> : <span className="text-silver">For: {u.who}</span>}</p>
          </li>
        ))}
      </ul>
    </Section>
  )
}

export function Start() {
  return (
    <Section id="start" title="Getting started" lead="CouncilFlow 2.x runs inside Claude Code. These commands load it for the current session only; nothing global is changed.">
      <div className="mt-12 grid grid-cols-1 gap-12 lg:grid-cols-[1.3fr_1fr]">
        <ol className="space-y-8">
          <li><h3 className="font-sans text-lg font-semibold">1. Get the repository</h3><div className="mt-3"><CopyCommand cmd={`git clone ${REPO_URL}.git && cd CouncilFlow`} /></div></li>
          <li><h3 className="font-sans text-lg font-semibold">2. Check the setup</h3><div className="mt-3"><CopyCommand cmd="python plugins/councilflow/skills/flow/scripts/cf.py doctor" note="Checks Python 3.10+, the router config and that every agent file matches the capability registry." /></div></li>
          <li><h3 className="font-sans text-lg font-semibold">3. Start Claude Code with the plugin</h3><div className="mt-3"><CopyCommand cmd="claude --plugin-dir plugins/councilflow" /></div></li>
          <li><h3 className="font-sans text-lg font-semibold">4. Give it a task</h3><div className="mt-3"><CopyCommand prompt=">" cmd="/councilflow:flow fix the failing date parser test" note="Typed inside Claude Code, not in your shell." /></div></li>
        </ol>
        <div className="space-y-8">
          <div>
            <h3 className="text-2xl font-bold">Before your first run</h3>
            <p className="mt-3 text-silver">Preflight stops the run if a mandatory service is down: Headroom over MCP, the Aurelio semantic router and Codebase Memory MCP. Each role also needs the methodology skills its bundle lists. <code className="font-mono text-sm">cf.py capabilities</code> shows the real state of each one.</p>
          </div>
          <div>
            <h3 className="text-2xl font-bold">In another repository</h3>
            <p className="mt-3 text-silver">Extract <code className="font-mono text-sm">dist/councilflow-claude-plugin.zip</code>, then start Claude Code there with <code className="font-mono text-sm">claude --plugin-dir &lt;that directory&gt;</code>.</p>
          </div>
          <div>
            <h3 className="text-2xl font-bold">Vague request?</h3>
            <p className="mt-3 text-silver"><code className="font-mono text-sm">/councilflow:brief &lt;request&gt;</code> drafts an objective and criteria JSON without starting a run. It is on the 2.2 branch, not yet on main.</p>
          </div>
          <div>
            <h3 className="text-2xl font-bold">Using Codex?</h3>
            <p className="mt-3 text-silver">Codex has the frozen v1 skill, <code className="font-mono text-sm">$council-flow</code>. See the v1 section of the <a href={blob('README.md')} className={link}>README</a>.</p>
          </div>
        </div>
      </div>
    </Section>
  )
}

export function Community() {
  const links = [
    ['Repository', REPO_URL],
    ['Issues', `${REPO_URL}/issues`],
    ['2.x contract', blob('docs/councilflow-2.0.md')],
    ['Project rules for contributors (CLAUDE.md)', blob('CLAUDE.md')],
    ['Release notes and checks (RELEASE.md)', blob('RELEASE.md')],
    ['License (MIT)', blob('LICENSE')],
  ]
  return (
    <Section id="community" title="Open source, in the open" lead="Everything on this page links back to a file you can read. Bugs and ideas go to GitHub issues; changes go through pull requests.">
      <div className="mt-12 grid grid-cols-1 gap-10 lg:grid-cols-[1.4fr_1fr]">
        <GitHub />
        <div>
          <ul className="divide-y divide-seam border-y border-seam">
            {links.map(([l, h]) => <li key={l}><a href={h} className="flex min-h-14 items-center justify-between gap-4 hover:text-cyan">{l}<span aria-hidden="true" className="text-silver">↗</span></a></li>)}
          </ul>
          <p className="mt-6 text-silver">There is no CONTRIBUTING guide yet. Run the tests before opening a pull request:</p>
          <div className="mt-3"><CopyCommand cmd="python -m unittest discover -s tests -v" /></div>
        </div>
      </div>
    </Section>
  )
}

export function FAQ() {
  return (
    <Section id="faq" title="Questions">
      <div className="mt-10 divide-y divide-seam border-y border-seam">
        {faq.map((f) => (
          <details key={f.q} className="group">
            <summary className="flex min-h-16 cursor-pointer list-none items-center justify-between gap-4 py-4 text-lg font-semibold [&::-webkit-details-marker]:hidden">
              {f.q}
              <span aria-hidden="true" className="relative size-4 shrink-0 before:absolute before:inset-x-0 before:top-1/2 before:h-px before:bg-silver after:absolute after:inset-y-0 after:left-1/2 after:w-px after:bg-silver after:transition-transform group-open:after:scale-y-0" />
            </summary>
            <p className="measure pb-6 text-silver">{f.a}</p>
          </details>
        ))}
      </div>
    </Section>
  )
}

export function Footer() {
  return (
    <footer className="border-t border-seam py-12">
      <div className="mx-auto flex max-w-7xl flex-wrap items-end justify-between gap-6 px-5 md:px-10">
        <div>
          <p className="font-display text-3xl font-extrabold">Done means checked.</p>
          <p className="mt-2 text-sm text-silver">CouncilFlow is MIT licensed. This site is not part of the plugin or its release archives.</p>
        </div>
        <a href="#top" className="min-h-11 content-center text-sm text-silver hover:text-frost">Back to top</a>
      </div>
    </footer>
  )
}
