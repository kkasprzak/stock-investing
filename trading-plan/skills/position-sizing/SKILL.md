---
name: position-sizing
description: Turn an already-planned stop into a position size and a pre-trade verdict — how many shares a setup gets, and whether the portfolio may take it at all. Use whenever a flow is about to open a position, or for any question of the form "how many shares", "what size", "how much do I risk here", "is there room for another position", "can I add to this one", "what does this trade cost me in R", "where is my entry window". Sizes from risk and reports every limit with its headroom. Never chooses the stop level, never judges the thesis, never places orders.
user-invocable: false
---

# Position Sizing

## Purpose

- **What we want** — at the moment a setup is about to become a position, one mechanical pass that
  turns an already-planned stop into a share count and a verdict on whether the portfolio may take
  the trade at all. Computed by script from stated inputs and the limits as currently written, so the
  same setup sizes the same way twice.
- **Why** — size is an **output**, never a choice: where the stop belongs and how much is at risk are
  two independent axes. The gates belong before the purchase, where they cost nothing. And arithmetic
  done in conversation drifts, so the answer changes without anyone having decided that it should.
  The rules behind each limit are in `trading-plan:trading-rules` (*Sizing*, *Entry window*,
  *Portfolio heat*, *Cluster*, *Cash*).
- **Goals** —
  - Stop first, size second: no structural stop, no size. This skill never proposes the level.
  - One share count, with the binding constraint named — the risk budget, or whichever exposure
    limit cut it first.
  - Every gate reported with its headroom, not a bare verdict: aggregate committed risk, per-issuer
    concentration, cluster exposure, and whether the cash is actually there.
  - The entry window derived, not asked for: size is taken at its ceiling, so any fill inside it
    stays within 1R without anyone re-checking, and the floor that binds is named.
  - Round-trip cost surfaced as a **signal about the setup** — never a reason to widen the stop.
  - Limits and the risk fraction are read at run time from `.claude/risk-config.json`; this skill
    holds the arithmetic, never the parameters.
  - "Nothing fits" and "a limit blocks this" are correct answers. Cash is a valid state.
  - NOT choosing the stop, NOT judging the thesis, NOT placing orders.

## Settings

Limits come from `.claude/risk-config.json`, resolved from the working directory (run it from the
project root; `--config FILE` overrides). It is the same file `portfolio-risk-monitor` reads; each
skill requires its own keys. A missing file or key raises `ConfigError` naming the path or the key,
and then you **ask the user** (AskUserQuestion) — never supply a limit yourself, a limit nobody
decided is not a limit.

The keys this skill requires, with the values written in `trading-plan:trading-rules` and a made-up cluster:

```json
{
  "risk_per_trade_pct": 1.0,
  "committed_risk_cap_pct": 6.0,
  "concentration_cap_pct": 25.0,
  "cluster_cap_pct": 40.0,
  "atr_band": [2.0, 3.0],
  "entry_cost_cap_r": 0.05,
  "clusters": {"energy": ["VOLT.PL", "GRID.PL", "WATT.PL"]}
}
```

| key | meaning |
| --- | --- |
| `risk_per_trade_pct` | R as a percentage of governing capital — what one position may lose at its stop |
| `committed_risk_cap_pct` | hard cap on the portfolio's aggregate committed risk, as a percentage of capital |
| `concentration_cap_pct` | most of capital one issuer may take, at market value; does not apply to a fund |
| `cluster_cap_pct` | most of capital a cluster of correlated names may take together, at market value |
| `atr_band` | `[lower, upper]` in ATR: the upper edge is the window's ceiling above the stop, the lower edge its noise floor |
| `entry_cost_cap_r` | the round-trip cost, in R, above which the spread sets the window's floor |
| `clusters` | named groups of symbols that move together. **Required even when empty** — `{}` says "no clusters", an absent key says nothing. Put a symbol in one cluster only: a name is checked against the first cluster that lists it |

## Run

```
echo '<payload>' | python3 ${CLAUDE_SKILL_DIR}/scripts/sizing.py
python3 ${CLAUDE_SKILL_DIR}/scripts/sizing.py --input payload.json
```

The script parses no state file — **you** assemble the payload. Amounts are in the account currency;
fields ending in `_pln` carry that currency whatever it is.

```json
{
  "governing_capital": 20000.00,
  "cash": 8000.00,
  "reserve": 0,
  "committed_risk_pln": 300.00,
  "holdings": [{"symbol": "VOLT.PL", "market_value": 3000.00}],
  "candidate": {"symbol": "KITE.PL", "stop": 40.00, "atr": 1.00,
                "trigger": 41.20, "spread_pln": 0.04, "is_fund": false}
}
```

