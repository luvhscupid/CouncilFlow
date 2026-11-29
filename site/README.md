# CouncilFlow showcase page

A static, offline page that explains the CouncilFlow skill. It is not part of the skill,
the release archive, or the run board, and it changes no workflow behavior.

- Open it by serving the repository root (so the `../README.md` links resolve):
  `python -m http.server 8731`, then visit `http://localhost:8731/site/index.html`.
- No build step. GSAP 3.15 + ScrollTrigger and Lenis 1.3 are vendored in `vendor/`
  (see their own licenses); fonts in `fonts/` are Bricolage Grotesque, Hanken Grotesk and JetBrains Mono (SIL OFL).
- All animations are conceptual. Nothing on the page reads or simulates a real run.
- Content is drawn from `README.md`, `PRODUCT.md`, `.agents/skills/council-flow/` and
  `docs/technical/host-packages.md`. Update it when those change.
