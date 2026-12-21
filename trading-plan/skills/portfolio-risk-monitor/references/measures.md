# Why the measures are defined this way

Read this when a number looks wrong, when someone asks why a measure is what it is, or before
changing the arithmetic. Threshold values are not here — they live in `.claude/risk-config.json`.

## The split runs inside a position, not between positions

A position in profit whose stop still sits below its base carries **both** parts at once: the stretch
above the base is profit that would be handed back, the stretch below it is capital that would be
lost. Base 100, stop 95, market 130, 20 shares → capital at risk 100, given-back profit 600.

Bucketing the whole position into one category reported 700 of capital at risk here — seven times the
real figure — and it grew with the price, so a hard cap on it would order a position cut **for
winning**. That is the failure the split exists to prevent.

The identity always holds: the two parts sum to `(market − stop)⁺ × qty`. `identity_ok` asserts it on
every position, every run. A false there means the inputs contradict each other, not that the
identity is wrong.

## Capital at risk is measured to the base, so a gain cannot inflate it

`(min(market, base) − stop)⁺ × qty`. The clamp answers one question — *how much can I still lose* —
and that is a deliberate departure: the canonical formula keeps `(base − stop)` even on a losing
position, which counts a loss already taken as risk still open.

Only the **upper** clamp carries that property. The lower branch (market below base) is what
disqualifies this measure as a gate, which is why the cap binds a different one.

## The hard cap binds committed risk

Committed risk is `(base − stop)⁺ × qty` — the per-trade risk recomputed at the current stop. Under a
stop that only moves up, and with the base corrected in the same move as the stop, it cannot rise on
its own. It also bounds that position's future capital at risk on every price path, because
`min(market, base) ≤ base`. So a bound on capital at risk follows as a consequence, not as a second
rule. And the gate reads only recorded numbers — base and stop — so the small permanent gap between
broker and provider valuations never touches it.

Anchoring: `cap ÷ R` is the number of positions that may sit at full risk simultaneously. That is an
equality, not an estimate — a fresh position contributes its own R (less when trimmed by the
per-issuer cap, less again once trailed, zero once the stop clears the base).

**Why not capital at risk.** On a losing position it equals R minus the loss so far, so after a
drawdown the gate read a smaller sum, admitted one more position, and then the mere recovery back to
entry pushed the reading up again with no purchase at all. Every fall-and-recover cycle let another
position in, so the number at full risk was bounded by nothing but cash — which destroys the `cap ÷ R`
anchor. The numerator catches the whole rebound; the cap catches only its own fraction of equity.

**Why not the whole heat.** Raw heat grows when a position wins — price runs, stop lags — so a cap
there is pushed toward its limit *by success* and orders winners cut. Same objection as bucketing.

## The soft threshold sits on the whole heat, and is a signal

It says trailing stops have fallen behind price. The answer is tightening a stop from structure,
never realising part of a position. It exists because in a drawdown every stop is hit together: the
hit takes the given-back profit in full and the capital part wherever committed risk is still
positive.

## A breach is a gate on new entries, never an order to cut

One passive channel stays open and no formula closes it: the cap is a percentage of market-valued
capital, so after a drawdown the same numerator is a larger percentage of a smaller base, and a fall
in the stopless part lowers the cap without touching the numerator. Drift through that channel is
allowed. It moves in tenths of a point, not whole positions.
