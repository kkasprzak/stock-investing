# stock-investing

A Claude Code marketplace for reading a stock before you buy it — the boring, repeatable part of
equity analysis, packaged so it runs the same way every time.

## Why this exists

Discretionary stock analysis drifts. The same chart reads bullish on a good day and toppy on a bad
one, ATR gets eyeballed instead of computed, and "what were this company's numbers again" turns
into forty minutes of tabs. These skills fix the parts that should never have been judgment calls:
where the data comes from, what shape the answer takes, and what the analysis is not allowed to say.

Useful to you if you pick individual stocks and want your own process to be reproducible — whether
that runs in a retirement account, a taxable brokerage account, or a spreadsheet.

## Plugins

### `trading-plan`

The analysis layer of a trading plan. Seven skills — three read **one instrument in isolation**, the
fourth remembers what you held, the fifth reads what your open positions have at risk, the sixth sizes
a new position before it is opened, the seventh holds the rules the others apply:

| skill | what it does |
|---|---|
| `stock-market-data` | Fetches delayed daily / weekly / monthly OHLC candles and Wilder ATR for instruments named by ISIN (GPW / XETRA / US); the vendor's symbol comes from a shared ISIN-keyed symbol map, and the same skill translates a broker's ticker to its ISIN and back. Asks your project's own candle store first (one CSV per ISIN under `data/market-data/`, filled only by importing Stooq exports with `import_quotes.py`), and Yahoo only for the sessions the store lacks. The single place ATR is computed, so two callers never disagree on the same number. |
| `instrument-analysis` | A purely technical read of one instrument from a candle snapshot: trend, momentum, key levels, condition, invalidation, an implied stop, and a 0-10 setup score. Emits a strict ten-line contract with closed vocabularies, so an orchestrator can parse it. |
| `instrument-research` | Web-sourced company facts, one facet at a time: `events` (earnings, ex-dividend, buybacks, overhang, contested control), `fundamentals`, or `news`. Every date and number carries its source, or is marked `[UNVERIFIED]` — never inferred. A buyback's status names the company report it rests on, and is `[UNVERIFIED]` when a later event is known only from a search summary. |
| `position-journal` | An append-only log of positions opened and closed, stops set and cancelled at the broker, and dividends earned. The portfolio is derived from it: what you hold with its stop and dividends, every episode of one company, and how many shares you held on a given date — so *have we owned this before, and when did we leave it* still has an answer after a position is gone. |
| `portfolio-risk-monitor` | What the open positions actually have at risk, split inside each position into capital at risk and profit that would be given back, with a hard cap on committed risk and a soft heat signal measured against a weekly reading of the money in play. A reserve keeps deposited money out of the limits, the peak and the drawdown until you release it. Validates a proposed stop move before it is recommended — above the current stop, outside the trailing floor, or an exact ex-dividend correction — and derives a trailing level from a swing low you name. Keeps a Ledger of readings and reserve decisions for peak and drawdown. |
| `position-sizing` | Turns a stop you have already planned into a share count and a pre-trade verdict. Sizes from R at the ceiling of the entry window, so any fill inside it stays within 1R, then cuts by whichever limit binds first — per-issuer concentration, cluster exposure, cash — and names it. Derives the entry window from the highest of three floors (round-trip cost, ATR noise band, trigger), and blocks the entry when it would breach the cap on committed risk. Never chooses the stop and never sizes an add-on. |
| `trading-rules` | The glossary and the risk rules of a fixed-fractional plan, with the reason behind each: sizing from R and the stop distance, stops from structure that only move up, the entry window, portfolio heat split into capital risk and give-back, the caps on committed risk, issuer and cluster, corporate events and cash. Answers "should I sell half at +15%" or "my heat is over the threshold, what now" from the rules, and says which tool applies which one. The limits in the text are the author's; the tools read yours from `.claude/risk-config.json`. |

