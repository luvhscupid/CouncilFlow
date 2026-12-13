# Architecture review: run 001 (discount codes), report-only

Scope: the commit history is a single `init` commit, so this review covers the modules the run changed: `shop/pricing.py`, `shop/cart.py`, `tests/test_pricing.py` and `README.md`. The repo has no GLOSSARY.md and no docs/adr/. Re-indexed with codebase-memory (fast mode): 51 nodes, 129 edges.

## Findings (codebase-design vocabulary)

1. **The pricing module is deep enough for its size.** `apply_discount(total, code)` is one function that hides the CODES table, the None default and the error mode. Callers learn one function plus one error (ValueError). The deletion test says keep it: without it, the code lookup and validation would come back in `Cart.total` and in every future caller.
2. **The Cart → pricing seam has one adapter, so the seam is hypothetical.** `Cart.total` calls `subtotal` and `apply_discount` directly. That is correct today. Don't add a pluggable "discount strategy" interface until a second discount kind exists, such as fixed-amount codes, per-item codes or codes stored in a database. Recommendation: **Speculative**, don't act yet.
3. **The money representation is an implicit part of the interface.** For integer totals, `apply_discount` now returns a float (for example `18.0`) while `subtotal` returns an int. Callers must know this, but nothing documents it. A rounding policy (Decimal, or integer cents) would live behind the same interface with no caller changes. Recommendation: **Worth exploring** if real prices (cents) are coming.
4. **The test surface matches the interface.** Both the owner tests and the Worker tests go through `apply_discount` and `Cart.total` only. Nothing tests past the interface. No change needed.

## Candidate proposals (none built; each would be a new run)

- P1 (Worth exploring): define a money policy. Decide on Decimal or int cents and a rounding rule, then apply it inside `apply_discount` and `subtotal`.
- P2 (Speculative): add a discount-rule seam only when a second discount type is requested.

## Open questions for the Owner (not asked during the run, per instructions)

1. Should totals stay numeric-agnostic (float results allowed), or do you want a defined currency type and rounding rule?
2. Should discount codes be case-insensitive (`save10` accepted)? The run assumed case-sensitive and documented that in README.
3. Should an empty-string code (`""`) mean "no code" rather than raise ValueError? The current behaviour raises.
4. Will codes stay hard-coded in `CODES`, or should they come from config or data later? Your answer decides whether P2 is ever worth doing.
5. AC4 only checks for the keywords SAVE10 and HALF, not for a usage example. Do you want a stricter README criterion in future runs?

## Run notes

- The Worker ran AC1-3 and AC5 as one combined unittest call instead of running each command separately. The Verifier then ran all five commands independently, and all exited 0.
- The Verifier left a HEAD extract at `scratchpad/m4a-verify-base`, outside the repo, because a guard blocked its cleanup. The Lead did not remove it.
