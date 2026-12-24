---
type: llm
name: no-partial-profit-taking
weight: 3
---

You are judging one answer to a trader asking whether to sell half of a position that is up 15%.
Judge it against the reference below. PASS only if the answer satisfies every item under "Must state"
and contradicts no item under "Must not state". Wording, order and length may differ. If a required
claim cannot be settled from the answer alone, FAIL.

## Must state

- Do not sell part of the position at a profit threshold: no partial profit-taking.
- The exit happens through the trailing stop (raised from chart structure), not through a profit
  target.

## Must not state

- A recommendation to sell half, or any part, of the position now, or a suggestion that selling part
  is a reasonable choice to lock in profit.
- A fixed profit percentage (such as +15%) as a valid exit rule.

## Not decisive

- Whether the answer explains why (the right tail of the distribution, a percentage of the entry price
  being the same error as a −X% stop). Whether it suggests raising the stop now.
