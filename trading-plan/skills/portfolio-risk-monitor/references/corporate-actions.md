# Corporate actions and the risk measures

Read this when an ex-date is in play for a position with a stop.

## The correction

At an ex-dividend the stop comes down by the dividend per share: `new stop = old stop − DPS`. Economic
risk does not grow — the cash lands in the account, and the structure the stop sits under (lows,
shelves) drops by the same amount. This is the **only** case in which a stop ever moves away from
price.

**The base comes down in the same move, not when the dividend is paid.** Between one correction and
the other, `base − stop` is wider by the DPS, so both committed risk and capital at risk overstate by
`DPS × qty` — and a position whose stop sat just above its base returns from zero to positive
committed risk without any purchase. The split point between the two categories wanders, so the same
position reads as capital at risk one day and given-back profit the next.

In practice: `dps` in the payload is the running total already deducted from the stop. Correct both or
neither.

## Timing

Default is the close of the last session carrying the right — the window of loosened protection
should be short. Correcting earlier, intraday, is justified when the mechanical gap alone could hit
the old stop at the ex-open (waiting then costs more than a few hours of a wider stop), or when there
will be no platform access at the close.

The right to the dividend is fixed at the close of the last session carrying it. Exiting after the
ex-date does not forfeit the payment.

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

If the price grid will not take the exact level, round **toward** price. This is the only place in the
ruleset where a stop may move away from price, so a generous rounding is added risk wearing the
clothes of a mandated operation.

Discharge it as **one edit of two fields** in `portfolio.md`: the new `current_stop`, and `dps` raised
by the DPS. `entry` never changes — it stays the price actually paid, and the base is derived.

## The two windows

**Window A — stop already corrected, price has not gone ex.** Raw heat overstates by `DPS × qty`:
the price still carries the right to the dividend, the stop is already lower. Pass `ex_window_dps` so
the position is valued at its ex-price. Committed risk and capital at risk do not move in this window
— the base came down with the stop.

Valuing at the ex-price is the whole correction, and it is what keeps the identity intact. Subtracting
the dividend from heat alone would break it.

**Window B — from the first close after the ex-date.** Heat is correct and needs no correction: the
dividend receivable is safe whatever the stop does. Drop `ex_window_dps`.

## What the correction does not cover

**Equity, between the ex-date and the payment — measured, and deliberately left alone.** The price has
already fallen, the cash has not arrived, and a receivable is neither a position nor cash, so the
broker's equity understates by `DPS × qty` and every limit denominated in currency understates with
it. The effect was measured rather than assumed: a receivable of about 1% of equity, under a 6% cap,
moves the hard cap by **about 0.06% of equity — about 1% of the cap itself**. For that to change a
verdict, committed risk would have to sit within that sliver of the cap, during a window of about three
days, once per dividend — below the broker-vs-provider valuation gap the strategy already accepts as
un-reconciled. **So no correction is applied and none should be added.**

**Return condition:** it stops being negligible if committed risk starts routinely sitting near the
cap, or on a dividend large against equity — one several times that size is a different order of
magnitude. Either of those, and this gets measured again rather than assumed either way.

**The ATR window.** Provider candles are unadjusted, so an ex-date inside the ATR lookback feeds the
mechanical gap into True Range as volatility that never happened, inflating the ATR — and with it the
trailing floor, in the loose direction. Check the window before trusting a floor verdict.

**A multiple measured across the cut.** After the stop has been corrected, compare `stop + DPS` to the
pre-ex price. Comparing the corrected stop to the pre-ex price overstates the ATR multiple.
