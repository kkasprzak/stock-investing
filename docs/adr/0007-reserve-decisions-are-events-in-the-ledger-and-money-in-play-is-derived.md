---
status: "accepted"
date: 2026-12-25
decision-makers: Karol Kasprzak
consulted:
informed:
---

# Reserve decisions are events in the Ledger, and money in play is derived

## Context and Problem Statement

Money paid into the account is not an investment result. Counted as capital, a deposit sets a new
peak, erases a standing drawdown and enlarges every new position. The user keeps it in a reserve and
decides when it goes into play. The broker does not know about the reserve. Where is it recorded, and
what is stored?

## Decision Drivers

* The history already kept must stay readable and mean what it meant.
* A decision is often written down after the day it was taken.
* One place to look: peak and drawdown are computed from the Ledger.

## Considered Options

* Events in the Ledger (`reserve_deposit`, `reserve_release`); money in play computed when read
* Money in play stored in each reading
* A separate file for the reserve

## Decision Outcome

Chosen option: events in the Ledger, money in play computed when read.

* A reading keeps its format, and `capital` keeps meaning the whole account. Old lines are never
  rewritten.
* An event carries its own date, so a deposit recorded late gives the same result as one recorded on
  time. A stored in-play figure would have been wrong until rewritten, and the Ledger is append-only.
* A separate file would have to be kept in step with the Ledger, and a missing one would silently
  read as no reserve.

### Consequences

* Good: without events every result is what it was before.
* Good: an unknown event is an error, so a line cannot drop out of the sums unnoticed.
* Bad: every reader of the Ledger must tell events from readings; `risk.split_ledger` is that one place.
