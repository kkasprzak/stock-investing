# Risk management — fixed fractional risk

The rules the trading-plan tools apply: how a position is sized, where its stop sits and how it
moves, how open risk is measured and capped. The numbers in the text are the author's choices; the
tools read theirs only from your `.claude/risk-config.json`. Terms are defined in
[glossary.md](glossary.md).

## Contents

- [The separation principle](#the-separation-principle)
- [Sizing](#sizing)
- [Stop](#stop)
  - [ATR controls distance, not placement](#atr-controls-distance-not-placement)
- [Entry window](#entry-window)
- [Portfolio heat](#portfolio-heat)
- [Cluster](#cluster)
- [Corporate events](#corporate-events)
- [Cash](#cash)
- [Unsettled parameters](#unsettled-parameters)

## The separation principle

Stop distance and risk size are **two independent axes**:

- **where the stop sits** — follows from the instrument's structure and volatility; the market does not
  know what you paid,
- **how much you risk** — follows from position size, fitted to that distance.

A rule of the form "stop −X% from the purchase price" confuses these axes: on a volatile instrument it
pushes the stop into the noise, on a quiet one it wastes room. Do not use it.

## Sizing

```
R          = risk per trade = 1% of capital
shares     = R / (entry − stop)
capital    = money in play = market value of all positions + cash − reserve
price      = last completed D1 close from the data provider; never a candle in progress
```

Size is a **result**, not a choice. First the stop from structure, then the number of shares.

**`capital` is the money in play, read once a week** — the whole account less the reserve (*Cash*).
All positions count in, including those without a stop (passive, observational): they do not count
toward heat, but they are capital that absorbs losses. Market valuation, so unrealized profit and loss
enter the base — after a drawdown you bet less, after gains more. The reading from the weekly review
holds until the next one, so that sizing does not twitch with price during the week. The same base as
`Peak` and `Guardrail`, so percentages from here and DD from Peak are comparable. **Condition for
revisiting:** when the passive part grows enough that the cash available to momentum no longer fits the
**position** implied by R computed off the whole — not R itself, because a position weighs
`R / distance`, i.e. more than ten times as much.

**Where each number comes from.** The account value we take **from the account** — the broker reports it
in the account currency, with foreign positions already converted — and `capital` is that value less the
reserve. Instrument prices the other way round, **from the data
provider**, because they are meant to be reproducible later and consistent with the series from which
we compute ATR. A divergence between the two valuations on the order of 0.2-0.4% is **accepted and not
reconciled** — it decides no threshold.

**Upper bound — Concentration: max 25% of capital in a single company**, i.e.
`shares = min(from risk, Concentration cap)`. Funds excluded — a basket is not a single issuer. The
bound binds when the stop is tight: a stop 4% from price means that at `R = 1%` the position is already
~25% of capital, so sizing by risk alone is unbounded from above.

The cap binds **every purchase** — the first one and an add-on — and a position carried above it by its
own growth **is not cut**: cutting a winner would clash with "No partial
profit-taking". Usually its `Committed risk` is already zero by then, because the trailing stop has
made it above the base — but not always: a position opened close to the cap exceeds it at just a few
percent of outperformance versus the rest of the portfolio, with the stop still below the base. That
does not change the decision; it is defended by the ban on partial profit-taking, not by zero risk.

**What compensates:** the counterpart of such a large position is often a **tight 7-8% stop** — a large
position is safe because the stop is close. Here that counterpart is absent and we deliberately do not
import it (the stop comes from structure, see below); the role of counterweight is played by **fixed
fractional**, which presses the size down independently of stop width. Whoever someday proposes
loosening R is thereby disarming the 25% cap.

**There is no lower size threshold**. A "min X% of the portfolio" threshold forces
oversizing and is wrong, and a cost-based threshold has nothing to arise from while the broker charges
no fixed commission per order, and proportional costs (spread, currency conversion) cost the same
percentage at every position size, so they set no lower bound. **Condition for revisiting:** a fixed
fee per order — an exceeded turnover limit or a different market. Only a fixed component creates a threshold.

**Cost depends on the distance to the stop, not on account size:** `cost in R = round-trip cost % /
distance to stop %`, because position value = `R / distance%`. A tight stop buys a large position for
the same R and pays a multiple of the spread for it. Before entry, read bid/ask and compute it: a cost
above **0.05R binds**. It sets the lowest entry price the setup may be taken at,
`entry ≥ stop + 20 × spread`, and the Entry window section below carries it. **This is not a
reason to widen the stop** — the level still follows from structure; it is a reason to pass on the
setup.

## Stop

- **The level comes from structure** — behind the nearest defended structure (a shelf, a swing low, the
  low of the base). Not from a percentage of the entry price and not from ATR alone; the role of ATR is
  described in the section below.
- **Never a stop inside the zone whose defense is the setup's thesis.** If the thesis says "shelf A-B
  holds", the stop goes below A, not between A and B. A stop in such a zone gets taken out on an
  ordinary test of the level, i.e. before the thesis is undermined.
- **The stop cannot be tighter than the setup's invalidation condition.** If the setup breaks on a
  close <X, a stop above X guarantees exits without the thesis being broken.
- **The stop only moves up.** We never move it away from a price that is approaching it. The only
  exception is the DPS adjustment at ex-dividend (see "Corporate events") — economically neutral,
  because price and structure both come down by the same amount. This rule is a **load-bearing premise
  of the 6% cap**: it is what makes `Committed risk` not grow on its own. Loosening the stop by X
  raises it by `X × shares`.
- In profit: trailing under successive confirmed higher lows, **no closer than 2 × ATR from price**.
  A higher low lying closer → we do not move it, we wait for the next one; the
  floor delays trailing, it does not freeze it. Hard, because too tight a trailing stop costs the right
  tail, i.e. an unbounded amount, while too loose a one costs give-back, i.e. a known amount. Existing
  stops stay — the rule governs tightening, it does not undo past moves.
- **A lower low breaks the sequence**. Once price trades below the low the stop
  would trail under, that low is no longer structure — something walked through it — and there is
  nothing to trail from until a **new** confirmed low stands above the broken one. Reaching back to an
  older low that still stands above its own predecessor is not trailing: it anchors the stop to
  structure the market has already taken out. The sequence is read **from the position's opening**;
  lows printed before we were in the trade say nothing about its progress, and letting them count
  would freeze the trailing of any position entered after a decline.
- **No partial profit-taking**. The exit happens through the trailing stop, not
  through a profit threshold. A threshold such as "50% of the position at +15%" is **not used**: a percentage of
  the entry price commits the same error as "stop −X%" (noise on a volatile instrument, a large move on
  a quiet one), and cutting off the right tail spoils the expected value of a strategy that lives off
  that tail.
- **Under a binary event (a report) we do not tighten the stop.** Trailing waits until after the event.

### ATR controls distance, not placement

The stop level comes from structure. ATR(14) only checks whether the resulting distance is reasonable
for this instrument's volatility. **The band applies to entry** — there the
distance determines size, so its reasonableness matters. On an open position the size is already set
and only the 2 × ATR floor on tightening applies.

| distance to stop | reading |
| --- | --- |
| **<2 × ATR** | stop inside the noise band — an exit on an ordinary down session |
| **2-3 × ATR** | working range |
| **>3 × ATR** | wider than needed — position size pays for the excess |

The 2-3 × ATR band is a convention from the trend-following literature, not a threshold tuned to the
current portfolio. Above the band it stays a **signal to reconsider, not an order to correct** — what
binds there is the setup's thesis, not ATR. **Both edges bind at entry**, through
the Entry window below: the upper edge as the price the size is computed from, the lower as one of the
three floors. On an open position the lower edge remains the floor on tightening.

Both roles read the **same** parameter. One edge, not two numbers that happen to agree; kept apart they
drift the first time one of them is tuned.

**Condition for revisiting:** hitting the floor does not cost the same on both sides. At entry it is a
trade not taken, and cash is a valid state; on an open position it is another session carried at the
wider stop. Nothing today argues for pricing those differently — but if one side ever needs its own
number, splitting the key back into two is the honest answer, not a second constant written quietly
somewhere else.

**Foundations of the method** (so that the numbers can be verified independently): ATR comes from
J. Welles Wilder Jr., *New Concepts in Technical Trading Systems* (1978); `TR = max(H − L,
|H − C_prev|, |C_prev − L|)`, Wilder smoothing `ATR = (ATR_prev × (n−1) + TR) / n`, default n = 14. The
indicator is in every charting platform.

**The ATR test does not validate placement.** A stop that fits inside the band may still sit inside the
zone whose defense is the setup's thesis — it has happened that a stop at 2.5 × ATR lay inside the
defended shelf and required a correction from structure. The order is always: level from structure,
then the ATR check.

**A percentage of price is a bad measure of tightness.** The same percentage means different things on
different instruments — 4% is comfort on a quiet name and the noise band on a volatile one. Judge
tightness in ATR, not in percentages; the judgment "X% from price, fine" without checking ATR has been
wrong before.

Three arithmetic traps:

- compute from **completed** candles; a candle in progress distorts both ATR and the distance,
- after adjusting the stop for ex-dividend, compare **stop + DPS** to the price before the cut,
  otherwise the ATR multiple comes out overstated (see "Corporate events"),
- **an ex-date inside the ATR window overstates ATR itself** — the provider's candles are unadjusted,
  so the mechanical gap enters True Range as volatility that was not there. Before reading, check that
  there is no dividend cut or split inside the window.

## Entry window

`shares = R / (entry − stop)` is computed on one evening and executed on the next open, so the share
count is only valid for the price it was computed from. Nothing in the formula says which prices keep
it valid; this section does.

**The ceiling sets the size.** Size from the top of the ATR band, not from the last close:

```
ceiling = stop + 3 × ATR
shares  = R / (ceiling − stop)
```

Any fill at the ceiling or below is then `≤ 1R` by construction, with no check needed — the distance
can only shrink. Sizing from the close and filling higher breaks `R` directly: 47 shares of a hypothetical
NOVA.PL, sized from a 56.10 close against a 54.00 stop at `R = 100`, bought at 57.40 is 1.60R, and
nothing in the plan forbade it. The
order type is half the rule: without a price cap, a gap above the ceiling restores the same breach.

**The floor is the highest of three.** Each answers a different question, and which one binds changes
with the name and the day:

| floor | condition | what fails below it |
| --- | --- | --- |
| cost | `stop + 20 × spread` | the spread eats more than 0.05R before the trade starts |
| noise | `stop + 2 × ATR` | the stop sits inside the daily range; an ordinary down session takes it |
| trigger | the trigger price | the breakout that justified the entry has been given back |

```
window = [ max(cost, noise, trigger) , ceiling ]
```

**One order guards both ends.** A plain buy limit at the ceiling is active the moment it is placed and
fills at *any* price below it — including every price the floor exists to refuse. The order is a **buy
stop-limit**: the stop is the floor, the limit is the ceiling. It stays dormant until price reaches the
floor, and then buys no higher than the ceiling. A buy limit enforces one end and abandons the other,
which leaves the floor as a note nobody executes.

The trigger enters this as **one price, never a zone** — a zone leaves the floor with more than one
reading, and the loosest one lets through the entry the floor exists to stop. Suppose NOVA.PL's trigger
were written as "a close above 55.90–56.60" against resistance at 55.90 and 56.60–56.75: three
candidates for the same floor, and the lowest of them passes the 56.20 fill this rule is here to refuse.

**Read the spread in the morning, not the evening.** The order book is empty after the close, so the
evening states the cost floor as a formula and the morning substitutes the number. That is a test
against a pre-stated condition, not a fresh decision — the same shape as the runaway check.

**One session.** ATR moves daily, so the ceiling, the share count and the noise floor are recomputed
every evening until the entry happens. A window is never carried forward.

**An empty window is an answer.** When the floor comes out above the ceiling — `spread > 0.15 × ATR`,
or a trigger further from the stop than 3 × ATR — no price satisfies both ends and the setup is not
taken. Same for a distance already below the band at planning time. Passing is the answer, never a
closer stop.

**Worked example — a hypothetical NOVA.PL.** `R = 100`, stop 54.00 from structure, ATR 1.50,
spread 0.06.

```
ceiling  54.00 + 3 × 1.50  = 58.50      shares  100 / 4.50 = 22
cost     54.00 + 20 × 0.06 = 55.20
noise    54.00 + 2 × 1.50  = 57.00   ← binds
trigger                      56.60
window   57.00 – 58.50
```

Suppose the position was opened at 56.20, below the window, and the next session's high was 56.90:
the window was never reachable, and the entry should have been cancelled, not repriced.

## Portfolio heat

```
Committed risk = Σ (entry − stop)⁺ × shares                — cap   6% of capital — HARD
Capital risk   = Σ (min(price, entry) − stop)⁺ × shares
Give-back      = Σ (price − max(entry, stop))⁺ × shares
heat           = Capital risk + Give-back                  — threshold 10% of capital — SOFT

over positions with an active stop; entry = base adjusted for dividends; ⁺ → read negative as 0
```

**The categories split the distance inside a position, not positions between each other**. A position in profit with a stop below entry contains both at once: the segment above
entry is profit to give back, the segment below entry is capital. Entry 100, stop 95, price 130, 20
shares → `Capital risk` = 100, `Give-back` = 600, heat = 700. Qualifying the whole position into a
single bucket gave 700 of capital risk here — seven times too much — and it grew further along with
price, so a hard cap would demand cutting a position for winning. The sum of the categories is always
equal to `(price − stop)⁺ × shares`.

**`Capital risk` is measured to entry, not to the market price** — which is why it does not grow with
profit. A deliberate departure — the `min(price, entry)` term: the canonical formula keeps
`(entry − stop)` on a losing position too and counts a loss already taken into open risk, whereas
`Capital risk` is meant to answer the question "how much can I still lose". For that property only the
**upper clamp** of `min()` is load-bearing; the lower branch (price below entry) adds nothing to it and
is what disqualifies this measure as a gate — which is why the cap binds `Committed risk`.

**The cap does not bind the whole heat**. Raw heat grows when a position earns —
price runs away upward, the stop stays behind — so a cap imposed on the whole thing **pushes toward the
threshold through success** and demands cutting winners, exactly what the paragraph on splitting the
categories warns against.

**The 10% threshold on the whole heat is a signal, not a gate** — it says "the trailing stops have
been left too far behind", and the answer is **tightening the stop from structure, never realizing part
of the position** (see "No partial profit-taking"). It exists because in a drawdown all stops get hit
together: a hit takes give-back in full, and capital in that part where `Committed risk` is positive.
Peak falls either way, and `Guardrail` measures DD precisely from Peak. The same frame as the ATR band
— a signal to reconsider, not an order to correct.

The 6% cap is a **choice, not a derivation**. A simple quotient ties it to `R`:
`cap / R` is the number of positions that can sit at full risk at once — at `R = 1%`, six.

**The cap binds `Committed risk`**, i.e. `R` recomputed at the current stop. A
fresh position contributes exactly `R`, one trimmed by the Concentration cap less, a trailed one less,
one with the stop above the base zero — so the quotient above is an equality, not an estimate. With a
stop that only moves up, the measure does not grow on its own (the DPS adjustment cancels against the
base adjustment, made at the same moment) and it is an upper bound on this position's future
`Capital risk` on every price path, because `min(price, entry) ≤ entry`. `Capital risk ≤ 6%` comes out
of this as a consequence, not a second rule. The gate meanwhile reads only the numbers from the
position record — the base and the stop — so the valuation divergence from "Where each number comes
from" does not affect it.

On `Capital risk` the gate was leaky, because on a losing position `Capital risk = R − unrealized
loss`: after a drawdown it read an understated sum, let in a seventh position, and the mere bounce back
to entry lifted it again — with no purchase at all. The numerator catches 100% of the bounce, the cap
only 6% (through equity), so growth in equity does not close it. Worse: every fall-and-return cycle let
in another position, so the number of positions at full risk was bounded by nothing but cash, and that
cancels the `cap / R` anchor.

**Exceeding the cap = no new entries until back under the cap, never an order to cut.** One passive
channel remains and the formula will not close it: the cap is a percentage of `capital` valued at
market, so after a drawdown the same numerator is a larger percentage of a smaller base (a 10% DD turns
6.0% into ~6.7%), and a fall in the part without a stop lowers the cap without touching the numerator.
Drift by this route is allowed, the same as with Concentration and Cluster; the difference is in the
order of magnitude — tenths of a point, not whole positions.

A separate circuit breaker on a monthly loss we **do not introduce**: the role of "stop when you are
losing" is played by the Guardrail on DD from Peak, and a second brake on a clock that resets every
month would give two thresholds with no established precedence.

The two categories measure different things: `Capital risk` is a real loss, `Give-back` is handing back
profit already earned.

**"Entry" means the base adjusted for dividends due** (`entry − Σ DPS`), the same as in the ATR check.
The base is adjusted **at the same moment as the stop**, not at payout — otherwise, between one
adjustment and the other, `entry − stop` grows by DPS and both measures overstate risk by
`DPS × shares`, and a position with a stop just above the base goes back from zero to positive
`Committed risk` with no purchase. Without that adjustment the dividing point between the categories
wanders and the same position is capital risk one time and give-back another.

A position with a stop above entry does not risk capital. Report both categories separately — summing
them without the split overstates the picture of risk and provokes premature cutting of winners.

## Cluster

Names correlated enough (the same sector and market) that one piece of news moves them together and can
jump both stops at once. They are not independent positions.

**Cap: 40% of capital in total on a Cluster** — the sum of the **market value** of
the names in the cluster, not of their risk to the stop. The anchor: 40% is **less than two names
trimmed by the Concentration cap** (2 × 25% = 50%), so two maximum positions from one sector will not
fit — one large plus an ordinary one will. There is no position count from this: a position weighs
`R / distance`, so how many fit depends on the width of the stops. It binds the same way as
Concentration: a gate on buying, drift allowed.

**What compensates:** the cap exists for the case where a stop **does not work in sequence** —
correlated names gap on the same piece of news and jump both stops in a single open. That is exactly
why it is measured in capital and not in risk to the stop: when a stop gets jumped, the loss is not
bounded by it, and risk-based measures show zero exactly when the threat is greatest.

**The Cluster cap does not replace a market limit.** A cluster catches a sector; it does not see that
the whole active portfolio sits on a single market.

**Limit on a single market: none, deliberately deferred** — that is not the same
as no decision. The cap is a **scale-dependent parameter**: while sourcing screens the GPW only, it
would bind against the sourcing funnel, not against risk, and a threshold would force either buying
unscreened foreign names or staying underinvested — both worse than the concentration it was meant
to cure. Splitting the momentum sleeve across markets meanwhile adds
currency risk and execution complexity, while the correlation benefit is small, because global equities
move together precisely in drawdowns.

**Condition for revisiting the decision:** when sourcing starts screening **more than one market**, or
when **GPW liquidity starts binding position size**. The condition will announce itself; we do not record a threshold that will go
stale before it is used.

## Corporate events

At ex-dividend the stop comes down by DPS (`new stop = old stop − DPS`). Economic risk does not grow —
the dividend amount lands in cash, and the structure (lows, levels) also comes down by DPS.

Consequence for heat: between the stop adjustment and the price going ex, **raw heat overstates risk by
`DPS × shares`** — the price still carries the right to the dividend, the stop is already lowered; when
recomputing in this window, subtract DPS, otherwise the position looks twice as risky as it is. From
the first close after the ex-date heat is already correct and requires **no** adjustment: the dividend
due is safe regardless of the stop. `Committed risk` and `Capital risk` do not twitch in either of
these windows, because the base comes down together with the stop.

**`capital` between the ex-date and the payout is measured, and deliberately left alone.** The price has
already fallen, the cash has not arrived, and a receivable is neither a position nor cash, so the
broker's equity understates by `DPS × shares` and every limit denominated in currency understates with
it. The effect was measured rather than assumed: a receivable of about 1% of equity, under a 6% cap,
moves the hard cap by **about 0.06% of equity — about 1% of the cap itself**. For that to change a
verdict, `Committed risk` would have to sit within that sliver of the cap, during a window of about three
days, once per dividend — below the valuation divergence from "Where each number comes from", which is
already accepted as unreconciled. **So no correction is applied and none should be added.**
**Condition for revisiting:** it stops being negligible if `Committed risk` starts routinely sitting near
the cap, or on a dividend large against equity — one several times that size is a different order of
magnitude. Either of those, and this gets measured again rather than assumed either way.

Timing of the adjustment: by default at the close of the last session with the right to the dividend —
the window of loosened protection is meant to be short. An earlier adjustment during the session is
justified when the mechanical gap alone could hit the old stop on the open after the ex-date (then
delaying is more expensive than a few hours of a wider stop), or when there will be no access to the
platform at the close.

The right to the dividend is established at the close of the last session with the right — an exit
after the ex-date does not forfeit the payout.

If the price grid will not take the exact level, round the adjusted stop **toward** price. This is the
only place in these rules where a stop may move away from price, so a generous rounding is added risk
wearing the clothes of a mandated operation.

## Cash

Cash is a **remainder**, not a goal: what is left when there are no qualifying setups. No setup is a
valid state; cash is not a position to be "put to work".

**No lower threshold**. Exposure is already limited by `Portfolio heat` and
`Concentration` — a third threshold would be redundant and without established precedence, the same
objection that settled the rejection of the monthly circuit breaker. A mandatory threshold would make cash a
position with a target weight, exactly what the paragraph above forbids.

**Contribution and deployment are two separate decisions.** A contribution to the account does not
wait for a setup: it goes into the **reserve**, which counts toward no limit, nor toward the peak or the
drawdown. Moving money from the reserve into play is the user's decision, taken apart from the deposit —
release first, size the position after. Proceeds of a sale stay in play. The contribution deadline, if
the account has one, is the user's setting, not a rule here.

**Carry is noise, not a criterion:** interest earned on free cash does not drive the decision.

**Parking ≠ allocating.** Cash waiting for a setup is not moved into bond instruments: retail treasury
bonds are unavailable on a brokerage account, PLN bond ETFs carry duration risk, and money market funds
in EUR/USD bring currency risk and conversion cost larger than the entire spread. A deliberate bond
position would be an **allocation decision with a role of its own**, not cash management — and today
there is no such role.

## Unsettled parameters

**`entry` on an add-on: weighted average or tranches counted separately?** The document does not say,
and the gate's arithmetic now depends on it. With a weighted average, an add-on at a higher price
raises `entry` for the old shares too, so it raises `Committed risk` by more than its own `R` and can
restore risk on a position that had its stop above the base. With tranches counted separately the sum
is additive and each component monotone. Until this is settled, compute the gate **after the add-on, on
the whole position**, not on the increment.

Record new ones here — **assume no value by default**.
