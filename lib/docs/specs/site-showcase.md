# Spec: rework the CouncilFlow website ("The council convenes")

Owner decisions (from /cf:think, 2026-12-14):
- New React + TypeScript + Vite + Tailwind v4 + GSAP + Lenis single page, source in `web/`, with the build output committed into `site/`.
- Replace the current `site/` page and delete `lib/archive/v2/site/` (Owner-approved; recoverable from git tags `v2-final` and `v2-layout-final`).
- Label the 3.1 modes "coming in 3.1" and the demo content "example run".

Repo root: workdir `.`. **No commit, push, deploy or merge.** Do not ask questions: if something is unspecified, take the safest simplest option and record it in your notes.

## 0. Hard facts the Worker must know first

- **Writes are exact file paths.** The scope gate (`src/councilflow/gates.py` `scope()`) compares changed paths to the writes by exact string, so a directory entry does not cover its files. That is why:
  - the build output has fixed, unhashed filenames (section 3);
  - every tracked file deleted under `lib/archive/v2/site` is named in the writes.
  - If you need a file that is not listed, do not create it. Fold the code into a listed file.
- **Never touch the git index or HEAD.** Do not run `git rm`, `git add`, `git commit` or `git checkout`. The gate fails the run on `index_changed` or `head_moved`. Delete files with filesystem tools only (for example `rm -rf lib/archive/v2/site`).
- `site/` is currently untracked and holds `index.html` and `styles.css`. Read `site/index.html` BEFORE replacing it. It is your source for:
  - the real repo URL: `https://github.com/luvhscupid/CouncilFlow`;
  - the releases URL: `https://github.com/luvhscupid/CouncilFlow/releases`;
  - the honest-limits wording;
  - the install commands.
- Also read these before writing copy:
  - `README.md` (install section);
  - `lib/docs/councilflow-3.0.md`, to get run-folder artifact names right;
  - `lib/docs/councilflow-3.0/14-think-exec-read.md`, for the 3.1 modes.
- Real install facts:
  - `python <folder>/install.py` runs an interview: skills per role, strictness, host files.
  - From a checkout: `python src/install.py`.
  - Then ask Claude Code `/councilflow <task>`.
  - The installer puts `cf` in `~/.councilflow/cmd/`.
  - `~/.councilflow/cmd/cf doctor` checks the install.
  - `~/.councilflow/cmd/cf skills list` shows what each role gets.
- Toolchain: node v26, npm 11, no pnpm. Use `npm`. The website-stack starter folder does not exist. Scaffold from scratch.
- Skills: use the `website-stack` stack. Do not run the shadcn CLI. Add React Bits only if you copy a component's source by hand. Prefer writing your own small components.

## 1. Identity and truth rules (the site must obey them)

- CouncilFlow is an installable workflow skill for existing AI coding hosts. It uses the host's models, tools and subagents.
- Never call it a platform, agent, assistant, runtime or SaaS, except in a negation such as "not a platform". Use none of these words in code identifiers either (no `navigator.platform`).
- No invented numbers, benchmarks, percentages, testimonials, user, star or download counts, or speed claims.
- The CTA is install, never sign-up, pricing or trial.
- Every terminal, graph, tree or run demo carries the visible label "example run".
- Codex is labeled "experimental": no live run has ended `verified` yet.
- The think, exec and read modes are labeled "coming in 3.1". Do not present them as installed.
- Honest-limits strip:
  - the gates catch mistakes, stale records and skipped steps;
  - they do not stop a malicious Lead;
  - Codex is experimental;
  - link to the trust boundaries in `lib/docs/councilflow-3.0.md` on GitHub.
- All user-visible copy lives in ONE file, `web/src/content.ts`, as plain strings. Components import their copy from it.
  - The headline is the single string `Your agent stops grading its own homework.` Split it at runtime for animation. Never store it split.
  - The install command is the single string `python <folder>/install.py`.

## 2. Design brief

**Look.** Dark cinematic, `color-scheme: dark` only.

**Palette.** All text must reach at least 4.5:1 contrast on the background.

