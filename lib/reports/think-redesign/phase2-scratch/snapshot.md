# Think snapshot: 001_2026-12-15_0248
Events E1–E8 · Planner rounds 2 · autonomy level 2 (budget 2)
Full record (append-only, Owner words verbatim): .councilflow/think/001_2026-12-15_0248/events.jsonl

## Owner's words
- E1: website for councilflow
- E4: improve the existing one, keep it one page. yes to the real run panel and the first-run walkthrough. dont deploy.


## Owner decisions
- E7 (owner): improve the existing site, keep it one page, no deploy

## Items
- I1 [core · creative] in — A website for CouncilFlow. It explains what CouncilFlow is (an installable workflow skill for an existing coding agent), shows how the Lead -> Planner -> Worker -> Verifier loop earns a 'verified' outcome, and gets a visitor to install it. (E3; E3 accepted E5 (owner))
- I2 [added · creative] in — A 'real run' panel: a short, unedited excerpt from a recorded live Claude Code run that ended verified (for example lib/reports/3.0/m2-live/run1/trace.md), labeled as a real record and linked to it on GitHub, next to the existing 'example run' demos. Trace: Serves the site's central claim that 'the proof is a folder, not a promise' (I1: show how the loop earns 'verified'). Absence: Without it, every demo on a site about real evidence is labeled 'example run', so the page asks visitors to trust a claim it never backs with a real record. (E3; E3 proposed)
- I3 [optional · creative] approved — A 'your first run' walkthrough after Install: what /councilflow asks you, where the run folder appears, and how a paused run (missing tool) looks. (E3; E6 approved (owner))
- I4 [optional · creative] optional — A static social preview image (og:image), self-hosted in site/, with no external hosts. (E3; E3 proposed)
- I5 [optional · build] optional — A truth check, run at build time or as a unit test, that compares site facts (current version, Codex status, 3.1 mode status, install commands, URLs) with README.md and lib/docs/councilflow-3.0.md, so the copy cannot drift from them. (E3; E3 proposed)
- I6 [optional · creative] optional — Light mode or a theme toggle (the current site is dark only). (E3; E3 proposed)

## Pending (no effect until accepted)
- E8 → I2 change: [core · creative] A 'real run' panel: a short, unedited excerpt from a recorded live Claude Code run that ended verified (default source: the final cf status block in lib/reports/3.0/m2-live/run1/trace.md, which also shows a Verifier verdict being refused and redone), labeled as a real record and linked to its source on GitHub, placed next to the existing 'example run' demos.
- E8 → I3 change: [core · creative] A 'your first run' walkthrough after Install: what /councilflow asks you, where the run folder appears (.councilflow/lib/runs/<NNN_date_slug>/), and how a paused run looks (status PAUSED with a reason and a next action, e.g. a missing required tool). Every fact is taken from the source or docs, not invented.

## Constraints
- C1 Identity: describe CouncilFlow as a skill for existing coding hosts that uses the host's models, tools and subagents. Never call it a platform, agent, assistant, runtime or SaaS except in a negation. (source: .claude/CLAUDE.md; lib/docs/specs/site-showcase.md section 1; E3)
- C2 Truth rules: no invented numbers, benchmarks, testimonials or counts. The CTA is install. Demos are labeled 'example run'. Codex is labeled experimental. The think/exec/read modes stay 'coming in 3.1' until a 3.1 release exists (only lib/docs/releases/3.0.0.md exists). (source: lib/docs/specs/site-showcase.md section 1; Owner decisions 2026-12-14; E3)
- C3 The live site is the React single page in web/, built into site/ and deployed by root wrangler.jsonc. The 2.x site was removed; do not restore lib/archive/v2/site. (source: .claude/CLAUDE.md; wrangler.jsonc; E3)
- C4 No deploy, push, merge or commit without Owner approval. (source: lib/docs/specs/site-showcase.md section 0; E3)
- C5 Writes are exact file paths (scope gate). The build output uses fixed, unhashed names so the writes can name them. (source: src/councilflow/gates.py scope(); web/vite.config.ts; E3)
- C6 System fonts only, no external font/CDN/analytics hosts, prefers-reduced-motion honored, site/ under 1.5 MB. (source: lib/docs/specs/site-showcase.md sections 2 and 5 (AC4, AC9, AC11); E3)
- C7 improve the existing site, keep it one page, no deploy (source: owner; E7)

## Planner (from E8, round 2)
### Plan
Owner chose: improve the existing one-page site, no deploy. (1) Spec writes: web/src/content.ts, new web/src/components/RealRun.tsx and FirstRun.tsx, web/src/App.tsx (RealRun after EvidenceTree, FirstRun after Install), optional web/src/index.css, plus the fixed site/ build files. (2) RealRun: copy the trace lines verbatim into content.ts; label 'real record'; link to the trace on GitHub. (3) FirstRun: source each step from src/councilflow/cli.py (paused(), exit code 3) and the installer/skill docs; three steps. (4) Criteria: site-showcase AC1-AC12 as regression; excerpt matches source byte-for-byte; link resolves to an existing repo path; walkthrough facts cite a source; still one page. (5) Build with npm --prefix web run build. No deploy, commit or push.
### What the prompt missed
The ledger never asks which live run to show; run1 is the only clean verified Claude Code trace found (run2 also exists, unchecked). The walkthrough's 'what /councilflow asks' is not documented on the site today and must be sourced, not guessed.
### Risks
- Trace lines are long and noisy; pick the short cf status block, not raw tool calls.
- The trace refers to a 'plugin/cmd/cf' path from the 2.x-era layout; an excerpt with it may confuse visitors (label the date and context).
### Uncertain (for the Owner)
- Whether the refused-then-redone Verifier verdict in run1 should be shown (honest, but may read as failure).
### Questions
- Show the run1 excerpt including the refused Verifier verdict? (default: Yes: it shows the gate working.)
