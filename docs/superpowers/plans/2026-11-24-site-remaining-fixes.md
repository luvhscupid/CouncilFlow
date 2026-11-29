# CouncilFlow Showcase Site: Remaining Fixes Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Close every issue that the independent review and the impeccable critique of `site/` raised but that is not yet fixed or not yet verified.

**Architecture:** `site/` is a static page (vanilla JS, vendored GSAP, ScrollTrigger and Lenis, no build). All fixes are edits to `site/index.html`, `site/styles.css` and `site/app.js`. There is no unit-test harness, so each task's "test" is a measurement run in the browser pane or an `impeccable detect` run, with a stated expected value.

**Tech Stack:** HTML, CSS, vanilla JS; GSAP 3.15 + ScrollTrigger; Lenis 1.3; Bricolage Grotesque, Hanken Grotesk, JetBrains Mono (self-hosted).

**Spec:** the brief in this session's first message (creative redesign), `PRODUCT.md`, and the critique snapshot `.impeccable/critique/2026-11-24T10-21-43Z__site-index-html.md`. Already fixed and out of scope: header plate, pin length, install and packet wrapping, 44px dots, rework click queue, accordion default, Codex note, specimen overflow, review items 1-12 from the first review.

## Global Constraints

- CouncilFlow stays a skill/workflow. No copy may call it a runtime, platform, service or standalone app.
- Claude Code appears only as "possible extension"; Codex is the supported host.
- Every animation is conceptual; nothing may imply live execution. Keep "Conceptual", "illustrative" labels.
- No new dependencies. Keep GSAP + ScrollTrigger + Lenis only.
- No change to `.agents/skills/`, `plugins/`, `tests/`, `dist/`, or the dashboard.
- Reduced motion: content visible, no pin, step and rework controls still work.
- Text contrast >= 4.5:1, non-text controls >= 3:1; tap targets >= 44px.
- No horizontal page overflow at 320, 375, 820 and 1440 px (`documentElement.scrollWidth === innerWidth`).
- Cache-bust query strings in `site/index.html` (`styles.css?v=N`, `app.js?v=N`) are bumped on every edit.

## Review Focus

- Page loaded already scrolled (hash link, refresh mid-page): pin, hero loop and header must be correct.
- Jump-scroll into the pinned loop (scrollbar drag, step-dot click): card text must not stay ghosted.
- Touch device (no hover): custom cursor and pointer-driven headline must be inert.
- Slow or failed font load: layout must not shift the pinned story or overflow.
- `prefers-reduced-motion` toggled on: every section readable, all controls work.

---

### Task 1: Pinned-loop robustness (ghosted text, load-while-scrolled)

**Files:**
- Modify: `site/app.js` (`paintStep`, `mm.add` block, hero `ScrollTrigger.create`)

**Interfaces:**
- Consumes: `paintStep(i: number): void`, `loopST: ScrollTrigger | null`, `heroTl: gsap.core.Timeline | null`.
- Produces: unchanged signatures.

- [ ] **Step 1: Reproduce.** In the browser at 1440x900 run `window.scrollTo(0, loopTop + innerHeight*0.4*3)` then screenshot after 300 ms. Expected before fix: `#step-title` opacity < 1.
- [ ] **Step 2: Fix `paintStep`** so the `gsap.fromTo` on `#step-title, #step-body, .step-facts` is killed (`gsap.killTweensOf(kids)`) and finishes at opacity 1 when a newer step arrives; use `overwrite: "auto"` and `immediateRender: false`.
- [ ] **Step 3: Pause the hero loop when loaded scrolled.** After `startHeroLoop()`, call `heroTl.pause()` if `scrollY > innerHeight`; the existing `onToggle` resumes it.
- [ ] **Step 4: Verify.** Repeat step 1 five times with steps 1, 4, 7, 9, 2; after 800 ms `getComputedStyle(#step-title).opacity === "1"` every time. Reload at `#rework`: `heroTl.paused() === true`.
- [ ] **Step 5: Commit** `git add site/app.js site/index.html && git commit -m "fix(site): finish step transition on jump scroll, pause hero loop when off-screen"`

