# Tests — portfolio-risk-monitor

Deterministic, offline regression tests for `scripts/risk.py`. Stdlib `unittest`, no dependencies, no
fixtures — the script fetches nothing and parses no state file, so every input is written inline.

```
python3 -m unittest discover -s trading-plan/skills/portfolio-risk-monitor/tests
```

Written test-first: every behaviour below started as a failing test.

## Provenance of the expected values

There are no golden files to re-capture. Three sources of truth stand behind the numbers:

- **Hand arithmetic.** The canonical shape — base 100, stop 95, market 130, 20 shares → 100 capital at
  risk, 600 given-back profit — is checkable on paper, and it is the case that motivated splitting the
  measures at all (bucketing the whole position reported 700 of capital at risk).
- **A real shape, invented numbers.** The dividend case mirrors a position seen in use (40 shares,
  entry 90.00, DPS 5.00, stop 88.00): base 85.00 sits *under* the stop, so committed and capital risk
  are zero and 280 is pure given-back profit. Reported for weeks as carrying capital risk, because the notes
  compared the raw entry against the corrected stop — that bug is what this test pins.
- **Cross-checks inside the suite.** The identity (`capital + give-back == (market − stop)⁺ × qty`)
  is asserted on all three position shapes, so an arithmetic slip in one branch cannot pass unnoticed.

## What the layers cover

- **Position split** — winner with the stop under the base, loser (the `min` clamp), dividend-adjusted
  base, the identity across all three, and the ex-dividend window valued at the ex-price.
- **Book level** — totals over positions carrying a stop only, stopless positions excluded *with a
  reason*, a missing price marked instead of guessed, a missing ATR costing the volatility reading but
  not the risk numbers, a stop at or above the market raised as an anomaly, and the echo of inputs.
- **Gates** — headroom in R as well as currency, the hard cap passing and breaching (headroom goes
  negative, never clamped), and the soft threshold using a different status vocabulary so it cannot be
  misread as a gate.
- **Proposals** — a legal raise with its effect on the hard cap, a stop moving down, a raise inside the
  trailing floor, no ATR → `unverified` (a hard rule that could not be tested is never "legal"), and a
  proposal for a name absent from the book refused rather than crashed.
- **Drawdown and the Ledger** — peak as the highest equity ever recorded, a new high today becoming
  the peak, a same-day re-run replacing that day's point instead of leaving a phantom peak, an empty
  log reported as `no_history` rather than as "no drawdown", writing opt-in so a what-if run cannot
  enter the Ledger, and an undated run refused. The CLI test pins its own log path: with the default
  path the suite would read the developer's real Ledger whenever it runs from a project root.
- **Anchor mode** — the level derived from a swing low, `no_move` with `inside_floor` when the anchor
  is still too close to price and with `not_above_stop` when structure has not caught up, `unverified`
  without an ATR, an anchor and an explicit stop together refused as ambiguous, and the buffer asked
  for by name when the config lacks it.
- **The two readings** — the governing capital resolved from the latest `weekly` entry while later
  dailies and pre-`reading` entries are ignored; its age counted from the session being evaluated and
  `null` without one; `stale` past the weekly cadence, flagged rather than refused; limits measured
  against the governing reading while the drawdown takes the session's own; `--log` refused bare and
  refused without a session reading; the Ledger block reporting `entries`, `last_as_of` and
  `gap_days` as facts, with no verdict since there is no trading calendar here.
- **Config** — thresholds read from the project-level file; a missing key or file raises `ConfigError`
  naming what is missing. Nothing falls back to a value baked into code: a silent default is a risk
  limit nobody decided.
- **CLI** — payload in on stdin, report out on stdout, exit 0.

## Deliberately out of scope

Market data. Prices and ATR arrive in the payload; whether they are fresh, closed, or contaminated by
an ex-date inside the ATR window belongs to the market-data layer and to the caller holding the event
calendar. See the `Gotchas` in `SKILL.md`.

## Reserve and pinned output

- `test_reserve.py` — a worked example on invented amounts; a deposit changes neither peak, drawdown,
  limits nor size; a deposit recorded late reads the same; every refusal; the `reserve.py` CLI.
- `test_pinned.py`, `pinned_0_11.json` — every field 0.11.0 printed for a Ledger of readings only is
  unchanged. Never re-record them to fit new code.
