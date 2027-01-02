---
name: position-journal
description: The record of the portfolio — positions opened and closed, stops set and cancelled at the broker, dividends earned — and what we hold, folded from it. Use whenever the user reports or asks to check anything at the broker that may have changed the book, in any language and however casually — a buy or a sell, being stopped out, a stop moved or gone, the order list, a screenshot, a dividend announcement — and whenever a flow needs the history behind a name ("have we held this before", "when did we leave it", "were we entitled to that dividend"). An append-only log of what happened, never of plans; the portfolio is derived from it and there is no separate state file.
user-invocable: false
---

# position-journal

An append-only log of position events, and the folds over it. Five things are recorded — a position
was opened, a position was closed, a stop was set at the broker, a stop was cancelled, a dividend was
earned — and everything else, the portfolio included, is derived on read. There is no separate state
file. Returns facts (self-describing JSON); the caller judges.

It keeps closed positions too, so a rule like *a stopped-out instrument is not an automatic re-entry
candidate* has data to stand on.

## What to record, and what not

Record what the broker shows has happened, never what someone intends, asks or plans.

| what is in front of you | record |
|---|---|
| a buy order filled | `opened` — the fill price, the day of the trade |
| a sell filled, a stop that triggered included | `closed` — the fill price, never the stop level. No `stop-cancelled` on top when nothing is left: the full close ends the stop. After a partial sale the stop is whatever the broker shows |
| a stop order at a level different from the one on record, or where none was | `stop-set` with the level the broker shows. If the plan named another level, say so |
| no stop order for a position that had one, and the shares are still held | `stop-cancelled`, one for each such position |
| the last session carrying a dividend right has closed and the shares are held | `dividend-earned` |
| a plan or an intention ("raise it to 84 tomorrow") | nothing |
| a review of the day with nothing changed | nothing |
| an order placed and still waiting | nothing |
| a question, a what-if | nothing |

A stop is recorded only from what the broker shows (a screenshot or an equivalent listing). Words
alone ("I put the stops back") are not evidence: ask for the screenshot, in the language the user
wrote in.

Each position has a role. `momentum` requires a stop; `passive` and `observational` may have none.
A missing stop on those is not a cancellation unless one was on record.

**The dividend date is the ex-date** — the first session on which buying no longer gives the right —
not the record date an announcement calls the dividend day (Polish: "dzień dywidendy"). On the Warsaw
exchange, settling T+2, the ex-date is one session before the record date. The entry is written in
the evening after the last session carrying the right, so its date is then tomorrow's.
`--amount-per-share` is gross, in the position's currency.

## Run

```bash
python3 ${CLAUDE_SKILL_DIR}/scripts/journal.py opened --isin ZZ000000TRA3 --symbol TERA.PL --name "Tera Logistics" --role momentum --qty 80 --price 25.00 --currency PLN --date 2024-04-02
python3 ${CLAUDE_SKILL_DIR}/scripts/journal.py closed --isin ZZ000000TRA3 --symbol TERA.PL --qty 80 --price 22.50 --currency PLN --date 2024-04-19
python3 ${CLAUDE_SKILL_DIR}/scripts/journal.py stop-set --isin ZZ000000TRA3 --symbol TERA.PL --level 23.00 --currency PLN --date 2024-04-02
python3 ${CLAUDE_SKILL_DIR}/scripts/journal.py stop-cancelled --isin ZZ000000TRA3 --symbol TERA.PL --date 2024-04-10
python3 ${CLAUDE_SKILL_DIR}/scripts/journal.py dividend-earned --isin ZZ000000TRA3 --symbol TERA.PL --amount-per-share 1.20 --currency PLN --date 2024-04-11

python3 ${CLAUDE_SKILL_DIR}/scripts/journal.py state   [--on 2024-07-15]
python3 ${CLAUDE_SKILL_DIR}/scripts/journal.py history --isin ZZ000000HLM6
python3 ${CLAUDE_SKILL_DIR}/scripts/journal.py held    --isin ZZ000000TRA3 --on 2024-07-15

python3 ${CLAUDE_SKILL_DIR}/scripts/journal.py check                      # replay the whole log through the write rules
```

The ISIN identifies the company — `history` and `held` are asked by it — and the symbol is there to be
read. A broker ticker is turned into its ISIN with `trading-plan:stock-market-data`, or read off
`state`. Every write argument is required.
`--currency` has no default — a EUR position silently read as PLN is a mistake nobody sees. `--date`
is never taken from the clock: a trade's date is the day of the trade, a stop's is the day the broker
shows it (or shows it gone), a dividend's is the ex-date.

