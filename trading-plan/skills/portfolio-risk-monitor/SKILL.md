---
name: portfolio-risk-monitor
description: Read what the open positions actually have at risk, and validate a stop move before it is recommended — the risk split inside each position, the aggregate caps with their headroom, and whether a proposed tighter stop is legal. Use whenever a flow reports portfolio risk or moves a protective stop (an evening close check raising a trailing stop, a weekly risk read, an ex-dividend stop correction), or for any question of the form "how much risk am I carrying", "what is my heat", "can I raise this stop", "is this trailing stop too tight", "what does the ex-date do to my risk". Reports and validates. Never identifies the structure — you name the swing low, it derives the level; never reclassifies a row, never places orders.
user-invocable: false
---

# Portfolio Risk Monitor

## Purpose

- **What we want** — for every position carrying a stop, a current decomposed read of what is
  genuinely at risk, and a verdict on whether a stop move we are about to make is legal.
- **Why** — a single "risk" number lies in both directions. Summed, it charges a winner's unrealised
  profit as capital at risk and pushes toward trimming positions for the crime of working. Split, it
  depends on bookkeeping the hand does not keep: the hard cap binds a measure that stays monotone
  only while stops move one way and the entry base is corrected in the same move as the stop — done
  by eye that discipline lapses, and a position goes on being reported as risking capital its own
  stop has already retired. The trailing floor fails the same way in reverse: a hard rule applied by
  feel becomes whatever looked tight that evening, and what the floor protects is the unbounded side
  of the distribution.
- **Goals** —
  - The capital-at-risk and given-back-profit parts reported **separately**, with the identity check
    that they sum to the full distance from stop to market.
  - The hard cap read off the committed measure, headroom expressed in R; the soft heat threshold
    read as the signal it is — trailings lagging behind price — whose answer is tightening from
    structure, never partial profit-taking.
  - A proposed stop validated before it is recommended: above the current one, no closer than the
    trailing floor, and corrected for a corporate action together with the base, in one move.
  - The trailing level **derived** from an anchor the caller names, so the only step left to
    judgment is which swing low it is. Most evenings the honest answer is that there is no move.
  - Ex-dividend windows handled explicitly — the raw measure corrected while the window is open, the
    receivable named in equity.
  - Thresholds read from the risk config, the rules behind them from `trading-plan:trading-rules`; a
    breach yields **"no new entries until it clears"**, never an instruction to cut.
  - NOT locating the structural level, NOT reclassifying anything, NOT placing orders.

## Run

```
echo '<payload>' | python3 ${CLAUDE_SKILL_DIR}/scripts/risk.py
python3 ${CLAUDE_SKILL_DIR}/scripts/risk.py --input payload.json
echo '<payload>' | python3 ${CLAUDE_SKILL_DIR}/scripts/risk.py --log daily   # + record this reading
```

The script parses no state files — **you** assemble the payload, it computes. Thresholds come from
`.claude/risk-config.json`, resolved from the working directory (run it from the project root;
`--config FILE` overrides); a missing file or key raises `ConfigError` naming
what is missing. Then **ask the user** (AskUserQuestion) — never supply the limit yourself, a limit
nobody decided is not a limit.

```json
{
  "session_capital": 18437.30,
  "as_of": "2026-06-12",
  "positions": [
    {"symbol": "NOVA.PL", "qty": 40, "entry": 90.00, "dps": 5.00,
     "stop": 88.00, "price": 95.00, "atr": 2.1000},
    {"symbol": "VEGA.DE", "qty": 9.6666, "role": "passive", "stop": null}
  ],
  "proposals": [
    {"symbol": "NOVA.PL", "stop": 90.50},
    {"symbol": "ZEN.PL", "stop": 81.50, "dps": 5.00, "ex_date": "2026-06-15"},
    {"symbol": "HELM.PL", "anchor": 31.20}
  ]
}
```

Where each number comes from:

| field | source |
| --- | --- |
| `qty` `entry` `dps` | `trading-plan:position-journal` `state`; `dps` is what is due; a dividend not yet gone ex only once the stop reflects it (`references/corporate-actions.md`) |
| `stop` | the **live** pending stop from the account read — on drift the risk is the level in the market, not ours |
| `price` | last **closed** close from the market-data layer, never a forming candle |
| `atr` | Wilder ATR on that same interval, from the market-data layer — **never computed here** |
| `session_capital` | the value of the **whole account** from the broker read — positions incl. stopless, plus all cash. **Never subtract the reserve yourself**: the script does it from the Ledger, and doing it twice understates everything |
| `ex_window_dps` | only while a stop has been cut for an ex-date the price has not reached yet |
| `as_of` | the session date being evaluated — the date of the closed candle you are reading |
| `proposals` | the stop moves you are considering, before you recommend them |

