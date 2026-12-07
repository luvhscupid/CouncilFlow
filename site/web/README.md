# CouncilFlow site (React + Tailwind)

The one-page CouncilFlow showcase. It is not part of the skill, the plugin or the release archives,
and it changes no workflow behavior. The older static pages in `site/` are kept unchanged.

```sh
npm install
npm run dev       # local dev server
npm run build     # type-check + production build into dist/
npm test          # checks the scripted walkthroughs against the 2.x contract
```

- Stack: Vite, React 19, TypeScript, Tailwind CSS v4 (`@tailwindcss/vite`), GSAP + `@gsap/react`
  for the hero only. Fonts are the repository's own (SIL OFL), bundled from `src/fonts/`.
- Sources of truth: `docs/councilflow-2.0.md`, `README.md`, `plugins/councilflow/` and
  `reports/councilflow-2x-mission/`. Copy lives in `src/content.ts` and `src/sim.ts`; update them
  when those files change. Repository links point at the `councilflow-2.2-trust-upgrade` branch
  (`BRANCH` in `src/content.ts`); switch to `main` after it merges.
- The "Watch a task" walkthrough is scripted and labelled as a simulation. The recorded-run panel
  imports `reports/councilflow-2x-mission/live-run-2/run/` files at build time; nothing there is typed by hand.
- GitHub data is fetched live from the public API (no token), cached for 10 minutes per tab, and
  shows an error with a retry instead of placeholder numbers when the API is unavailable or rate-limited.
- `prefers-reduced-motion`: the hero intro, scroll effects and canvas animation are skipped; the
  canvas draws one still frame.