| Role | Value |
|---|---|
| Background | `#07080c` |
| Surface | `#0e1118` |
| Ink | `#e8ebf2` |
| Muted | `#9aa3b5` |
| Accent (verified) | `#7cf0d4` |
| Retry amber | `#ffb454` |
| Fail | `#ff7a7a` |
| Packet glow | violet `#8b7cff` |

**Fonts.** System stacks only, with no font files and no external hosts:
- sans: `ui-sans-serif, system-ui, -apple-system, "Segoe UI", Roboto, sans-serif`
- mono: `ui-monospace, "Cascadia Code", Menlo, Consolas, monospace`

**Layout.** One page. Sections in this order, each with an `id` anchor:
1. Sticky Nav: text wordmark "CouncilFlow", links to Install and GitHub.
2. Hero.
3. The loop graph.
4. Pinned story.
5. Without vs with.
6. What you get (bento).
7. Evidence tree.
8. Hosts and "coming in 3.1" modes.
9. Honest limits.
10. Install.
11. Footer: GitHub repo and Releases links.

**Accessibility basics.**
- A skip link is the first focusable element, text "Skip to content", targeting `<main id="content">`.
- `:focus-visible` rings on every interactive element.
- Real h1/h2 in order; landmarks `header`, `main`, `footer`.

### Sections

1. **Hero.**
   - The h1 headline is revealed with GSAP by splitting the single string into words at runtime.
   - Subline: a workflow skill for your existing coding agent; a change is "done" only when an independent check has real evidence.
   - Terminal card labeled "example run". It types `/councilflow` plus a short task, then prints 3-4 plausible lines (stages starting, ending on `verified`). No numbers.
   - `ParticleField` sits behind the hero only.

2. **Loop graph (`CouncilGraph.tsx`), inline SVG.**
   - Path: Lead -> Planner (dashed edge, label "when required") -> Worker -> Verifier -> back to Lead.
   - A glowing packet (a circle with a blur filter) travels the edges on a looping GSAP timeline.
   - Fail loop: the packet goes Verifier -> Worker with the label "retry 1/3", passes through again, then a "verified" stamp pops in.
   - The SVG has `role="img"`, `<title>` and `<desc>`.
   - A visually hidden prose list gives the text alternative: Lead dispatches every role; Planner when required; Worker implements; Verifier independently checks; a failed check sends work back to the Worker, up to 3 retries.
   - Reduced motion: the final static state (all nodes lit, "verified" visible, no packet).

3. **Pinned story (`Story.tsx`).** A ScrollTrigger-pinned section with 5 steps, each swapping a panel and highlighting a stage:

   | Step | Panel content |
   |---|---|
   | 1. Pinned criteria | 2-3 example criteria, each with a command |
   | 2. Packet | example packet: writes, instructions |
   | 3. Worker diff | a small example diff |
   | 4. Check run | the command run and its exit code |
   | 5. Verifier verdict | outcome and per-criterion results |

   - Panels are labeled "example run".
   - Reduced motion: no pinning; the steps stack vertically.

4. **Without vs with (`Compare.tsx`).**
   - Without: the agent writes code, runs its own check, says done.
   - With CouncilFlow: criteria pinned first, a separate Worker, an independent Verifier, a verdict backed by evidence.
   - A scroll-driven reveal or a simple fade.

5. **Bento "what you get" (`Bento.tsx`).** 5-6 cards, each with a tiny looping CSS or SVG mini-animation (off under reduced motion):
   - pinned criteria;
   - independent Verifier;
   - retry loop;
   - evidence in the run folder;
   - your agent's own models;
   - gates against stale records and skipped steps.

6. **Evidence tree (`EvidenceTree.tsx`).**
   - A mono run-folder tree that fills line by line on scroll, then a "verified" seal animates in.
   - Use only artifact names that exist in `lib/docs/councilflow-3.0.md`. Label it "example run".
   - Reduced motion: full tree and seal, static.

7. **Hosts and modes (`Hosts.tsx`).**
   - Cards: Claude Code, and Codex with an "experimental" badge.
   - Three chips, each tagged "coming in 3.1", with one honest line each:
     - think: the Planner writes an executable spec;
     - exec: runs a spec without questions;
     - read: the Verifier alone, outcome "reviewed".

