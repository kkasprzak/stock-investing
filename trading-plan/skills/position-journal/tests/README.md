# Tests — position-journal

Deterministic, offline regression tests for `scripts/journal.py`. Stdlib `unittest`, no dependencies.

```
python3 -m unittest discover -s trading-plan/skills/position-journal/tests   # ~0.02s
```

## How it stays deterministic

Nothing is frozen, because nothing moves. The script has **no network** and **no clock** — every
event carries its own `--date`, and no read consults today. That is the opposite of
`stock-market-data`, where the wall clock decides whether a candle is complete and Yahoo has to be
captured into fixtures.

Each test builds the log it needs from named helpers (`opened`, `closed`, `stop`, `cancel`,
`dividend`) into a `tempfile` directory, and nothing leaks between cases or touches a real book. The
one set of files is `fixtures/`, for the conversion. The symbols, ISINs (country `ZZ`), quantities,
prices and dates are invented — shaped like real trades, because that is what exercises the folds,
but describing no position anyone holds.

## Layers

- **Transition table** (`TestWrite`) — one test per row of the rule in `SKILL.md`, each asserting the
  `reason` **and** the exit class. The two that matter most are the pair that must never merge:
  `already recorded` is exit 0 so a re-run carries on, while every state refusal is non-zero so the
  flow stops instead of recording a fiction. Also pinned here: an add-on is legal (a second `opened`
  is a tranche, not a duplicate), backdating is allowed only when nothing newer exists for that
  company, and ordering is **per company** — another one's later event does not block this one.
  `TestOrder` holds the rest: trades and stops keep their own order, and an add-on must match the
  position's role and currency.
- **`state`** — the portfolio as the log gives it: tranche sum, weighted
  average, `opened` as the *first* tranche, a closed symbol absent, a re-entry showing only the
  current episode, currencies kept apart.
- **`history`** — never held → `[]`; a closed episode carrying the date and price we left at; an open
  episode carrying `null` on both exit fields rather than omitting them (one shape, no special case);
  a re-entry showing both episodes in order.
- **`held`** — the boundaries, which is where this read earns its place: before the first purchase,
  on the open date, **between tranches** (returning the current size here would treble a dividend),
  **on the close date** (still held — the right is established at that session's close), after the
  close, and between two episodes.
- **Fractional arithmetic** — three tranches of a fractional ETF summing to a clean `9.6666` rather
  than to float noise.
- **Stops** (`TestStops`) — a second different move on the same day is written; the same level again
  is not; a re-run of an earlier session is harmless; `missing` only where the role requires a stop.
- **Dividends** (`TestDividends`) — tomorrow's ex-date blocks nothing today; another amount on the
  same date is an error; entitlement is what was held when the day before the ex-date ended.
- **Types** (`TestTypes`) — a line with a bad value is not an event. The ISIN examples in
  `trading-plan/testdata/isin.json` are passed by `stock-market-data` too.
- **Conversion** (`TestConversion`) — `before-conversion.json` holds what the tool answered before
  ISINs on `legacy.jsonl`; the converted log answers the same. Do not regenerate it from the current
  tool. An unconverted journal is refused by every command, and left byte for byte.
- **`check`** — a clean log passes, a missing file is an empty log rather than a crash, a bad line is
  reported with its number, and the replay uses the same rule as the write path. That last test is
  the point: two copies of the invariant would drift.

## Out of scope on purpose

- **"Did the plan execute."** Non-execution leaves no event by design. A log of what happened cannot
  carry the reason something did not, and the reason is the whole value — so this is not a gap to
  cover with a test but a boundary to keep.
- **Realized results.** `(exit − entry) × qty` per episode is computable from the same events and has
  no consumer yet, so no verb and no test. The prices are on the events precisely so that adding it
  later needs no new field.
- **Anything networked.** There is none.
