import { useEffect, useState } from 'react'
import { REPO, REPO_URL } from '../content'

type Repo = { stargazers_count: number; forks_count: number; open_issues_count: number; pushed_at: string; license: { spdx_id: string } | null; default_branch: string }
type Commit = { sha: string; html_url: string; commit: { message: string; author: { date: string } } }
type Data = { repo: Repo; commits: Commit[]; releases: { name: string; tag_name: string; html_url: string }[] }
type State = { kind: 'loading' } | { kind: 'ok'; data: Data } | { kind: 'error'; message: string }

const API = `https://api.github.com/repos/${REPO}`
const KEY = 'cf-gh-v1'
const day = (iso: string) => new Date(iso).toLocaleDateString('en', { year: 'numeric', month: 'short', day: 'numeric' })

async function get<T>(url: string): Promise<T> {
  const r = await fetch(url, { headers: { Accept: 'application/vnd.github+json' } })
  if (r.status === 403 || r.status === 429) {
    const reset = Number(r.headers.get('x-ratelimit-reset'))
    throw new Error(`GitHub's rate limit for unauthenticated visitors was reached${reset ? `; it resets at ${new Date(reset * 1000).toLocaleTimeString()}` : ''}.`)
  }
  if (!r.ok) throw new Error(`GitHub answered ${r.status}.`)
  return r.json()
}

export default function GitHub() {
  const [s, setS] = useState<State>({ kind: 'loading' })
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    // Cache for 10 minutes so reloads don't spend the 60-requests-per-hour anonymous limit.
    const cached = sessionStorage.getItem(KEY)
    if (cached) {
      const { at, data } = JSON.parse(cached)
      if (Date.now() - at < 600_000) { setS({ kind: 'ok', data }); return }
    }
    let live = true
    setS({ kind: 'loading' })
    Promise.all([get<Repo>(API), get<Commit[]>(`${API}/commits?per_page=5`), get<Data['releases']>(`${API}/releases?per_page=3`)])
      .then(([repo, commits, releases]) => {
        const data = { repo, commits, releases }
        sessionStorage.setItem(KEY, JSON.stringify({ at: Date.now(), data }))
        if (live) setS({ kind: 'ok', data })
      })
      .catch((e: Error) => live && setS({ kind: 'error', message: e.message === 'Failed to fetch' ? 'GitHub could not be reached from this browser.' : e.message }))
    return () => { live = false }
  }, [attempt])

  return (
    <div className="rounded-2xl border border-seam p-6 md:p-8" aria-live="polite" aria-busy={s.kind === 'loading'}>
      <p className="flex items-center gap-2 text-sm text-silver">
        <span aria-hidden="true" className={`size-2 rounded-full ${s.kind === 'ok' ? 'bg-cyan' : s.kind === 'error' ? 'bg-coral' : 'animate-pulse bg-silver'}`} />
        {s.kind === 'ok' ? 'Live from the GitHub API' : s.kind === 'error' ? 'Live data unavailable' : 'Loading from the GitHub API'}
      </p>

      {s.kind === 'loading' && <div className="mt-6 space-y-3" aria-hidden="true">{[0, 1, 2].map((k) => <div key={k} className="h-5 animate-pulse rounded bg-seam/60" />)}</div>}

      {s.kind === 'error' && (
        <div className="mt-4">
          <p className="text-silver">{s.message} No numbers are shown instead of real ones. The repository itself is one click away.</p>
          <button onClick={() => { sessionStorage.removeItem(KEY); setAttempt((n) => n + 1) }} className="mt-4 min-h-11 rounded-full border border-seam px-4 text-sm hover:border-silver">Try again</button>
        </div>
      )}

      {s.kind === 'ok' && (
        <>
          <dl className="mt-6 grid grid-cols-2 gap-x-6 gap-y-4 sm:grid-cols-4">
            {[
              ['Stars', s.data.repo.stargazers_count.toLocaleString('en')],
              ['Forks', s.data.repo.forks_count.toLocaleString('en')],
              ['Open issues and PRs', s.data.repo.open_issues_count.toLocaleString('en')],
              ['Last push', day(s.data.repo.pushed_at)],
            ].map(([k, v]) => <div key={k}><dt className="text-sm text-silver">{k}</dt><dd className="font-display text-2xl font-bold">{v}</dd></div>)}
          </dl>
          <h3 className="mt-8 font-sans text-sm font-semibold text-silver">Latest commits on {s.data.repo.default_branch}</h3>
          <ul className="mt-3 divide-y divide-seam">
            {s.data.commits.map((c) => (
              <li key={c.sha} className="flex gap-4 py-2.5">
                <a href={c.html_url} className="shrink-0 font-mono text-sm text-cyan hover:underline">{c.sha.slice(0, 7)}</a>
                <span className="min-w-0 truncate text-sm">{c.commit.message.split('\n')[0]}</span>
                <span className="ml-auto shrink-0 text-sm text-silver">{day(c.commit.author.date)}</span>
              </li>
            ))}
          </ul>
          <p className="mt-6 text-sm text-silver">
            {s.data.releases.length
              ? <>Latest release: <a className="text-cyan hover:underline" href={s.data.releases[0].html_url}>{s.data.releases[0].name || s.data.releases[0].tag_name}</a></>
              : <>No GitHub releases are published yet. The installable archives live in <a className="font-mono text-cyan hover:underline" href={`${REPO_URL}/tree/main/dist`}>dist/</a>.</>}
            {s.data.repo.license && <> License: {s.data.repo.license.spdx_id}.</>}
          </p>
        </>
      )}
    </div>
  )
}