### Task 2: Mobile and tablet first screen and navigation

**Files:**
- Modify: `site/styles.css` (hero, nav), `site/index.html` (nav markup), `site/app.js` (active-section state)

**Interfaces:**
- Produces: `setActiveNav(id: string): void` in `app.js`, toggling `aria-current="location"` on the matching `.bar nav a`.

- [ ] **Step 1: Measure.** At 375x812 the hero graph's top must be below 812 px (current state). Record `document.querySelector('.hero-graph').getBoundingClientRect().top`.
- [ ] **Step 2: Reduce the hero copy block on <=600 px** (lede `font-size: 1rem`, hero top padding 92px, fine print under the CTAs) so the graph's top is <= 700 px.
- [ ] **Step 3: Add `setActiveNav`** driven by one `ScrollTrigger.create` per section (`#loop`, `#roles`, `#rework`, `#evidence`, `#status`, `#install`) with `onToggle`; style `[aria-current]` with `color: var(--bone)` and a 1px underline.
- [ ] **Step 4: Merge the two Install pills** above the fold: on >960 px keep the header pill, make the hero primary CTA "See how it works" (anchor `#loop`) and the ghost CTA "Install the skill" (anchor `#install`).
- [ ] **Step 5: Verify.** Mobile: graph top <= 700. Scroll to each section: exactly one nav link has `aria-current`. Overflow check passes at 375 and 820.
- [ ] **Step 6: Commit** `git commit -m "fix(site): mobile first screen, active section indicator, single primary CTA"`

### Task 3: Content order and comprehension

**Files:**
- Modify: `site/index.html`, `site/app.js` (`ROLES`, `STEPS` copy only)

- [ ] **Step 1: Move the status ledger up.** Add a one-line "What exists today" strip under the hero lede: `Codex-native skill · offline-tested contract · Claude Code: possible extension`, linking to `#status`. Source every phrase from the ledger rows in `app.js` (`LEDGER`).
- [ ] **Step 2: Define the jargon inline.** Add a short sentence to the loop heading note: "A handoff is one role passing its result to the next, through the Manager." Replace "oracle" in visible copy with "test criteria source" where it appears in `STEPS`/`ROLES`.
- [ ] **Step 3: Fix the count mismatch.** Heading "One task, nine handoffs." becomes "One task, nine steps." (step 1 is the Owner stating the goal).
- [ ] **Step 4: Verify** by reading the rendered text of `#loop-title`, `.note` and the strip; grep `site/` for the word "oracle" and expect no visible-copy hits.
- [ ] **Step 5: Commit** `git commit -m "docs(site): surface status early, define handoff, correct step count"`

### Task 4: Accessibility and contrast leftovers

**Files:**
- Modify: `site/styles.css`, `site/app.js`

- [ ] **Step 1: Measure** contrast of `.step-facts dt`, `.role-tagline`, `.graph .node text` (13px mono, `--dim`) and the outlined `.close-type` stroke (`#7d7996` on `#07060d`) with the `mcp__plugin_antislop_antislop-contrast__check_contrast` tool or a computed-style script. Expected: every text >= 4.5:1, stroke >= 3:1.
- [ ] **Step 2: Raise any failing token** (`--faint` toward `#8e8aa8`) without changing the layout.
- [ ] **Step 3: Touch inertness.** Confirm `.cursor` and the pointer-driven headline listener are only active under `(hover: hover) and (pointer: fine)`; add `@media (hover: none) { .cursor { display: none !important; } }`.
- [ ] **Step 4: Replace the tap-target miss.** Make `.mark` and `.bar-cta` at least 44px tall.
- [ ] **Step 5: Verify** with a script that lists interactive elements under 44px: expected `[]`. Tab through the page once and confirm a visible focus ring on every stop.
- [ ] **Step 6: Commit** `git commit -m "fix(site): contrast, touch inertness, tap targets"`