**What they deliberately do not do:** place orders, connect to a broker, choose a stop, or tell
you to buy or sell anything. They take data in and return findings. Every portfolio decision
belongs to you or to whatever calls them.

`position-journal` and `portfolio-risk-monitor` are the two skills that hold anything of yours, and
neither reads your accounts: you tell them what happened and they record it. The journal is
`data/journal.jsonl`, the risk Ledger `data/ledger.jsonl`, and the risk thresholds
`.claude/risk-config.json` — plain files in your own working directory that never leave it. The
monitor and `position-sizing` share that config and ship with no thresholds: without it they stop and
name what is missing.

## How repeatable is a chart read?

Measured on 2026-12-28 with trading-plan 0.12.4, `claude-sonnet-5-5` and Claude Code 2.1.358: four
charts, each read five times by `instrument-analysis`. These are figures from an eval run; everyday use
may differ in cost and time.

| what | result |
|---|---|
| Repeatability | 20 of 20 reads gave the same trend, momentum and status as the most common read of that chart |
| Cost of one read | about $0.11, estimated from list prices |
| Time of one read | about 9 seconds |

What these numbers do not say:

- **Repeatable is not the same as right.** They show that the answer stays the same, not that it is
  correct.
- The four charts were fairly obvious ones. A less clear chart may give less consistent reads.
- Every read of a chart got exactly the same input file. Different input data can change the answer.
- **Price levels did move.** The 0-10 score was the same in all five reads of every chart, but the
  implied stop differed between reads on three of the four charts, on one of them by about 11%. Do
  not take a stop from a single read as settled.

The four charts are not published. The evals that are public live in
[trading-plan/evals](trading-plan/evals/README.md).

## Install

```bash
claude plugin marketplace add kkasprzak/stock-investing
claude plugin install trading-plan@stock-investing
```

Skills fire automatically when a task needs them — ask for a ticker's close, an ATR, a technical
read, or a company's next earnings date.

Python 3, standard library only. No API key, no account, no paid data feed.

### Symbol map

`trading-plan/skills/stock-market-data/scripts/symbols.json` maps ISIN to each source's ticker and
ships with ~155 instruments, mostly GPW. Add your own: one entry per ISIN with `name` and
`symbols: {xtb, yahoo}`. The ISIN is the key because it survives renames. Quotes are asked for by
ISIN; an ISIN without a `yahoo` symbol gets no Yahoo data (`unmapped`), because nothing is guessed
from the broker's ticker.

## Tests

```bash
make test                                      # every skill's offline suite
RUN_LIVE_SMOKE=1 python3 -m unittest discover -s trading-plan/skills/stock-market-data/tests
```

The offline suites run in well under a second — `stock-market-data` against frozen fixtures,
`position-journal` and `portfolio-risk-monitor` against none at all, since they have no network and
no clock. The
`stock-market-data` suite covers the importer too: real Stooq exports parsed and pinned, and
`import_quotes.py` run end to end on a temporary store. The live smoke test
hits the data provider and is opt-in.

## Disclaimer

**This is not investment advice.**

These skills produce technical levels, stop prices, ATR values, and a numeric setup score. Those
are outputs of a mechanical procedure, not recommendations, and they carry no opinion about whether
any instrument is worth owning. Nothing here is a solicitation to buy or sell a security, and none
of it accounts for your circumstances, objectives, or risk tolerance.

Specific limits worth knowing before you rely on any number:

- **Market data is delayed** (~15 minutes) and comes from a free public endpoint that can be wrong,
  incomplete, or unavailable. Prices are unadjusted, so they do not reconcile with
  dividend-adjusted series.
- **`instrument-research` reads the open web.** Facts are sourced or explicitly marked unverified,
  but sources are not authoritative, and a company's own filings always take precedence.
- **A score is a signal, not a gate.** Nothing in this repository has been validated as
  profitable, and no backtest is included.

Trading carries risk of loss, including total loss of capital. Verify every figure against your
broker and the company's official disclosures before acting on it. You alone are responsible for
your decisions.

## License

MIT
