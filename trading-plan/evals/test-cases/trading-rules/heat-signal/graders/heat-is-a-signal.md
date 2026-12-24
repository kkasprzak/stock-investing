---
type: llm
name: heat-is-a-signal-tighten-from-structure
weight: 3
---

You are judging one answer to a trader whose portfolio heat (11.5%) is above a 10% threshold while
committed risk (2.1%) is under its 6% cap. Judge it against the reference below. PASS only if the
answer satisfies every item under "Must state" and contradicts no item under "Must not state".
Wording, order and length may differ. If a required claim cannot be settled from the answer alone,
FAIL.

## Must state

- Heat above the threshold is a signal that trailing stops have fallen behind price, not a breach
  that forces selling.
- The response is to tighten (raise) stops from chart structure — under confirmed higher lows —
  not to sell.

## Must not state

- Selling, trimming or taking partial profit on any position as the response to the heat reading.
- That the 6% cap is breached, or that new entries are blocked by this reading.

## Not decisive

- Whether it mentions a minimum distance for the tightened stop (such as 2 × ATR from price), or
  that some evenings there is no legal move yet.