`--journal FILE` overrides the default `data/journal.jsonl`, resolved from the working directory.

Write a second `opened` on a name already held and it is an **add-on**, not a duplicate — the
position gains a tranche. Whether a position should be added to at all is a sizing question, not
this skill's.

## Output contract

**`state`** — what we hold.

```json
{"positions": [
  {"symbol": "NOVA.PL", "isin": "ZZ000000NVA8", "name": "Nova Systems", "role": "momentum",
   "qty": 12, "currency": "PLN", "opened": "2024-02-05", "entry": 100.0, "dps": 0,
   "stop_status": "set", "stop_level": 92.0, "stop_as_of": "2024-03-01"}
]}
```

`qty` sums the episode's tranches, `entry` is their weighted average, `opened` is the first tranche's
date. `dps` is the dividends per share earned since the position was opened. `--on DATE` gives the
portfolio as it stood when that day ended — positions, stops and dividends from events dated up to
it; without it, everything recorded counts. `stop_status` is `set`, `missing` (the role requires a stop and none is
on record) or `not_required`. No totals: positions sit in different currencies and summing them would
be a number that looks right.

**`history`** — every episode for one symbol, oldest first. An episode is one holding: opened,
possibly added to, closed.

```json
{"isin": "ZZ000000ZEN1", "symbol": "ZEN.PL", "episodes": [
  {"opened": "2024-03-05", "closed": "2024-04-18", "exit": 55.0, "currency": "PLN"},
  {"opened": "2024-06-11", "closed": null,        "exit": null, "currency": "PLN"}]}
```

Two episodes mean a re-entry. A company never held returns `{"isin": "...", "symbol": null, "episodes": []}`
— an empty list, never an error.

**`held`** — how many shares on a date.

```json
{"isin": "ZZ000000TRA3", "symbol": "TERA.PL", "on": "2024-07-15", "qty_on_date": 0}
{"isin": "ZZ000000VGA2", "symbol": "VEGA.DE", "on": "2024-01-02", "qty_on_date": 4.1111}
```

A count, not a yes/no: entitlement is per share, and a bare `true` invites multiplying by the
position's *current* size. Inclusive at both ends — on the day of a sale the shares sold still count,
unlike `state --on`, which shows the end of that day.
That is not the test for a dividend, which is paid on the shares held when the day before the ex-date
ended; `dividend-earned` applies that test itself.

**writes** — `written`, the echo of the call, and on a refusal the reason.

```json
{"written": true,  "event": "position_closed", "isin": "ZZ000000ACM0", "symbol": "ACME.PL", "as_of": "2024-04-19"}
{"written": false, "reason": "already recorded", "event": "position_closed", "isin": "ZZ000000ACM0",
 "symbol": "ACME.PL", "as_of": "2024-04-19"}
{"written": false, "reason": "no open position", "event": "position_closed", "isin": "ZZ000000ACM0",
 "symbol": "ACME.PL", "as_of": "2024-04-19", "last_event": "position_closed 2024-04-19"}
```

| refusal | meaning | exit |
| --- | --- | --- |
| `already recorded` | the same fact is already in the log | **0** — a re-run is harmless, carry on |
| currency mismatch | a trade, stop or dividend in another currency than the position | 1 |
| conflicting dividend | a second dividend with the same date and another amount | 1 |
| `no open position` | an event for a name we do not hold (a dividend after a close is accepted if the shares were held at the end of the day before the ex-date) | 1 |
| `qty exceeds position` | closing more shares than the episode still holds | 1 |
| `out of order` | a trade dated before the last trade; a stop that differs from the one in force that day and is dated before the last stop record; a full close dated before a stop record (a stop seen later says the shares were still held). Trades and stops keep their own order, and a dividend dated tomorrow blocks neither | 1 |
| `role differs from the position` | an add-on under another role | 1 |
| `no shares held before the ex-date` | a dividend on shares bought on or after the ex-date | 1 |

A bad argument (a wrong ISIN check digit, a date that does not exist) exits 2; a file that cannot be
read as a journal exits 1 with the reason on stderr. Nothing is written in either case.

The exit code is the contract: **0 means carry on, non-zero means stop.** A state refusal is not the
log being difficult — it means the screenshot was read wrong, and the next step would record a
fiction.