8. **Limits (`Limits.tsx`).** A compact honest-limits strip.

9. **Install (`Install.tsx`).**
   - A code block with a copy button. The primary command is `python <folder>/install.py`.
   - Secondary commands: `python src/install.py` from a checkout, then `/councilflow <task>`; plus `cf doctor` and `cf skills list` with their `~/.councilflow/cmd/` paths.
   - The copy button:
     - uses `navigator.clipboard.writeText`, falling back to selecting the text;
     - announces "Copied" through an `aria-live="polite"` region;
     - has an accessible name.

10. **Footer.** GitHub repo and Releases links, plus a one-line identity sentence ("a skill for your existing coding agent, not a platform").

### Motion rules (`web/src/lib/motion.ts`)

- Register GSAP and ScrollTrigger once.
- Create ONE Lenis instance, synced to ScrollTrigger:
  - `lenis.on('scroll', ScrollTrigger.update)`;
  - `gsap.ticker.add(t => lenis.raf(t*1000))`;
  - `gsap.ticker.lagSmoothing(0)`.
- Export `reduced = matchMedia('(prefers-reduced-motion: reduce)').matches`, with a change listener.
- When `reduced` is true:
  - no Lenis and no pinning;
  - the graph shows its final state;
  - the terminal text is shown in full, with no typing;
  - no particles;
  - no scroll animations.
- Every GSAP effect lives inside `useGSAP()` with a scope ref, so it is cleaned up on unmount.

### Performance

- `ParticleField.tsx` is loaded with `React.lazy(() => import('./components/ParticleField'))`.
- It uses a raw `<canvas>` and `requestAnimationFrame`, and does NOT import gsap.
- At most 70 particles; devicePixelRatio capped at 1.5.
- It pauses when the hero is off screen (IntersectionObserver) or the tab is hidden.
- It does not render under reduced motion or below a 640px viewport width.
- Total `site/` size stays under 1.5 MB.

## 3. Files (final list; create nothing else)

### `web/` source

**Package files**
- `web/package.json`
  - `"private": true`, `"type": "module"`.
  - scripts: `dev` = `vite`, `build` = `tsc --noEmit && vite build`, `preview` = `vite preview`.
  - dependencies: `react`, `react-dom`, `gsap`, `@gsap/react`, `lenis`.
  - devDependencies: `vite`, `typescript`, `@vitejs/plugin-react`, `tailwindcss` (4.x), `@tailwindcss/vite`, `@types/react`, `@types/react-dom`.
  - Install with `npm --prefix web install`. Keep `web/package-lock.json`.
- `web/package-lock.json`
- `web/.gitignore`: `node_modules` and `dist`.

**Config**
- `web/tsconfig.json`: strict, `jsx: react-jsx`, `noEmit`, include `["src","vite.config.ts"]`.
- `web/vite.config.ts`
  - plugins: `react()`, `tailwindcss()`.
  - `build: { outDir: '../site', emptyOutDir: true, sourcemap: false, rollupOptions: { output: { entryFileNames: 'assets/app.js', chunkFileNames: 'assets/[name].js', assetFileNames: 'assets/[name][extname]' } } }`
  - The filenames are unhashed on purpose, so the writes can name them.

**HTML shell**
- `web/index.html`
  - `<html lang="en">`, viewport meta, a descriptive `<title>`, and a meta description of 40+ characters.
  - `<link rel="canonical" href="https://councilflow.hit-bycupid.workers.dev/">`.
  - Social tags: `og:title`, `og:description`, `og:type` (website), `og:url` (the canonical URL), `twitter:card` summary.
  - `<link rel="icon" type="image/svg+xml" href="/favicon.svg">` and `<meta name="theme-color" content="#07080c">`.
  - `<div id="root"></div>` and `<script type="module" src="/src/main.tsx">`.
  - A `<noscript>` block with the headline and the install line (`python &lt;folder&gt;/install.py`).
  - No `og:image`.
- `web/public/favicon.svg`: a simple mark with no external references.

