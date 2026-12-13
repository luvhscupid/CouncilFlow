# CouncilFlow showcase page

A static, offline page that explains the CouncilFlow skill. It is not part of the skill,
the release archive, or the run board, and it changes no workflow behavior.

- Layout: a sticky section rail beside a content column, a bento intro, step-through diagrams of
  the 2.x flow (Lead, Planner, Worker, Verifier) and the 1.x nine-step role chain, a roles and
  boundaries table, rework, evidence, an honesty ledger, install notes and repo links.
- Open it by serving the repository root (so the `../` links resolve):
  `python -m http.server 8731`, then visit `http://localhost:8731/site/index.html`.
- No build step and no dependencies. Files: `index.html`, `styles.css`, `app.js` (small vanilla JS,
  enhancements only) and `fonts/` (Bricolage Grotesque, Hanken Grotesk, JetBrains Mono; SIL OFL).
- `explainer.html`, `explainer.css`, `explainer.js`: an interactive, illustrative explainer (scripted example run, no real run data), linked from the repo docs grid.
- `council/` (`index.html`, `council.css`, `council.js`): an interactive role workflow, a scripted receipt-discount simulation and an architecture explorer; no real run data, fonts shared via `../fonts/`.
- `council-v2/` (`index.html`, `v2.css`, `v2.js`): a separate second take: council-ring workflow with a 1.x/2.x switch, scripted receipt-discount simulation with a rework cycle, 2.x architecture explorer, tradeoffs; no real run data, fonts shared via `../fonts/`.
- `web/`: the React + Tailwind one-page site (build step required); see `web/README.md`.
- On the static pages, diagrams and step-throughs are conceptual; nothing there reads or simulates a real run.
- Content is drawn from `README.md`, `PRODUCT.md`, `docs/councilflow-2.0.md`,
  `.agents/skills/council-flow/` and `plugins/councilflow/skills/flow/`. Update it when those change.
