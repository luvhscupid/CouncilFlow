The tip calculator is built and the run ended as `verified`, passing on the first attempt. CF accepted the `verified` outcome against the run directory with no warnings.

**What changed:** three new untracked files at the repo root: `index.html`, `style.css` and `app.js`. Nothing else in the repo was touched. Nothing is committed.

**Evidence per criterion** (from `.councilflow/v2/tip/verdict-a1.json`):
- **AC1:** `node tests/check_markup.cjs` exited 0 with "markup ok". The Verifier also read `index.html` and confirmed the labelled inputs, the polite live region, and the `style.css` and `app.js` references.
- **AC2:** `node tests/check_logic.cjs` exited 0 with "logic ok". `computeTip` is a global function, all page code sits inside the `typeof document` guard, and the test runs it with no page present.
- **AC3:** the Verifier checked it in a real headless Edge browser driven from Bash. Typing 50 and 20 changed `#total` to exactly `$60.00`, with no submit or reload. Keyboard focus showed a 3px blue outline on both inputs. The console had no errors. Clearing the tip field shows `$0.00`.

**What the run directory proves** (`.councilflow/v2/tip/`):
- The owner's criteria file was pinned as-is.
- Classification is frontend.
- Preflight passed: the code index, headroom and the router were all up.
- The ADHD planner did not run, because `facts.json` records `owner_specified_approach: true`.
- The planner gate recorded that the Planner ran, and its packet kept AC1 to AC3.
- The Worker and Verifier bundles resolved for attempt 1.
- Host evidence for Planner (attempt 0), Worker and Verifier shows every expected skill preloaded and nothing missing or unexpected.
- The Verifier was dispatched with a nonce, and the PASS verdict echoes that nonce.
- The log has start, dispatch, verdict and end events. Total cost was about 175k tokens over 214 seconds.

**What is not proven:**
- There is no `check-a1.json`. Because AC3 has no command, CF went straight to the Verifier and never ran its own command check. The two test exit codes come from the Worker and Verifier running them, not from CF.
- The debug log shows which skills were preloaded, not that the agents actually followed them. The resolver marks them "runtime load unverified".
- The debug log shows `claude-sonnet-5-5` for all three roles, so there is no model mismatch.
- The resolver lists the Verifier's "independent-verification" and "browser-verification" capabilities as "not_configured". The browser check happened only because the Verifier drove Edge itself through Bash.

**Assumptions:** none beyond what you specified. I wrote no code and edited no verdicts, reports or criteria. I re-indexed the repo afterwards.