A proposal carries **either** an explicit `stop` or an `anchor` — the swing low, from which the level
is derived as `anchor − trailing_buffer_atr × ATR`. Both at once is refused as ambiguous.

An anchor should also carry **`lowest_low_since_anchor`** — the lowest low printed after that swing
low, which the market-data layer reports beside it. Below the anchor means price has traded through
the level, so it is no longer structure and the move is refused as `anchor_undercut`, before the
floor is even measured. The field is optional only because it cannot be invented: omit it and the
anchor rule simply goes unchecked, which is not the same as passing it.

A proposal that takes a stop **down** is legal only as a dividend correction, and then it must carry
the resulting `dps` — the running total, cumulative across dividends — and the `ex_date`. Without
both, the move is refused.

## The Ledger

The only memory this skill has: one line per recorded run in `data/ledger.jsonl`, resolved from the working directory
(`--ledger FILE` overrides)
— date, kind of reading, capital (the whole account), committed risk, heat — and one line per
decision about the reserve. Account history, so it belongs in the repo as kept state; it is not a cache.

It carries **both readings of capital**. Every limit is measured against the **governing capital** —
the money in play at the latest entry marked `reading: "weekly"` — which the script resolves from the Ledger itself, so no
caller can hand in the wrong number. The payload's `session_capital` is today's reading and feeds only
the drawdown and what gets written back. Frozen for decisions, fresh for measurement.

**No weekly reading in the Ledger means no governing capital, and the run stops** rather than
measuring limits against whatever was read today.

Reading is free; **writing is opt-in and names its kind — `--log weekly` or `--log daily`.** A bare
`--log` is refused: the script cannot tell which flow called it, and guessing `daily` would mean the
governing reading never gets recorded, silently. What-if runs are never logged.

## The reserve

Money on the account that is not in play: paid in, and waiting for the user to put it to work. It
counts neither toward the limits nor toward peak and drawdown (*Cash* in `trading-plan:trading-rules`).

```
python3 ${CLAUDE_SKILL_DIR}/scripts/reserve.py deposit --amount N --date YYYY-MM-DD
python3 ${CLAUDE_SKILL_DIR}/scripts/reserve.py release --amount N --date YYYY-MM-DD
python3 ${CLAUDE_SKILL_DIR}/scripts/reserve.py show
```

**Record only on the user's decision** — never infer a deposit from a jump in the account value, and
never release to make a position fit.

- **`deposit`** — new money goes to the reserve. Its date is the date of the first reading that shows
  the money, so it can be recorded late without changing any result.
- **`release`** — money moves from the reserve into play. Limits rise at once; the drawdown in percent
  does not move, because the peak rises by the same factor as the money in play.
- There is no move back from play into the reserve. Proceeds of a sale stay in play.

**A wrong entry** (a mistyped amount, a wrong date): remove that reserve line from the Ledger file and
record it correctly — only on the user's explicit instruction. Readings are never edited, and a release
is not a way to correct a mistake. The same holds for two real payments of one amount on one date,
which the script takes for one: replace the line with a single entry carrying their sum.

The script refuses an amount that is not positive and a release larger than the reserve. The same
entry twice is `already recorded`, not an error. `--ledger FILE` overrides, as for `risk.py`.

## Reading the result

- **`gates.committed_cap.status`** — `pass` / `breach`. A breach means **no new entries until it
  clears**. It is never an instruction to cut a position.
- **`gates.heat_signal.status`** — `below` / `above`. The vocabulary differs because this is not a
  gate. `above` says trailing stops have fallen behind price; the answer is tightening a stop from
  structure, never taking part of the profit.
- **`proposals[].verdict`** — `legal` / `illegal` / `no_move` / `unverified` / `unknown_position` /
  `ambiguous_proposal`.
  **`no_move` is the common answer to an anchor**, and it is not a refusal: `anchor_undercut` means a
  later session traded below the low, so it is no longer structure — wait for a new one; `inside_floor`
  means the anchor still sits too close to price — wait for the next swing low; `not_above_stop` means
  structure has not caught up with the stop already in the market. None is a rule being broken. One
  invariant decides it: **risk per share may not increase.** A raise shrinks it; a dividend correction moves the
  stop and the base down together and leaves it alone; anything else grows it. `unverified` means a
  hard rule could not be tested — no ATR for the floor, or no `ex_date` for a correction. It is not a
  green light.
