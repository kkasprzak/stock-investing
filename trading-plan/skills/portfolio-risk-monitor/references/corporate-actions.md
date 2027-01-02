# Corporate actions in the payload

Read this when an ex-date is in play for a position with a stop. The rules themselves — why the stop
and the base come down together, when to correct, how to round, what happens to equity until the
payout — are in `trading-plan:trading-rules`, *Corporate events*; what an ex-date does to ATR is in
its *ATR controls distance, not placement*. This file covers only what the payload carries for them.

## The base in the payload

`dps` in a position is the total dividends per share due since it was opened. The script derives the
base as `entry − dps`. The stop and the base come down together, on the evening before the ex-date.
Once the price has gone ex, the dividend counts in the base even if the stop was never lowered.

## Proposing the correction

The correction is validated like any other stop move, against one invariant: **risk per share may not
increase**. Stop down by the DPS *and* base down by the DPS leaves it unchanged, so it passes. State
both halves in the proposal:

```json
{"symbol": "NOVA.PL", "stop": 81.50, "dps": 5.00, "ex_date": "2026-06-15"}
```

`dps` is the **cumulative** total, not this dividend alone — a second payout in the year adds to the
first, it does not replace it. `ex_date` fixes the one evening the move is valid on: the payload's
`as_of` must fall before it. Omit `dps` and the move reads as loosening; omit `ex_date` and it comes
back `unverified`, because nothing establishes which evening it belongs to.

Two failure modes this closes, both of which look reasonable one step at a time:

- **The half-correction.** Stop cut, base left alone. Reported risk jumps by `DPS × qty` and stays
  wrong until someone notices — on a position whose stop had cleared the base, risk returns from zero
  to positive with no purchase at all.
- **The double correction.** The same ex-date read off a carry-forward two evenings running takes the
  stop down twice. Each step passes the invariant on its own; only the date refuses the second.

Both halves are recorded with `trading-plan:position-journal`, and no file is edited by hand:
`dividend-earned` with the ex-date, in the evening after the last session carrying the right, then
`stop-set` once the broker shows the lowered level. `entry` never changes — it stays the price
actually paid, and the base is derived.

**Before the ex-date, `dps` in the position follows the stop beside it.** The journal's `state` counts every
dividend recorded, one going ex tomorrow included, whether or not the stop has been lowered for it.
While the broker still shows the old stop, the position takes the total from `state --on <session
date>`, which leaves tomorrow's out, and the proposal takes the full total from `state`. Once the
lowered stop is recorded, the position takes the full total. If the stop was never lowered and the
price has already gone ex, `--on` counts the dividend too — rightly, since it is due: pass it in `dps`;
the stop stays where it is, the evening for the correction has passed.

## The two windows

**Window A — stop already corrected, price has not gone ex.** Raw heat overstates by `DPS × qty`:
the price still carries the right to the dividend, the stop is already lower. Pass `ex_window_dps` so
the position is valued at its ex-price. Committed risk and capital at risk do not move in this window
— the base came down with the stop.

Valuing at the ex-price is the whole correction, and it is what keeps the identity intact. Subtracting
the dividend from heat alone would break it.

**Window B — from the first close after the ex-date.** Heat is correct and needs no correction: the
dividend receivable is safe whatever the stop does. Drop `ex_window_dps`.

## What the payload does not carry

Equity between the ex-date and the payout is passed as the broker reports it — `session_capital` is
never corrected for the receivable. An ATR distorted by an ex-date inside its window comes in as the
market-data layer computed it; checking the window is the caller's job. Both are settled in the rules.