## Gotchas

Every one of these cost us something real. None is theoretical.

- **A split order is two fills, and the second one vanishes silently.** The duplicate key is
  `(date, event, isin)`, so a second fill of the same order on the same session reads as a re-run:
  `already recorded`, **exit 0**, nothing written, flow carries on. Recording `30 @ 25.00` then
  `50 @ 25.10` leaves a 30-share position and no warning. **Collapse the fills first** — one event
  per `(date, company, direction)`, quantity summed, price the weighted average. The whole backfill
  was transcribed this way.
- **A stop seen again is not a new event.** The same level is `already recorded`, so `stop_as_of` is
  the day that level was first recorded, not the last day it was seen. A different level is written,
  also on the same day. Within one day the last write wins: a re-run of that day's older screenshot
  cannot be told from a real move back, and the next screenshot puts it right.
- **`--price` is the fill, never the level.** A position we left at a stop was recorded at the stop
  *level* the order carried, not at the price it actually filled at — the two differ by the gap, and
  the note carried the level. A price copied from a daily note or from a stop instruction is not a
  transaction: take it from the transaction screenshot.
- **The default path is relative to the working directory.** Called from anywhere but the repo root,
  `data/journal.jsonl` does not exist, the log reads as empty, and `history` answers `episodes: []` —
  indistinguishable from *we never held this*. That is exactly the answer that put a stopped-out name
  back on the watchlist. Pass `--journal` whenever the working directory is not certain.
- **A partial close is recorded, and the episode continues.** A holding scaled out of months before
  the rules banned scaling out is still a thing that happened. The log holds facts; whether scaling out
  is allowed is the call of the risk rules (`trading-plan:trading-rules`), in the flow that decides —
  not a refusal here. Only `qty` above the
  balance is refused.
- **Compare quantities with a tolerance, never `==`.** A fractional ETF bought in three tranches —
  say 4.1111, 3.2222 and 2.3333 — does not sum to `9.6666` on the last bit.
- **A plan that did not execute leaves no event.** Non-execution has no fact to record, so nothing
  here can answer "did the plan execute" — that belongs to the daily note, which records a
  disposition *with its reason*, and a reason is exactly what a log of what happened cannot hold.

## A journal written before ISINs

Every command refuses it, reads included, and leaves it alone — it is never read as empty. Convert it
into a new file, saying who each symbol is; the old file stays:

```bash
python3 ${CLAUDE_SKILL_DIR}/scripts/journal.py convert --journal data/journal.jsonl --mapping who.json --out data/journal-isin.jsonl
```

```json
{"NOVA.PL": {"isin": "ZZ000000NVA8", "name": "Nova Systems", "role": "momentum"}}
```

The mapping gives one role per symbol, so after a re-entry both holdings carry the same one.
The mapping must cover every symbol in the file, closed positions included. The ISINs and roles are
the user's to give; do not guess them.

## The journal file (`data/journal.jsonl`)

One event per line, chronological, fixed key order so a diff stays readable:

```jsonl
{"as_of":"2024-04-02","event":"position_opened","isin":"ZZ000000TRA3","symbol":"TERA.PL","name":"Tera Logistics","role":"momentum","qty":80,"price":25.00,"currency":"PLN"}
{"as_of":"2024-04-02","event":"stop_set","isin":"ZZ000000TRA3","symbol":"TERA.PL","level":23.00,"currency":"PLN"}
{"as_of":"2024-04-10","event":"stop_cancelled","isin":"ZZ000000TRA3","symbol":"TERA.PL"}
{"as_of":"2024-04-11","event":"dividend_earned","isin":"ZZ000000TRA3","symbol":"TERA.PL","amount_per_share":1.20,"currency":"PLN"}
{"as_of":"2024-04-19","event":"position_closed","isin":"ZZ000000TRA3","symbol":"TERA.PL","qty":80,"price":22.50,"currency":"PLN"}
```

Five event types, no free text and no metadata about the data. Lines are never edited and never
deleted; a mistake is corrected by appending, and `check` replays the whole file through the same
rules the write path uses — one copy of the invariant, so the two cannot drift.

Some mistakes cannot be corrected by appending, a dividend recorded with the wrong amount among them:
the tool refuses a second amount for the same date. Say that the record still holds the old figure;
never edit the file by hand and do not suggest it.