### Task 5: Detector findings and layout polish

**Files:**
- Modify: `site/styles.css`, `site/index.html`

- [ ] **Step 1: Run** `sh "C:/Users/cupid/.claude/skills/impeccable/scripts/impeccable" detect --json site/index.html`; record counts.
- [ ] **Step 2: Inspect the three `cramped-padding` sections** (`.loop`, `.rework`, `.status`) in the browser at 1440 and 375. If content touches the edge, add inner padding; if the full-bleed band is intentional, add the rule to `.impeccable/critique/ignore.md` with a one-line reason.
- [ ] **Step 3: Fix the straggler** by adding `text-wrap: pretty` to `.role-inner .packets` and `.step-body` (already present on `.packets`; verify it applies) so "approval.request" is not alone on a line.
- [ ] **Step 4: Remove the layout shift in the rework log**: give `.rw-log` a fixed `min-height` sized for 8 rows at each breakpoint so the graph above does not move.
- [ ] **Step 5: Verify.** Detector exits with only the intentional findings (serif/grain rules may remain and must be listed in the commit message). Rework graph `getBoundingClientRect().top` is identical before and after clicking "Next event" eight times.
- [ ] **Step 6: Commit** `git commit -m "fix(site): detector findings, stable rework layout"`

### Task 6: Hero direction (decision required)

**Files:**
- Modify (only if approved): `site/index.html`, `site/app.js`, `site/styles.css`

- [ ] **Step 1: Ask the Owner** whether to make the failed-check rework demo the hero visual, replacing the ambient loop. Do not start without a yes.
- [ ] **Step 2 (if yes):** Replace `#graph-hero` ambient loop with a compact two-line version of the rework sequence (Tester "AC-2 failed" then "fresh Worker", then pass) that autoplays once and then waits; keep the label "Conceptual. Not a live run."
- [ ] **Step 3: Verify** first-screen screenshot at 1440 and 375 shows the failure state within 4 seconds; reduced motion shows the final state statically.
- [ ] **Step 4: Commit** `git commit -m "feat(site): lead hero with the rework moment"`

### Task 7: Final regression pass

**Files:** none modified unless a check fails.

- [ ] **Step 1: Console and overflow.** At 320, 375, 820, 1440: no console errors; `scrollWidth === innerWidth`.
- [ ] **Step 2: Reduced motion.** Emulate `prefers-reduced-motion: reduce` (browser pane setting or a media-emulation call); confirm no pin (`loopST === null` equivalent: `#loop` height equals one viewport), all content opacity 1, step buttons and rework controls work.
- [ ] **Step 3: Scripts missing.** Block `vendor/*.js` and reload; content visible, buttons work.
- [ ] **Step 4: Preload reset.** Reload five times; if `ERR_CONNECTION_RESET` on the font preload persists, remove the `<link rel="preload">` for the font (the `@font-face` still loads it).
- [ ] **Step 5: Re-run** the impeccable critique (`/impeccable critique site/index.html`) and compare the score with 22/32.
- [ ] **Step 6: Commit** any fixes; do not push or open a PR without the Owner's request.

---

## Self-review

- **Coverage:** every open item from the critique (hero below fold on mobile, active-nav state, double Install CTA, status placement, jargon, step count, contrast leftovers, tap targets, cramped padding, straggler, rework shift, ghosted text, hero-as-rework) and from the review leftovers (touch cursor, reduced motion, missing scripts, preload reset) maps to a task.
- **Not covered by design:** the dashboard, skill files and release archive are untouched.
- **Types:** `paintStep`, `loopST`, `heroTl`, `setActiveNav` are named identically wherever they recur.