- **`account`** — `account_value` (the whole account), `reserve`, and `in_play`, their difference.
  `governing_capital`, `drawdown.equity` and every percentage are in-play money.
- **`ledger`** — facts about the file, no verdict (readings only, reserve entries not counted): `entries`, `last_as_of`, `gap_days` and the
  `governing_capital` in force with its `age_days` and `stale` flag. There is no trading calendar
  here, so a Monday always sits three calendar days after a Friday with nothing missed — read
  `gap_days` accordingly; more than a weekend means an evening was skipped, and a Peak computed from
  a holed series understates every later drawdown. `stale` means a weekly was missed: it is flagged,
  not refused, because a week-old basis beats no basis.
- **`drawdown`** — `peak`, `peak_date`, `dd_pct` (negative), and `status`: `within` / `beyond` /
  `no_history`. **This is a reading, not a gate.** What a deep drawdown should trigger is not settled
  in the rules (`trading-plan:trading-rules`), so `beyond` blocks nothing here — surface it and let
  the user decide. `no_history` means the Ledger is empty: not "no drawdown", which would be false comfort.
- **`positions[].market_value`** — what each position is worth at the actual market price. The
  pre-trade exposure limits are read off these, so nothing downstream has to value the book a second
  time.
- **`anomalies`** — non-empty means a stop sits at or above the last close, so every measure for that
  name is zero because it *should already have filled*. Reconcile against the account before reading
  that zero as calm.
- **`identity_ok: false`** on any position — the inputs contradict themselves. Stop and find out why
  before quoting any number from that run.
- **`totals_complete: false`** — the totals understate the book. Carry that into the note; never
  present them as whole.
- **`inputs`** echoes what you passed. Check it against `position-journal state` before using the output: you
  transcribed those numbers, and nothing else in the chain will catch a slip.

## This skill never

- identifies the structure — the caller picks the swing low and passes it in, with the lowest low
  printed since it; this skill has no candles, only those numbers, a price and an ATR;
- reclassifies a watchlist row or a position's role;
- places or modifies an order.

## Gotchas

Each of these has actually happened.

- **Never recompute ATR.** Three definitions were live in one project at once — Wilder(14), a plain
  mean of 14 TRs, a plain mean of 20 — and on a real decision they disagreed about whether a stop
  move was legal: one put the trailing floor 0.09 below the proposed stop, the other put it 0.60
  above. Same candles, opposite verdicts on a hard rule. The number comes from the data layer.
- **An unadjusted base reports risk the stop has already retired.** A position whose stop and base
  were both cut for a dividend was carried for weeks as risking capital, because the notes compared
  the *raw* entry to the *corrected* stop. Always pass `dps`.
- **The heat total is identical under both base conventions — only the split moves.** A total that
  looks right proves nothing about the split beneath it, so never sanity-check the split by its sum.
- **A stop above the market reads as zero risk.** Arithmetically true and completely misleading: it
  means the stop should already have filled, not that the position is safe. The report names it in
  `anomalies` rather than leaving a calm-looking zero.
- **Passive and observational positions are capital, not risk.** They are excluded from every risk
  measure and included in `capital` on purpose (the reserve is not: it is not at work) — dropping them from capital instead would inflate
  every percentage in the report.
- **A forming candle distorts the price and the ATR at once.** Use the last closed candle; the data
  layer flags which is which.
- **An ex-date inside the ATR window inflates the ATR itself.** Provider candles are unadjusted, so a
  mechanical gap enters True Range as volatility that never happened. You hold the calendar — check.
- **`identity_ok` is computed on unrounded values.** Re-adding the rounded fields by hand can differ
  by a grosz; that is presentation, not a broken identity.
- **Missing ATR costs the readings, not the risk numbers.** `totals_complete` stays true, but any
  proposal for that name comes back `unverified` — a hard rule that could not be tested.

## Reference files

Read them when the situation calls for it, not on every run:

- **`references/corporate-actions.md`** — when an ex-date is in play for a position: what the payload
  carries for the correction (`dps`, `ex_date`, `ex_window_dps`) and the mistakes it catches.
- **`trading-plan:trading-rules`** — when a number looks wrong, when someone asks why a measure is
  defined the way it is, or before changing the arithmetic: the rules and the glossary behind every
  measure here.