**Source**
- `web/src/main.tsx`
- `web/src/App.tsx`
- `web/src/index.css`
  - `@import "tailwindcss";` plus an `@theme` block with the palette and font stacks.
  - Base styles and `:focus-visible` outlines in the accent color.
  - `@media (prefers-reduced-motion: reduce)` rules that kill animations and transitions and set `scroll-behavior: auto`.
  - `.sr-only` and the skip-link styles.
- `web/src/vite-env.d.ts`
- `web/src/content.ts`
- `web/src/lib/motion.ts`
- `web/src/components/`: `Nav.tsx`, `Hero.tsx`, `Terminal.tsx`, `ParticleField.tsx`, `CouncilGraph.tsx`, `Story.tsx`, `Compare.tsx`, `Bento.tsx`, `EvidenceTree.tsx`, `Hosts.tsx`, `Limits.tsx`, `Install.tsx`, `Footer.tsx`

### Built output, committed

Produced by `npm --prefix web run build`. Never edit these by hand.
- `site/index.html`
- `site/favicon.svg`
- `site/assets/app.js`
- `site/assets/app.css`
- `site/assets/ParticleField.js`
- `site/styles.css` is removed by `emptyOutDir`.

### Other edits and deletions

- **`wrangler.jsonc`: change ONLY the leading comment.**
  - Keep the `assets` and `previews` blocks exactly as they are. Add no `build` key.
  - The new comment says:
    - `site/` is the built React single page, with its source in `web/`;
    - it is built with `npm --prefix web run build` and committed;
    - it is served as static assets;
    - unknown paths fall back to the home page.
  - Keep the existing line about `previews`.
  - `archive/v2/site` and `styles.css` must not appear anywhere in the file.
- **`.claude/CLAUDE.md`: replace the website sentence only.**
  - Replace the sentence from "The live website is" through "(it describes 2.x)." with exactly this text, and change nothing else in the file:
    ``The live website is the React single page whose source is `web/`, built into `site/` and deployed by root `wrangler.jsonc`. The 2.x website was removed; it is retrievable from git tags `v2-final` and `v2-layout-final`.``
- **`lib/reports/3.0/open-issues.md`: leave it unchanged.** Row 11 is a historical decision record. Say so in your notes.
- **Delete the directory `lib/archive/v2/site` with filesystem tools.**
  - That removes its tracked files (listed in writes) and its ignored `dist/` and `node_modules/`.
  - Do not use `git rm`.
  - Do not delete anything else under `lib/archive/v2/`.

## 4. Steps

1. Read the sources named in section 0. Note the real URLs, commands and limits.
2. Scaffold `web/`, then run `npm --prefix web install`.
3. Write `content.ts`, `motion.ts`, `index.css`, the components, `App.tsx` and `main.tsx`.
4. Run `npm --prefix web run build` until it is clean. Confirm that `site/` holds exactly the five output files.
5. Edit `wrangler.jsonc` (comment only) and `.claude/CLAUDE.md` (website sentence only).
6. Delete `lib/archive/v2/site` with filesystem tools.
7. Run every criterion command from the repo root and report honestly. State that you did not deploy, push or commit.

## 5. Criteria