| field | source |
| --- | --- |
| `governing_capital` | the weekly capital reading that governs — from `portfolio-risk-monitor`'s Ledger block, never a fresh one |
| `cash` | **all** free cash from the broker read, the reserve included — do not subtract it |
| `reserve` | `account.reserve` from `portfolio-risk-monitor`'s output; `0` when there is none |
| `committed_risk_pln` | `portfolio-risk-monitor`'s aggregate — copied, never recomputed |
| `holdings` | **every** open position with its `market_value`, stopless ones included. For a position the monitor measured, its `market_value`; for one it lists under `excluded` (no stop) or `incomplete` (a number missing), the monitor gives no value — take `qty × price` from the same payload you built for the monitor. Leaving one out understates its cluster and hides an add-on |
| `stop` | the level already decided from structure — this skill never chooses it |
| `atr` | Wilder ATR from `stock-market-data`, same interval as the setup — it places the window, so without it there is no size |
| `trigger` | the level the setup waits for, if it has one; it floors the window. Absent, that floor is reported absent |
| `spread_pln` | bid/ask spread, read at decision time; absent, the cost floor and the cost reading are reported absent |
| `is_fund` | a basket is not a single issuer, so the per-issuer cap does not apply |

`reserve`, `committed_risk_pln` and `holdings` are **required**. `0` and an empty `holdings` list are
statements; an omitted field is a gap, and defaulting it would let a limit pass without being tested.
The cash limit is measured on `cash − reserve` (`cash_in_play` in the result). If the user wants to
use money from the reserve, record the release first (`portfolio-risk-monitor`), then size.

## Reading the result

- **`qty` + `binding`** — the size, and which limit produced it. Three limits **cut** the size —
  per-issuer concentration, cluster exposure, cash — because a smaller position is always legal:
  the rules set no minimum size.
- **`entry_window`** — the two prices to trade between, and **which of three floors bound**
  (`min_entry_set_by`: round-trip cost · ATR noise band · trigger). `max_entry` is the stop plus the
  upper edge of `atr_band` in ATR; it is what the size was taken at, which is what makes any fill
  inside the window cost at most 1R. The three `min_entry_from_*` candidates stay in the output even
  when they lose: how close the runner-up came is what a later review cannot reconstruct. The window
  stands **beside** `readings`, not inside it — unlike everything there, it *is* a limit.
- **`verdict`** — `sized` · `no_size` (a limit cut it to zero, `binding` says which) · `no_window`
  (the floor came out above the ceiling: no price both pays for itself and keeps the risk inside 1R)
  · `blocked` · `unresolved_add_on` · `invalid_setup` (no usable ATR).
- **`committed_cap`** — the one limit that **blocks** instead of cutting. It bounds the portfolio's
  aggregate risk, whose lever is how many positions are held, not how big this one is. It is tested
  on the size actually taken, so a position already cut by another limit is not refused twice.
  `headroom_r` is the readable form: how many more positions at full risk fit.
- **`cluster`** — `null` when the name is in no cluster: stated, not silently passed.
- **`readings`** — the round-trip cost in R, and the position a full R would buy. **None of them is
  a limit.** `cost_in_r` is measured at `max_entry`, the widest distance in the window, so it is the
  *lowest* the trade can cost; `entry_cost_cap_r` is where it stops being a reading and starts
  setting the floor, and a name whose spread pushes the floor above the ceiling is one to skip, not
  to widen the stop for.
- **`inputs`** echoes what you passed. Check it against `position-journal state` — the record of the
  user's positions — and the monitor's output: you transcribed those numbers, and nothing downstream
  will catch a slip.

## This skill never

- chooses the stop, or judges whether the setup is any good;
- values the book a second time — market values come from `portfolio-risk-monitor`, or, for a position it did not measure, from the quantity and price you already passed it;
- places or modifies an order.

## Gotchas

- **`unresolved_add_on` is not a bug.** Whether an addition makes the entry base a weighted average
  or leaves the tranches separate is undecided, and the two give different committed risk on the same
  position. Until it is settled (*Unsettled parameters* in the rules), an addition is not sized here.
- **Flooring costs a slice of R on purpose.** 66.67 shares becomes 66, so the trade risks 0.99% of a
  1% budget. Rounding up would spend over the budget, every time, invisibly.
- **`value = R / distance%` holds only before rounding.** With the payload above it gives 2 866.67
  for the full-R position, while 66 shares at the 43.00 ceiling cost 2 838.00. Both are reported;
  neither is wrong.
- **A fresh position contributes `qty × d`, not R** — less, once flooring or a cap has trimmed it. The
  `cap / R` anchor is therefore an upper bound on how many positions fit, not a count.
- **Concentration is measured at market value.** A winner that drifted above the cap on its own is
  never trimmed — but it also stops being addable, which is the cap doing its job, not a glitch.
- **Cash cutting the size is a real answer, not an error.** Under-risking is always allowed; the size
  simply says the account could not fund the full one.
