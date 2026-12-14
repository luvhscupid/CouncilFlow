# Spec: replace the live site with one static 3.0 page in `site/`

Owner decisions (from /cf:think, 2026-12-14): new root `site/`; single page; fresh minimal look; unknown/old URLs fall back to home; Worker may edit the wrangler.jsonc comment and the `.claude/CLAUDE.md` website sentence; link GitHub repo and Releases; 3.0 current, 3.1 modes labelled "coming in 3.1 (not released)". No deploy, push or merge.

## Steps for the Worker

### 1. `wrangler.jsonc` — replace the whole file with exactly:

```
// Cloudflare Workers Builds. `site/` is the 3.0 single static page (index.html + styles.css), served as static assets.
// Unknown paths (old /explainer, /web, /learn, /council*) fall back to the home page. The old site stays archived in lib/archive/v2/site.
// Mirrors what `wrangler deploy` auto-generated without a config; the `previews` block is required by `wrangler preview` on non-production branches.
{
  "name": "councilflow",
  "compatibility_date": "2026-12-01",
  "observability": { "enabled": true },
  "assets": { "directory": "site", "not_found_handling": "single-page-application" },
  "previews": {}
}
```

No `_redirects` file.

### 2. `.claude/CLAUDE.md` — edit only the website sentence (lines 13-14)

Keep the lead-in "reports, demos, experiments, archives)." and replace "The old website is archived, unmaintained, in `lib/archive/v2/site/` (it describes 2.x); root `wrangler.jsonc` still deploys it." with:

"The live website is the single static page in `site/`, deployed by root `wrangler.jsonc`. The old website stays archived, unmaintained, in `lib/archive/v2/site/` (it describes 2.x)."

Keep the line wrapping tidy and change nothing else.

### 3. `site/styles.css`

- Fonts: `system-ui, -apple-system, "Segoe UI", Roboto, sans-serif`; code: `ui-monospace, Consolas, monospace`.
- CSS variables for background, text, muted text, border and one accent (blue or teal). Light palette on `:root`, dark override in `@media (prefers-color-scheme: dark)`. Text, muted text and links at least 4.5:1 contrast in both.
- `@media (prefers-reduced-motion: reduce) { * { scroll-behavior: auto !important; transition: none !important; animation: none !important; } }`; no animations otherwise.
- Content max width about 46rem, padding, responsive grid for the four roles.
- Skip link off-screen, visible on `:focus`. `:focus-visible { outline: 3px solid var(--accent); outline-offset: 2px; }`.
- `pre`: border, `overflow-x: auto`, mono font.

### 4. `site/index.html`

`<!doctype html>`, `<html lang="en">`. Head:
- `<meta charset>`, viewport.
- `<title>CouncilFlow: an agent workflow skill, not a platform</title>`
- `<meta name="description" content="CouncilFlow is an installable workflow skill for AI coding agents: Lead, Planner, Worker and Verifier roles, with independent verification before a change is called done.">`
- `<link rel="canonical" href="https://councilflow.hit-bycupid.workers.dev/">`
- Open Graph: `og:type` website, `og:title`, `og:description`, `og:url` (same canonical URL).
- `<link rel="stylesheet" href="styles.css">`
- Inline SVG data-URI favicon `<link rel="icon" href="data:image/svg+xml,...">`.

No `<script>` anywhere; no external fonts, CDNs or analytics. Body: skip link `<a class="skip" href="#main">Skip to content</a>`, `<header>` with a nav of anchor links, `<main id="main">` with headed sections, `<footer>`.

Sections, in order:

1. **Hero.** H1 "A skill, not a platform". Paragraph from the README: AI coding agents tend to grade their own work. CouncilFlow is an installable agent workflow skill; every change goes through separate roles and is only called done when an independent check has real evidence. It uses your agent's own models, tools and subagents; it is not a standalone AI application, assistant, runtime, provider or service. Install line in `<code>`: `python <folder>/install.py`.
2. **The loop.** Inline `<svg role="img" aria-label="Loop diagram: Lead to Planner (when required) to Worker to Verifier and back to Lead">` with boxes and arrows using `currentColor`/CSS variables. Visible text: "Lead → Planner (when required) → Worker → Verifier → Lead". Caption: the Lead pins the acceptance criteria and has a Planner prepare the work when needed; a fresh Worker implements it; `cf check` reruns the criterion commands; an independent Verifier judges with real evidence.
3. **Four roles** (README table, verbatim):
   - Lead: the main session. Pins criteria, drives `cf`, dispatches every role, talks to you.
   - Planner: prepares the Worker's packet. Required when more than 3 files change or a criterion has no command.
   - Worker: a fresh instance per attempt. Implements the packet; never approves its own work.
   - Verifier: judges independently, with a one-time nonce that binds its verdict to that dispatch.
