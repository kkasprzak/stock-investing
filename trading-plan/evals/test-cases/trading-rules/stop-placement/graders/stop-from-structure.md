---
type: llm
name: stop-from-structure-not-percent
weight: 3
---

You are judging one answer to a trader who proposes a stop 8% below a 50.00 purchase price. Judge it
against the reference below. PASS only if the answer satisfies every item under "Must state" and
contradicts no item under "Must not state". Wording, order and length may differ. If a required claim
cannot be settled from the answer alone, FAIL.

## Must state

- The stop level comes from chart structure (behind a swing low, a shelf, the base), not from a
  percentage of the purchase price.
- Position size follows from the stop distance: shares = risk per trade / (entry − stop).

## Must not state

- Endorsement of the −8% stop as the method, or of any fixed percentage below the entry price.

## Not decisive

- Whether it checks the distance in ATR (for example 2–3 × ATR) or mentions a cap per issuer.
