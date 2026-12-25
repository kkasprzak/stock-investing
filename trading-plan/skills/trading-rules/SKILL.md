---
name: trading-rules
description: The glossary and the risk rules the trading-plan tools apply — what R, heat, committed risk, give-back, stop distance, entry window, cluster and concentration mean, and the rules behind them. Use whenever a question turns on a risk rule or a term rather than on a number a tool can compute — "should I sell half at +15%", "my heat is above 10%, what now", "can I move this stop down", "how many shares", "where does the stop go", "is this position too big", "what does committed risk mean" — and before acting on a tool's verdict that names a rule. Explains and cites the rules; computes nothing, places no orders.
user-invocable: false
---

# trading-rules

The vocabulary and the risk rules of a fixed-fractional trading plan, in one place, beside the tools
that apply them. Two reference files, read on demand:

- **[references/risk-rules.md](references/risk-rules.md)** — the rules, their limits and the reasons
  for them: sizing, stop placement and trailing, the entry window, portfolio heat and its caps,
  clusters, corporate events, cash.
- **[references/glossary.md](references/glossary.md)** — one meaning per term: capital, peak,
  drawdown, R, stop distance, heat, capital risk, committed risk, give-back, setup, trigger, role.

Answer from these files, and name the section you rely on. When a rule and an intuition disagree, the
rule wins until the user changes it — the reasons are written down so they can be argued with.

## The numbers are the author's choices

Every limit in the text — 1% per trade, a 6% cap on committed risk, a 10% heat signal, 25% per
issuer, 40% per cluster, a 2–3 × ATR band, a 0.05R cost threshold — is the choice of the plan's
author, stated with its reason. **The tools never read a number from this text.** They read only
`.claude/risk-config.json` in your project, and a missing key stops them rather than falling back to a
value written here. Quote the text for the reasoning, the config for the number in force.

## Common mistakes

Each points at the rule that settles it.

- **Selling part of a winner at a profit threshold** ("half at +15%"). Not done: the exit is the
  trailing stop. → risk-rules, *Stop*, "No partial profit-taking".
- **Answering high heat by taking profit.** The 10% heat threshold is a signal that trailing stops have
  fallen behind price; the answer is tightening a stop from structure. → *Portfolio heat*.
- **Reading a breach of the 6% cap as an order to cut.** It means no new entries until back under the
  cap. → *Portfolio heat*.
- **Setting the stop at −X% from the entry price, or from ATR alone.** The level comes from structure;
  ATR only checks the distance. → *The separation principle*, *Stop*, *ATR controls distance, not
  placement*.
- **Moving a stop down.** Stops only move up; the one exception is the ex-dividend correction, with the
  base corrected in the same move. → *Stop*, *Corporate events*.
- **Trailing closer than 2 × ATR, or trailing from a low that price has since traded through.** →
  *Stop*.
- **Sizing from the last close and filling higher.** Size from the ceiling of the entry window and cap
  the order there. → *Entry window*.
- **Choosing a position size as a % of the portfolio.** Size is an output of R and the stop distance,
  bounded above by concentration. → *Sizing*.
- **Summing capital risk and give-back into one "risk" number.** → *Portfolio heat*; glossary,
  *Capital risk*, *Open-profit give-back*.

## Which tool applies which rule

| rule | applied by |
| --- | --- |
| ATR (Wilder, n = 14) — the one definition | `stock-market-data` computes it; nothing else does |
| stop level from structure, invalidation apart from the stop | `instrument-analysis` reads them off the chart |
| portfolio heat, its split, the 6% cap and the 10% signal | `portfolio-risk-monitor` |
| stops only move up, the 2 × ATR trailing floor, a lower low breaks the sequence | `portfolio-risk-monitor` validates a proposed move |
| ex-dividend correction of stop and base together | `portfolio-risk-monitor` validates it; its `references/corporate-actions.md` covers the payload |
| peak, drawdown and the Ledger | `portfolio-risk-monitor` |
| the reserve: deposits and releases | `portfolio-risk-monitor` records them; `position-sizing` leaves the reserve out of free cash |
| positions opened and closed, add-ons averaged into `entry` | `position-journal` records them |
| sizing, concentration and cluster caps, the entry window, cash | `position-sizing` |

## This skill never

- computes a number — the tools above do, from their own inputs;
- changes a rule or a limit — that is the user's decision;
- places or modifies an order.