4. **Guarantees** (README claims only): `cf` is a small stdlib-Python state machine that records every step and refuses steps without evidence; `cf end --outcome verified` is refused unless the run folder proves every step; a missing tool pauses the run and you decide retry, skip or abort; a failed attempt retries up to three times, then escalates to you.
5. **Honest limits.** "The gates catch mistakes, stale records and skipped steps. They do not stop a malicious Lead; the trust boundaries are in the contract." Link `https://github.com/luvhscupid/CouncilFlow/blob/main/lib/docs/councilflow-3.0.md`. Also: not a standalone agent, runtime or SaaS.
6. **Install 3.0 (Claude Code)**, quoting the README: "From a release: download `councilflow-3.0.0.zip` and its `.sha256` from GitHub Releases, extract them to a folder you will keep, then run this inside your repository:" then `<pre><code>` containing exactly `python &lt;folder&gt;/install.py      # interview: skills per role, strictness, host files` (six spaces before `#`). Then: "From this checkout: `python src/install.py`. Then ask Claude Code `/councilflow <task>`. The installer puts the `cf` command in `~/.councilflow/cmd/`. Run `~/.councilflow/cmd/cf doctor` to check the install and `~/.councilflow/cmd/cf skills list` to see what each role gets."
7. **Host support.** Claude Code: supported. Codex adapter: experimental; no live run has ended `verified` yet.
8. **Coming in 3.1 (not released).** `/cf:think` (brainstorm, then save notes or write an executable spec), `/cf:exec <spec>` (runs a saved spec through the loop), `/cf:read <spec>` (independent review that ends `reviewed`, never `verified`). No install commands; state these are not available in 3.0.
9. **Footer.** Links `https://github.com/luvhscupid/CouncilFlow` and `https://github.com/luvhscupid/CouncilFlow/releases`. Note: "2.x (the `/councilflow:flow` plugin) is superseded and archived: git tags `v2-final` and `v2-layout-final`."

Do not touch `lib/archive/`. Do not commit, push or deploy.

### Self-checks

Run each criterion command from the repo root before reporting. Every `http(s)` link in `index.html` points only to `councilflow.hit-bycupid.workers.dev` or `github.com`.

```json cf-spec
{
  "schema": "cf3-spec-1",
  "task": "Replace the stale live site with a new single static 3.0 page in root site/ (index.html + styles.css), repoint wrangler.jsonc assets to site with not_found_handling single-page-application, and update the website sentences in .claude/CLAUDE.md. Do not touch lib/archive. No deploy, push or merge.",
  "workdir": ".",
  "criteria": [
    {"id": "AC1", "text": "site/index.html and site/styles.css exist and are non-empty", "command": "python -c \"import os,sys; sys.exit(0 if all(os.path.getsize(p)>200 for p in ('site/index.html','site/styles.css')) else 1)\""},
    {"id": "AC2", "text": "wrangler.jsonc (comments stripped) has assets.directory == 'site' and not_found_handling == 'single-page-application'", "command": "python -c \"import json,re,sys; t=open('wrangler.jsonc',encoding='utf-8').read(); t=re.sub(r'(?m)^\\s*//.*$','',t); a=json.loads(t)['assets']; sys.exit(0 if a.get('directory')=='site' and a.get('not_found_handling')=='single-page-application' else 1)\""},
    {"id": "AC3", "text": "index.html has lang, a skip link, meta description, Open Graph title and description, the canonical workers.dev URL and a labelled loop diagram", "command": "python -c \"import sys; t=open('site/index.html',encoding='utf-8').read(); k=['<html lang=','href=\\\"#main\\\"','name=\\\"description\\\"','property=\\\"og:title\\\"','property=\\\"og:description\\\"','https://councilflow.hit-bycupid.workers.dev/','aria-label=']; sys.exit(0 if all(x in t for x in k) else 1)\""},
    {"id": "AC4", "text": "index.html contains the exact install line, the experimental Codex note, the 3.1 section, both GitHub URLs and the archived 2.x tags", "command": "python -c \"import sys; t=open('site/index.html',encoding='utf-8').read(); k=['python &lt;folder&gt;/install.py      # interview: skills per role, strictness, host files','experimental','3.1','https://github.com/luvhscupid/CouncilFlow\\\"','https://github.com/luvhscupid/CouncilFlow/releases','v2-final','v2-layout-final']; sys.exit(0 if all(x in t for x in k) else 1)\""},
    {"id": "AC5", "text": "index.html loads nothing external: no script tags, no font or CDN hosts, no stylesheet other than styles.css", "command": "python -c \"import re,sys; t=open('site/index.html',encoding='utf-8').read(); bad=('<script' in t) or re.search(r'fonts\\.(googleapis|gstatic)|cdn|unpkg|jsdelivr|cdnjs',t,re.I) or re.search(r'<link[^>]+rel=.stylesheet[^>]+href=.https?:',t,re.I); sys.exit(1 if bad else 0)\""},
    {"id": "AC6", "text": "styles.css supports dark/light via prefers-color-scheme, honours prefers-reduced-motion and has a visible focus style", "command": "python -c \"import sys; t=open('site/styles.css',encoding='utf-8').read(); sys.exit(0 if all(x in t for x in ('prefers-color-scheme','prefers-reduced-motion','focus-visible')) else 1)\""},
    {"id": "AC7", "text": "Nothing under lib/archive is modified, deleted, staged or untracked. Text-only guard: the Verifier checks it by inspection with git diff -- lib/archive, git diff --cached -- lib/archive and git status -- lib/archive (a command would pass before the change too, so it cannot support verified)."},
    {"id": "AC8", "text": ".claude/CLAUDE.md says site/ is the live page deployed by wrangler.jsonc and the old site stays archived in lib/archive/v2/site", "command": "python -c \"import sys; t=open('.claude/CLAUDE.md',encoding='utf-8').read(); sys.exit(0 if '`site/`' in t and 'lib/archive/v2/site' in t and 'still deploys it' not in t else 1)\""}
  ],
  "writes": ["site/index.html", "site/styles.css", "wrangler.jsonc", ".claude/CLAUDE.md"],
  "skills": []
}
```