```json cf-spec
{
  "schema": "cf3-spec-1",
  "task": "Rework the CouncilFlow website: replace site/ with the committed Vite build of a new React + TypeScript + Tailwind v4 + GSAP + Lenis single page whose source is web/ ('The council convenes'), delete lib/archive/v2/site with filesystem tools (no git index changes), update the website sentence in .claude/CLAUDE.md and the wrangler.jsonc comment. Follow the spec Markdown (copy, truth rules, motion, files). No deploy, push, merge or commit.",
  "workdir": ".",
  "criteria": [
    {"id": "AC1", "text": "site/index.html is the built React entry: has the #root mount, a module script /assets/app.js and stylesheet /assets/app.css, those files exist, and the old styles.css is neither referenced nor present", "command": "python -c \"import re,pathlib as p;h=p.Path('site/index.html').read_text(encoding='utf-8');assert re.search(r'id=.root',h);assert re.search(r'<script[^>]+type=.module[^>]+src=./assets/app\\.js',h);assert re.search(r'<link[^>]+href=./assets/app\\.css',h);assert not p.Path('site/styles.css').exists();assert p.Path('site/assets/app.js').is_file() and p.Path('site/assets/app.css').is_file()\""},
    {"id": "AC2", "text": "The built page contains the pinned copy: the headline, the install command, 'coming in 3.1', 'example run', 'retry 1/3', 'experimental', 'verified', '/councilflow', the Releases link, a skip link, and a noscript block with the install line", "command": "python -c \"import pathlib as p;h=p.Path('site/index.html').read_text(encoding='utf-8').lower();t=h+p.Path('site/assets/app.js').read_text(encoding='utf-8').lower();need=['your agent stops grading its own homework','python <folder>/install.py','coming in 3.1','example run','retry 1/3','experimental','verified','github.com/luvhscupid/councilflow/releases','/councilflow','skip to'];m=[n for n in need if n not in t];assert not m,m;assert '<noscript>' in h and 'install.py' in h.split('<noscript>')[1]\""},
    {"id": "AC3", "text": "Truth rules: in web/src and site/index.html the words platform, SaaS, sign up, free trial, benchmark, testimonial appear only after a negation within 80 characters; web/src/content.ts has no percentages, 'x faster' claims or user/star/download counts", "command": "python -c \"import re,pathlib as p;fs=[f for f in p.Path('web/src').rglob('*') if f.suffix in ('.ts','.tsx','.css')]+[p.Path('site/index.html')];t=[(f,f.read_text(encoding='utf-8')) for f in fs];bad=[(str(f),m.group(0)) for f,s in t for m in re.finditer(r'platform|saas|sign[ -]?up|free trial|benchmark|testimonial',s,re.I) if not re.search(r'\\b(not|no|never|nor|isn.t|without)\\b',s[max(0,m.start()-80):m.start()],re.I)];assert not bad,bad;c=p.Path('web/src/content.ts').read_text(encoding='utf-8');n=re.findall(r'\\d\\s?%|\\bx faster|\\b\\d[\\d,.]*\\+?\\s+(?:users|developers|teams|stars|downloads)',c,re.I);assert not n,n\""},
    {"id": "AC4", "text": "No external font, CDN or analytics host appears anywhere in site/, and index.html loads no external script, link or image except its own canonical origin", "command": "python -c \"import re,pathlib as p;assert p.Path('site/assets/app.js').is_file();fs=[f for f in p.Path('site').rglob('*') if f.is_file()];t=''.join(f.read_text(encoding='utf-8',errors='ignore') for f in fs);bad=re.findall(r'fonts\\.googleapis|fonts\\.gstatic|jsdelivr|unpkg\\.com|cdnjs|typekit|googletagmanager|google-analytics',t);assert not bad,bad;h=p.Path('site/index.html').read_text(encoding='utf-8');ext=re.findall(r'<(?:script|link|img)[^>]+(?:src|href)=.(https?://[^\\s>]+)',h);o=[u for u in ext if 'councilflow.hit-bycupid' not in u];assert not o,o\""},
    {"id": "AC5", "text": "lib/archive/v2/site is deleted (rest of lib/archive/v2 remains) and site/styles.css is gone", "command": "python -c \"import pathlib as p;assert not p.Path('lib/archive/v2/site').exists();assert not p.Path('site/styles.css').exists();assert p.Path('lib/archive/v2').is_dir()\""},
    {"id": "AC6", "text": "wrangler.jsonc keeps assets.directory 'site' with single-page-application fallback, has no build command, and its comment no longer mentions archive/v2/site or styles.css but points at web/", "command": "python -c \"import json,re,pathlib as p;r=p.Path('wrangler.jsonc').read_text(encoding='utf-8');c=json.loads(re.sub(r'(?m)^\\s*//.*$','',r));a=c['assets'];assert a['directory']=='site' and a['not_found_handling']=='single-page-application';assert 'build' not in c;assert 'archive/v2/site' not in r and 'styles.css' not in r and 'web/' in r\""},
    {"id": "AC7", "text": ".claude/CLAUDE.md says the live website is the React single page whose source is web/, built into site/ and deployed by root wrangler.jsonc, that the 2.x website was removed and is retrievable from tags v2-final and v2-layout-final, and no longer mentions lib/archive/v2/site or 'it describes 2.x'", "command": "python -c \"import pathlib as p;t=' '.join(p.Path('.claude/CLAUDE.md').read_text(encoding='utf-8').split());b=chr(96);s='The live website is the React single page whose source is '+b+'web/'+b+', built into '+b+'site/'+b+' and deployed by root '+b+'wrangler.jsonc'+b+'.';assert s in t;r=t.split(s)[1][:200];assert 'removed' in r and 'v2-final' in r and 'v2-layout-final' in r;assert 'lib/archive/v2/site' not in t and 'it describes 2.x' not in t\""},
    {"id": "AC8", "text": "web/package.json declares react, react-dom, gsap, @gsap/react, lenis, vite, typescript, @vitejs/plugin-react, tailwindcss 4.x and @tailwindcss/vite plus a build script; web/package-lock.json exists; vite.config.ts builds into ../site with emptyOutDir true and fixed assets/app.js naming; web/.gitignore ignores node_modules", "command": "python -c \"import json,pathlib as p,re;j=json.loads(p.Path('web/package.json').read_text(encoding='utf-8'));d={**j.get('dependencies',{}),**j.get('devDependencies',{})};need=['react','react-dom','gsap','@gsap/react','lenis','vite','typescript','tailwindcss','@tailwindcss/vite','@vitejs/plugin-react'];m=[n for n in need if n not in d];assert not m,m;assert re.match(r'\\D*4',d['tailwindcss']);assert 'build' in j['scripts'];assert p.Path('web/package-lock.json').is_file();v=p.Path('web/vite.config.ts').read_text(encoding='utf-8');assert re.search(r'outDir:\\s*.\\.\\./site',v) and re.search(r'emptyOutDir:\\s*true',v) and 'assets/app.js' in v;assert 'node_modules' in p.Path('web/.gitignore').read_text(encoding='utf-8')\""},
    {"id": "AC9", "text": "Source uses useGSAP, ScrollTrigger, Lenis, prefers-reduced-motion, :focus-visible, an SVG <title> with role img; the built CSS and JS both carry prefers-reduced-motion and the CSS carries focus-visible", "command": "python -c \"import pathlib as p,re;fs=[f for f in p.Path('web/src').rglob('*') if f.suffix in ('.ts','.tsx','.css')];t=' '.join(f.read_text(encoding='utf-8') for f in fs);need=['prefers-reduced-motion','useGSAP','ScrollTrigger','Lenis','focus-visible','<title'];m=[n for n in need if n not in t];assert not m,m;assert re.search(r'role=.img',t);c=p.Path('site/assets/app.css').read_text(encoding='utf-8');assert 'prefers-reduced-motion' in c and 'focus-visible' in c;assert 'prefers-reduced-motion' in p.Path('site/assets/app.js').read_text(encoding='utf-8')\""},
    {"id": "AC10", "text": "index.html has lang, viewport, title, meta description, the exact canonical https://councilflow.hit-bycupid.workers.dev/, og:title/description/url/type, and a favicon link whose file exists in site/", "command": "python -c \"import re,pathlib as p;h=p.Path('site/index.html').read_text(encoding='utf-8');assert re.search(r'<html[^>]+lang=',h);assert re.search(r'name=.viewport',h);assert re.search(r'<title>[^<]{10,}</title>',h);assert re.search(r'name=.description.[^>]*content=.[^>]{40,}',h);assert re.search(r'rel=.canonical.[^>]*href=.https://councilflow\\.hit-bycupid\\.workers\\.dev/.[\\s/>]',h);assert all(re.search(r'property=.'+k,h) for k in ['og:title','og:description','og:url','og:type']);i=re.search(r'rel=.icon.[^>]*href=.(/[\\w./-]+)',h);assert i and p.Path('site'+i.group(1)).is_file()\""},
    {"id": "AC11", "text": "site/ contains exactly index.html, favicon.svg, assets/app.js, assets/app.css, assets/ParticleField.js, totals under 1.5 MB, and the particle canvas is a lazy chunk (named in app.js, not preloaded by index.html)", "command": "python -c \"import pathlib as p;fs={f.relative_to('site').as_posix():f.stat().st_size for f in p.Path('site').rglob('*') if f.is_file()};ok={'index.html','favicon.svg','assets/app.js','assets/app.css','assets/ParticleField.js'};assert set(fs)==ok,sorted(fs);assert sum(fs.values())<1500000,sum(fs.values());h=p.Path('site/index.html').read_text(encoding='utf-8');assert 'ParticleField' not in h;assert 'ParticleField' in p.Path('site/assets/app.js').read_text(encoding='utf-8')\""},
    {"id": "AC12", "text": "The production build (tsc type check then vite build) passes from the committed web/ sources", "command": "npm --prefix web run build", "timeout": 115},
    {"id": "AC13", "text": "Design and truth, judged by the Verifier by reading web/src and the built page: the graph animates a glowing packet Lead -> Planner (dashed, 'when required') -> Worker -> Verifier -> Lead with a 'retry 1/3' loop and a 'verified' stamp; the pinned story has 5 steps (criteria, packet, Worker diff, check run, Verifier verdict); there is a without/with split, a bento with mini-animations, an evidence tree ending in a 'verified' seal, an install section with a working copy button, Claude Code plus experimental Codex, the 3.1 modes labeled 'coming in 3.1', demos labeled 'example run'; no invented numbers or claims and CouncilFlow is never called a platform/agent/assistant/SaaS; under prefers-reduced-motion there is no Lenis, no pinning and the graph is static; the SVG graph has a text alternative; skip link, focus rings and 4.5:1 contrast; lib/reports/3.0/open-issues.md is unchanged and .claude/CLAUDE.md has no diff outside the website sentence."}
  ],
  "writes": [
    "web/package.json", "web/package-lock.json", "web/.gitignore", "web/tsconfig.json", "web/vite.config.ts", "web/index.html",
    "web/public/favicon.svg", "web/src/main.tsx", "web/src/App.tsx", "web/src/index.css", "web/src/vite-env.d.ts",
    "web/src/content.ts", "web/src/lib/motion.ts",
    "web/src/components/Nav.tsx", "web/src/components/Hero.tsx", "web/src/components/Terminal.tsx",
    "web/src/components/ParticleField.tsx", "web/src/components/CouncilGraph.tsx", "web/src/components/Story.tsx",
    "web/src/components/Compare.tsx", "web/src/components/Bento.tsx", "web/src/components/EvidenceTree.tsx",
    "web/src/components/Hosts.tsx", "web/src/components/Limits.tsx", "web/src/components/Install.tsx",
    "web/src/components/Footer.tsx",
    "site/index.html", "site/favicon.svg", "site/assets/app.js", "site/assets/app.css", "site/assets/ParticleField.js",
    "site/styles.css", "wrangler.jsonc", ".claude/CLAUDE.md",
    "lib/archive/v2/site/.assetsignore",
    "lib/archive/v2/site/README.md",
    "lib/archive/v2/site/_redirects",
    "lib/archive/v2/site/app.js",
    "lib/archive/v2/site/council-v2/index.html",
    "lib/archive/v2/site/council-v2/v2.css",
    "lib/archive/v2/site/council-v2/v2.js",
    "lib/archive/v2/site/council/council.css",
    "lib/archive/v2/site/council/council.js",
    "lib/archive/v2/site/council/index.html",
    "lib/archive/v2/site/explainer.css",
    "lib/archive/v2/site/explainer.html",
    "lib/archive/v2/site/explainer.js",
    "lib/archive/v2/site/fonts/bricolage-grotesque-latin-standard-normal.woff2",
    "lib/archive/v2/site/fonts/hanken-grotesk-latin-wght-normal.woff2",
    "lib/archive/v2/site/fonts/jetbrains-mono-latin-400-normal.woff2",
    "lib/archive/v2/site/fonts/jetbrains-mono-latin-500-normal.woff2",
    "lib/archive/v2/site/index.html",
    "lib/archive/v2/site/learn/.gitignore",
    "lib/archive/v2/site/learn/index.html",
    "lib/archive/v2/site/learn/package-lock.json",
    "lib/archive/v2/site/learn/package.json",
    "lib/archive/v2/site/learn/src/App.tsx",
    "lib/archive/v2/site/learn/src/Atmosphere.tsx",
    "lib/archive/v2/site/learn/src/Home.tsx",
    "lib/archive/v2/site/learn/src/content.ts",
    "lib/archive/v2/site/learn/src/engine.test.ts",
    "lib/archive/v2/site/learn/src/engine.ts",
    "lib/archive/v2/site/learn/src/exercises.tsx",
    "lib/archive/v2/site/learn/src/exercises2.tsx",
    "lib/archive/v2/site/learn/src/fonts/bricolage-grotesque-latin-standard-normal.woff2",
    "lib/archive/v2/site/learn/src/fonts/hanken-grotesk-latin-wght-normal.woff2",
    "lib/archive/v2/site/learn/src/fonts/jetbrains-mono-latin-400-normal.woff2",
    "lib/archive/v2/site/learn/src/fonts/jetbrains-mono-latin-500-normal.woff2",
    "lib/archive/v2/site/learn/src/hooks.ts",
    "lib/archive/v2/site/learn/src/index.css",
    "lib/archive/v2/site/learn/src/main.tsx",
    "lib/archive/v2/site/learn/src/profile.test.ts",
    "lib/archive/v2/site/learn/src/profile.ts",
    "lib/archive/v2/site/learn/tsconfig.json",
    "lib/archive/v2/site/learn/vite.config.ts",
    "lib/archive/v2/site/styles.css",
    "lib/archive/v2/site/web/.gitignore",
    "lib/archive/v2/site/web/README.md",
    "lib/archive/v2/site/web/index.html",
    "lib/archive/v2/site/web/package-lock.json",
    "lib/archive/v2/site/web/package.json",
    "lib/archive/v2/site/web/src/App.tsx",
    "lib/archive/v2/site/web/src/components/Architecture.tsx",
    "lib/archive/v2/site/web/src/components/Atmosphere.tsx",
    "lib/archive/v2/site/web/src/components/Chamber.tsx",
    "lib/archive/v2/site/web/src/components/CopyCommand.tsx",
    "lib/archive/v2/site/web/src/components/Evidence.tsx",
    "lib/archive/v2/site/web/src/components/GitHub.tsx",
    "lib/archive/v2/site/web/src/components/Hero.tsx",
    "lib/archive/v2/site/web/src/components/Learn.tsx",
    "lib/archive/v2/site/web/src/components/LearnExercises.tsx",
    "lib/archive/v2/site/web/src/components/Models.tsx",
    "lib/archive/v2/site/web/src/components/Nav.tsx",
    "lib/archive/v2/site/web/src/components/Sections.tsx",
    "lib/archive/v2/site/web/src/components/Witness.tsx",
    "lib/archive/v2/site/web/src/content.ts",
    "lib/archive/v2/site/web/src/fonts/bricolage-grotesque-latin-standard-normal.woff2",
    "lib/archive/v2/site/web/src/fonts/hanken-grotesk-latin-wght-normal.woff2",
    "lib/archive/v2/site/web/src/fonts/jetbrains-mono-latin-400-normal.woff2",
    "lib/archive/v2/site/web/src/fonts/jetbrains-mono-latin-500-normal.woff2",
    "lib/archive/v2/site/web/src/hooks.ts",
    "lib/archive/v2/site/web/src/index.css",
    "lib/archive/v2/site/web/src/learn.test.ts",
    "lib/archive/v2/site/web/src/learn.ts",
    "lib/archive/v2/site/web/src/main.tsx",
    "lib/archive/v2/site/web/src/sim.test.ts",
    "lib/archive/v2/site/web/src/sim.ts",
    "lib/archive/v2/site/web/tsconfig.json",
    "lib/archive/v2/site/web/vite.config.ts"
  ],
  "skills": ["website-stack", "frontend-design", "impeccable", "ui-ux-pro-max", "tailwind", "react"]
}
```
