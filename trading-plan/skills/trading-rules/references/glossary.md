# Glossary — trading and risk

One meaning per term, used identically in the rules, in the tools' output and in conversation. The
rules themselves are in [risk-rules.md](risk-rules.md).

## Contents

- [Account and measurement](#account-and-measurement): Capital, Peak, Drawdown, Guardrail, Ledger
- [Position risk](#position-risk): R, Fixed fractional risk, ATR, Current stop, Decided stop, Anchor,
  Stop distance, Round-trip cost, Entry window, Portfolio heat, Capital risk, Committed risk,
  Open-profit give-back, Cluster, Concentration
- [Operational terms](#operational-terms): Setup, Trigger, Invalidation, Status, Role

## Account and measurement

**Account value** — the market value of every position, stopless ones included, plus all cash.

**Reserve** — cash on the account that is not in play. A deposit goes into it; only the user's decision
releases money from it into play. It counts toward no limit, nor toward Peak or DD.

**Capital** — the money in play: Account value minus Reserve. One quantity, read at two moments and
never mixed:
- **Governing capital** — the reading taken at the weekly review, which every limit and R are measured
  against until the next one replaces it. Frozen on purpose, so a decision does not move because price
  moved on Wednesday.
- **Session capital** — the reading of the session being evaluated. Feeds Peak and DD. The tools' input
  field `session_capital` carries the **Account value**, not this: the script subtracts the Reserve
  itself, so never subtract it first. The Ledger also records the Account value.

Frozen for decisions, fresh for measurement. Distinct from **Capital risk**, which is about a
position's principal, not the size of the account.

**Peak** — the highest Capital (money in play) ever reached; a moving reference point.

**Drawdown (DD)** — decline from Peak, in %. From Peak, not from deposits: a deposit moves neither, and
a release from the Reserve raises Peak by the same factor as Capital, leaving DD where it was.
Peak 15,000 → now 13,500 ⇒ DD = −10%.

**Guardrail** — a hard constraint that is enforced, not optimised (e.g. a maximum
tolerated DD from Peak). Enforcing it requires tracking Peak continuously.

**Ledger** — the append-only history of the account: one dated entry per run that takes a reading,
carrying Account value and the open-risk figures as they stood, and one per decision that changes the
Reserve. Peak, DD and the Guardrail are computed from it. One point of history per session: a re-run
the same day replaces that day's point.

## Position risk

**R** — the risk budgeted for one trade, as a % of capital. The unit position size is derived from,
and the yardstick for Cluster exposure. NOT the stop distance — R is what is lost if the stop fills.
Takes multipliers, never percentages: `0.2R`, `1R`, `3R`. A percentage always measures against capital
or price, never against R.

**Fixed fractional risk** — sizing method where size follows from R and the stop distance:
`qty = R / (entry − stop)`, R being that fraction of capital in currency. Size is an output, never a
chosen % of portfolio.

**ATR** — Average True Range over n periods (n = 14 default), where
`TR = max(H − L, |H − prevC|, |prevC − L|)`. An instrument's normal per-period movement. Used to check
whether a stop's *distance* is sane; never to choose the level, which comes from structure.

**Current stop** — the stop-loss order live at the broker. `Committed risk` and `Stop distance` are
computed from it.

**Decided stop** — a stop move decided but not yet placed. It lives in the Morning execution plan
until execution makes it the Current stop.

**Anchor** — the piece of structure a trailing stop level is derived from. It ceases to be one once
price trades through it.

**Stop distance** — how far the stop sits from a **stated** reference price: the price the size was
computed from, when sizing a new trade; `market` when checking an open position. Three interchangeable
units, never mixed silently: currency per share (feeds Fixed fractional risk), % of the reference
(feeds Round-trip cost), multiples of ATR (feeds the sanity check).

**Round-trip cost** — what a full entry + exit costs beyond the price itself: commission (explicit) plus
the bid/ask spread crossed (implicit). Proportional to position value, so it sets no minimum position
size. Against the risk budget: `round-trip cost % / Stop distance %` — the share of R spent before the
trade starts. Market impact, the third component, is deliberately excluded; it returns as soon as a
position is large against the name's turnover.

**Entry window** — the range of prices at which an already-sized entry may be executed. A permission,
not a prediction: it says where the share count still holds, never where price will go.

**Portfolio heat** — total open risk: `Σ (market − stop)⁺ × qty` over positions carrying a stop, as % of
capital. Equals Capital risk + Open-profit give-back. NOT invested capital.

**Capital risk** — the part of heat lying *below* entry: `Σ (min(market, entry) − stop)⁺ × qty`. A real
loss if hit. Measured to entry, so it does not grow as a position gains. Reported, not gated: on a
losing position it equals R minus the loss so far, so it climbs back on its own as the loss unwinds.

**Committed risk** — `R` recomputed at the current stop: `Σ (entry − stop)⁺ × qty`. With stops that only
move up it never rises on its own, and it bounds that position's future Capital risk on every price
path. This is the quantity the hard cap binds.

**Open-profit give-back** (short form `Give-back`) — the part of heat lying *above* entry:
`Σ (market − max(entry, stop))⁺ × qty`.
Hitting it returns accumulated profit, not capital. Split *within* a position, not by classifying whole
positions: a winner whose stop is still under entry carries both. Reported separately from Capital risk,
because summing the two overstates exposure and invites cutting winners early.

**Cluster** — positions correlated enough (same sector and market) that one piece of news moves them
together and can jump both stops at once. Bounded by exposure — combined market value as % of capital —
not by risk to stop, which reads zero exactly when the gap risk is highest.

**Concentration** — share of capital held in one issuer, as % of capital. The upper bound on
position size, applied after Fixed fractional risk: `qty = min(risk-derived, Concentration cap)`.
Gates every purchase, initial or added; a position carried above the cap by its own gain is not trimmed.
Measured in invested capital, unlike Portfolio heat. Single issuers only — a diversified fund is not
a Concentration.

## Operational terms

**Setup** — a candidate trade with entry condition, Invalidation, and planned stop defined before any position opens.

**Trigger** — the price that activates entry for a Setup: a D1 **close** above it, never an intraday
touch. **Always a single price, never a zone**.

**Invalidation** — the condition (level or event) that voids a Setup or thesis.

**Status** — a candidate's lifecycle:
- **Observe** — on the radar, no actionable setup.
- **Near Trigger** — setup forming; entry condition close but unconfirmed.
- **Trigger Active** — trigger met; entry live per plan.
- **Rejected** — thesis failed; not a candidate.

**Role** — a position's mandate, and what follows from it:
- **momentum** — actively managed trend trade; carries a stop, so it is what the risk measures and
  the caps are computed over.
- **passive** — buy-and-hold diversifier; the absent stop is deliberate, not a gap to fix.
- **observational** — tracked for awareness, not managed as a trade and not analysed.

Role decides what enters **risk**, never what enters **Capital**: a stopless position contributes
nothing to heat and still absorbs losses, so it is excluded from one and included in the other.
