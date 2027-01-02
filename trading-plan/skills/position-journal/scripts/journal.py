#!/usr/bin/env python3
"""position-journal: an append-only log of position events, and the folds over it.

Records what happened — a position was opened or closed, a stop was set or cancelled at the
broker, a dividend was earned — and derives everything else from that log: what we hold, whether
a name was ever ours, and how many shares we held on a given date.

It never records what was *supposed* to happen: a plan that did not execute leaves no event.

Text exists only in the arguments and in the file. Both are turned into types at once, or refused.

Run:   python3 journal.py <command> [options]
Tests: python3 -m unittest discover -s <skill>/tests
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import sys
from dataclasses import dataclass, field, fields
from datetime import date
from enum import Enum
from typing import ClassVar, Dict, List, Optional, Tuple

# cwd-relative, like risk.py — so the skill works the same in a repo or in a plugin.
DEFAULT_JOURNAL = os.path.join(os.getcwd(), "data", "journal.jsonl")

# Fractional share counts (9.6666) summed from tranches never land on the last digit.
# Quantities are compared with a tolerance, never with ==.
TOL = 1e-6


class JournalError(Exception):
    """The file cannot be read as a journal. Nothing is answered and nothing is written."""


def _r(x, n=4):
    """Round for reading. Float noise is not information."""
    return round(x + 0.0, n)


def _count(x):
    """Share counts as people write them: 15 for shares, 9.6666 for a fractional ETF.

    Every line of the log carries one of these forever, and `50.0` for fifty shares reads as
    an artefact of the parser rather than as the count.
    """
    v = _r(x)
    return int(v) if v == int(v) else v


# --- values ------------------------------------------------------------------
# The journal keeps its own types rather than importing stock-market-data's: the two are meant
# to be separable. trading-plan/testdata/isin.json holds the examples both ISIN types pass.

@dataclass(frozen=True)
class Isin:
    """What identifies a company here: format and check digit both verified."""

    value: str

    def __post_init__(self):
        if not isinstance(self.value, str) or not re.fullmatch(r"[A-Z]{2}[A-Z0-9]{9}[0-9]", self.value):
            raise ValueError("ISIN {!r} is not 2 letters, 9 letters/digits and a digit".format(self.value))
        digits = "".join(str(int(ch, 36)) for ch in self.value)
        total = 0
        for i, ch in enumerate(reversed(digits)):
            n = int(ch) * (2 if i % 2 else 1)
            total += n // 10 + n % 10
        if total % 10:
            raise ValueError("ISIN {!r} has a wrong check digit".format(self.value))


@dataclass(frozen=True)
class Symbol:
    """A ticker, for people to read. It identifies nothing."""

    value: str

    def __post_init__(self):
        if not isinstance(self.value, str) or not re.fullmatch(r"[A-Z0-9][A-Z0-9._-]*", self.value):
            raise ValueError("symbol {!r} is not a ticker such as NOVA.PL".format(self.value))


@dataclass(frozen=True)
class Name:
    value: str

    def __post_init__(self):
        if not isinstance(self.value, str) or not self.value.strip():
            raise ValueError("name must not be empty")


@dataclass(frozen=True)
class Currency:
    value: str

    def __post_init__(self):
        if not isinstance(self.value, str) or not re.fullmatch(r"[A-Z]{3}", self.value):
            raise ValueError("currency {!r} is not a three-letter code such as PLN".format(self.value))


def _positive(what, value):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
        raise ValueError("{} {!r} is not a positive number".format(what, value))
    return value


@dataclass(frozen=True)
class Price:
    """Money for one share: a fill price, a stop level or a dividend."""

    value: float

    def __post_init__(self):
        object.__setattr__(self, "value", float(_positive("price", self.value)))


@dataclass(frozen=True)
class Quantity:
    """A number of shares; fractional ones exist. A number read from the file is kept as written:
    rounding it there could leave open a position that was closed."""

    value: float

    def __post_init__(self):
        _positive("quantity", self.value)


class Role(Enum):
    MOMENTUM = "momentum"
    PASSIVE = "passive"
    OBSERVATIONAL = "observational"

    @property
    def requires_stop(self):
        return self is Role.MOMENTUM


def _day(text):
    if not isinstance(text, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", text):
        raise ValueError("date {!r} is not YYYY-MM-DD".format(text))
    return date.fromisoformat(text)


# --- events ------------------------------------------------------------------
# One type per event. The order of the fields is the order of the keys in the file.

@dataclass(frozen=True)
class Opened:
    NAME: ClassVar[str] = "position_opened"
    as_of: date
    isin: Isin
    symbol: Symbol
    name: Name
    role: Role
    qty: Quantity
    price: Price
    currency: Currency


@dataclass(frozen=True)
class Closed:
    NAME: ClassVar[str] = "position_closed"
    as_of: date
    isin: Isin
    symbol: Symbol
    qty: Quantity
    price: Price
    currency: Currency


@dataclass(frozen=True)
class StopSet:
    NAME: ClassVar[str] = "stop_set"
    as_of: date
    isin: Isin
    symbol: Symbol
    level: Price
    currency: Currency


@dataclass(frozen=True)
class StopCancelled:
    NAME: ClassVar[str] = "stop_cancelled"
    as_of: date
    isin: Isin
    symbol: Symbol


@dataclass(frozen=True)
class DividendEarned:
    NAME: ClassVar[str] = "dividend_earned"
    as_of: date                       # the ex-date
    isin: Isin
    symbol: Symbol
    amount_per_share: Price
    currency: Currency


OPENED, CLOSED = Opened.NAME, Closed.NAME
EVENTS = {cls.NAME: cls for cls in (Opened, Closed, StopSet, StopCancelled, DividendEarned)}
PARSERS = {"as_of": _day, "isin": Isin, "symbol": Symbol, "name": Name, "role": Role,
           "qty": Quantity, "price": Price, "level": Price, "amount_per_share": Price,
           "currency": Currency}


def parse(line):
    """A line of the file (as a dict) into its event, or ValueError."""
    if not isinstance(line, dict) or line.get("event") not in EVENTS:
        raise ValueError("not a known event")
    cls = EVENTS[line["event"]]
    wanted = [f.name for f in fields(cls)]
    if set(line) != set(wanted) | {"event"}:
        raise ValueError("{} takes exactly: {}".format(cls.NAME, ", ".join(wanted)))
    return cls(**{name: PARSERS[name](line[name]) for name in wanted})


def serialise(event):
    out = {"as_of": event.as_of.isoformat(), "event": event.NAME}
    for f in fields(event):
        if f.name != "as_of":
            value = getattr(event, f.name)
            out[f.name] = value.value
    return out


# --- the log -----------------------------------------------------------------

def _lines(path):
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as f:
        numbered = [(i, line) for i, line in enumerate(f, start=1) if line.strip()]
    out = []
    for i, line in numbered:
        try:
            out.append((i, json.loads(line)))
        except ValueError:
            raise JournalError("{} line {}: not JSON".format(path, i))
    return out


def _is_legacy(line):
    return isinstance(line, dict) and line.get("event") in (OPENED, CLOSED) and "isin" not in line


def load(path):
    lines = _lines(path)
    if any(_is_legacy(line) for _, line in lines):
        raise JournalError("{} is a journal without ISINs. Convert it first: journal.py convert "
                           "--journal OLD --mapping MAP.json --out NEW. Nothing was changed.".format(path))
    events = []
    for i, line in lines:
        try:
            events.append(parse(line))
        except ValueError as e:
            raise JournalError("{} line {}: {}".format(path, i, e))
    return events


def append(path, event):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    unfinished = False                      # a last line without its newline, from a hand edit
    if os.path.exists(path) and os.path.getsize(path):
        with open(path, "rb") as f:
            f.seek(-1, os.SEEK_END)
            unfinished = f.read(1) != b"\n"
    with open(path, "a", encoding="utf-8") as f:
        if unfinished:
            f.write("\n")
        f.write(json.dumps(serialise(event), ensure_ascii=False) + "\n")


# --- the fold ----------------------------------------------------------------

@dataclass
class Episode:
    """One holding: opened, possibly added to, then closed. A name held twice has two of them,
    which is the whole point: the second one is a re-entry."""

    tranches: List[Opened] = field(default_factory=list)
    closes: List[Closed] = field(default_factory=list)
    stops: List[object] = field(default_factory=list)      # StopSet and StopCancelled, in order
    closed: Optional[date] = None

    @property
    def opened(self):
        return self.tranches[0].as_of

    @property
    def currency(self):
        return self.tranches[0].currency

    @property
    def stop(self):
        """The stop in force, or None."""
        return self.stop_on(date.max)

    def stop_on(self, day):
        """The stop in force at the end of `day`, or None."""
        seen = [e for e in self.stops if e.as_of <= day]
        return seen[-1] if seen and isinstance(seen[-1], StopSet) else None

    @property
    def exit(self):
        return self.closes[-1].price.value if self.closed else None

    def balance(self):
        """Shares still held: everything bought, less everything sold."""
        return (sum(t.qty.value for t in self.tranches)
                - sum(c.qty.value for c in self.closes))

    def at_end_of_day_before(self, day):
        """Shares held when the day before `day` ended: what a dividend going ex on `day` is paid on."""
        return (sum(t.qty.value for t in self.tranches if t.as_of < day)
                - sum(c.qty.value for c in self.closes if c.as_of < day))

    def entry(self):
        """Weighted average over the episode's tranches.

        Whether an add-on should average into `entry` or be counted as a separate tranche is an
        open question in the risk rules (trading-plan:trading-rules, Unsettled parameters). Until
        it is settled the rules say to compute on the whole position — which is this.
        """
        q = sum(t.qty.value for t in self.tranches)
        return _r(sum(t.qty.value * t.price.value for t in self.tranches) / q)


def episodes_for(events, isin):
    episodes, current = [], None
    for e in events:
        if e.isin != isin:
            continue
        if isinstance(e, Opened):
            if current is None:
                current = Episode()
                episodes.append(current)
            current.tranches.append(e)
        elif current is None:
            continue
        elif isinstance(e, Closed):
            current.closes.append(e)
            if abs(current.balance()) <= TOL:
                current.closed = e.as_of
                current = None
        elif isinstance(e, (StopSet, StopCancelled)):
            current.stops.append(e)
    return episodes


def open_episode(events, isin):
    episodes = episodes_for(events, isin)
    if episodes and episodes[-1].closed is None:
        return episodes[-1]
    return None


def dividends(events, isin, episode):
    """The dividends paid on this holding: those that went ex while its shares were held."""
    return [e for e in events
            if isinstance(e, DividendEarned) and e.isin == isin
            and episode.at_end_of_day_before(e.as_of) > TOL]


def last_event(events, isin):
    """The latest trade or stop event. A dividend is left out: it is dated tomorrow when it is
    written, and must not make today's stop or close look late."""
    evs = [e for e in events if e.isin == isin and not isinstance(e, DividendEarned)]
    return evs[-1] if evs else None


def _describe(event):
    """The log's view of a position, for a human reading a refusal."""
    return "{} {}".format(event.NAME, event.as_of.isoformat())


# --- reads -------------------------------------------------------------------

def _isins(events):
    return {e.isin for e in events}


def state(events, on=None):
    """A — what we hold. With `on`, what we held when that day ended: only events dated up to it."""
    if on is not None:
        events = [e for e in events if e.as_of <= on]
    positions = []
    for isin in _isins(events):
        episode = open_episode(events, isin)
        if episode is None:
            continue
        latest = episode.tranches[-1]
        stop = episode.stop
        dps = sum(d.amount_per_share.value for d in dividends(events, isin, episode))
        positions.append({
            "symbol": latest.symbol.value,
            "isin": isin.value,
            "name": latest.name.value,
            "role": latest.role.value,
            "qty": _count(episode.balance()),
            "currency": episode.currency.value,
            "opened": episode.opened.isoformat(),
            "entry": episode.entry(),
            "dps": _count(dps),
            "stop_status": ("set" if stop else
                            "missing" if latest.role.requires_stop else "not_required"),
            "stop_level": stop.level.value if stop else None,
            "stop_as_of": stop.as_of.isoformat() if stop else None,
        })
    return {"positions": sorted(positions, key=lambda p: (p["symbol"], p["isin"]))}


def _symbol_of(events, isin):
    symbols = [e.symbol.value for e in events if e.isin == isin]
    return symbols[-1] if symbols else None


def history(events, isin):
    """B — was this name ever ours, and when did we leave."""
    return {"isin": isin.value,
            "symbol": _symbol_of(events, isin),
            "episodes": [{"opened": e.opened.isoformat(),
                          "closed": e.closed.isoformat() if e.closed else None,
                          "exit": e.exit,
                          "currency": e.currency.value}
                         for e in episodes_for(events, isin)]}


def held(events, isin, on):
    """C — how many shares we held on a date.

    Inclusive at both ends: on the day of a sale the answer still counts the shares sold. This is
    not the test for a dividend, which is paid on what was held when the day before the ex-date
    ended.

    Returns a count, not a yes/no — entitlement is per share, and a bare `true` invites
    multiplying by the position's *current* size.
    """
    count = 0
    for episode in episodes_for(events, isin):
        if episode.opened <= on and (episode.closed is None or on <= episode.closed):
            count = _count(sum(t.qty.value for t in episode.tranches if t.as_of <= on)
                           - sum(c.qty.value for c in episode.closes if c.as_of < on))
            break
    return {"isin": isin.value, "symbol": _symbol_of(events, isin), "on": on.isoformat(),
            "qty_on_date": count}


# --- writes ------------------------------------------------------------------

def _dividend_refusal(events, candidate):
    for e in events:
        if isinstance(e, DividendEarned) and (e.isin, e.as_of) == (candidate.isin, candidate.as_of):
            if (e.amount_per_share, e.currency) == (candidate.amount_per_share, candidate.currency):
                return "already recorded", False
            return "conflicting dividend", True
    for episode in episodes_for(events, candidate.isin):
        if episode.at_end_of_day_before(candidate.as_of) > TOL:
            if candidate.currency != episode.currency:
                return "currency mismatch", True
            return None, False
    if open_episode(events, candidate.isin) is None:
        return "no open position", True
    return "no shares held before the ex-date", True


def _last_date(events, isin, kinds):
    """Trades keep order among trades and stops among stops; each is read from its own screen."""
    return max((e.as_of for e in events if e.isin == isin and isinstance(e, kinds)), default=None)


def _stop_refusal(events, candidate):
    """A stop is compared with the one in force on the day it speaks of, not with today's."""
    day = candidate.as_of
    current = open_episode(events, candidate.isin)
    covering = next((e for e in reversed(episodes_for(events, candidate.isin))
                     if e.opened <= day and (e.closed is None or day <= e.closed)), None)
    last = _last_date(events, candidate.isin, (StopSet, StopCancelled))
    if covering is not None:
        if isinstance(candidate, StopSet) and candidate.currency != covering.currency:
            return "currency mismatch", True
        seen = covering.stop_on(day)
        level = candidate.level if isinstance(candidate, StopSet) else None
        if level == (seen.level if seen else None):
            return "already recorded", False
    stale = last is not None and day < last
    # A line written before, which the log has since moved past, is a re-run of an earlier session.
    if candidate in events and (current is None or stale):
        return "already recorded", False
    if stale:
        return "out of order", True
    if current is None:
        return "no open position", True
    if day < current.opened:
        return "out of order", True
    return None, False


def _trade_refusal(events, candidate):
    key = (candidate.as_of, candidate.NAME, candidate.isin)
    if any((e.as_of, e.NAME, e.isin) == key for e in events):
        return "already recorded", False

    previous = _last_date(events, candidate.isin, (Opened, Closed))
    if previous is not None and candidate.as_of < previous:
        return "out of order", True

    episode = open_episode(events, candidate.isin)
    if isinstance(candidate, Closed):
        if episode is None:
            return "no open position", True
        if candidate.qty.value - episode.balance() > TOL:
            return "qty exceeds position", True
        stop_seen = _last_date(events, candidate.isin, (StopSet, StopCancelled))
        full = episode.balance() - candidate.qty.value <= TOL
        if full and stop_seen is not None and candidate.as_of < stop_seen:
            return "out of order", True       # a stop seen later says the shares were still there
    if episode is not None:
        if candidate.currency != episode.currency:
            return "currency mismatch", True
        if isinstance(candidate, Opened) and candidate.role != episode.tranches[-1].role:
            return "role differs from the position", True

    return None, False


def refusal(events, candidate):
    """Why this event may not be appended, or None.

    Returns (reason, fatal). `already recorded` is not fatal — a re-run is harmless and the
    caller should carry on. A state refusal is fatal: it means the screenshot was misread.
    """
    if isinstance(candidate, DividendEarned):
        return _dividend_refusal(events, candidate)
    if isinstance(candidate, (StopSet, StopCancelled)):
        return _stop_refusal(events, candidate)
    return _trade_refusal(events, candidate)


def write(path, candidate):
    """Append unless the log forbids it. Returns (payload, exit_code)."""
    events = load(path)
    reason, fatal = refusal(events, candidate)

    echo = {"event": candidate.NAME, "isin": candidate.isin.value,
            "symbol": candidate.symbol.value, "as_of": candidate.as_of.isoformat()}

    if reason is None:
        append(path, candidate)
        return dict({"written": True}, **echo), 0

    payload = dict({"written": False, "reason": reason}, **echo)
    previous = last_event(events, candidate.isin)
    if fatal and previous is not None:
        payload["last_event"] = _describe(previous)
    return payload, (1 if fatal else 0)


def replay(events):
    """Every event through the same rule the write path uses.

    Sharing the rule with `write` is deliberate — two copies of the invariant would drift.
    """
    problems, seen = [], []
    for i, e in enumerate(events, start=1):
        reason, _ = refusal(seen, e)
        if reason is not None:
            problems.append({"line": i, "reason": reason, "event": e.NAME,
                             "symbol": e.symbol.value, "as_of": e.as_of.isoformat()})
        seen.append(e)
    return problems


def check(path):
    events = load(path)
    problems = replay(events)
    return {"file": path, "events": len(events), "ok": not problems, "problems": problems}


# --- conversion --------------------------------------------------------------

def convert(source, mapping_path, out):
    """A journal written before ISINs, plus who each symbol is, into a new file.

    The source is only read. Closed positions are converted too; a symbol the mapping does not
    cover, or any line the rules refuse, means nothing is written.
    """
    if not os.path.exists(source):
        raise JournalError("{} does not exist".format(source))
    if os.path.exists(out):
        raise JournalError("{} already exists; conversion only creates a new file".format(out))
    with open(mapping_path, encoding="utf-8") as f:
        mapping = json.load(f)
    if not isinstance(mapping, dict):
        raise JournalError('{}: expected {{"SYMBOL": {{"isin": ..., "name": ..., "role": ...}}}}'.format(mapping_path))
    lines = _lines(source)
    for i, line in lines:
        if not _is_legacy(line) or "symbol" not in line:
            raise JournalError("{} line {}: not an opened or closed line without an ISIN".format(source, i))
    missing = sorted({line["symbol"] for _, line in lines} - set(mapping))
    if missing:
        raise JournalError("no mapping for: {}".format(", ".join(missing)))

    events = []
    for i, line in lines:
        who = mapping[line["symbol"]]
        try:
            extra = ("isin", "name", "role") if line["event"] == OPENED else ("isin",)
            events.append(parse(dict(line, **{k: who[k] for k in extra})))
        except (KeyError, TypeError, ValueError) as e:
            raise JournalError("{} line {} ({}): {}".format(source, i, line["symbol"], e))
    for (i, line), event in zip(lines, events):
        written = serialise(event)
        changed = sorted(k for k, v in line.items() if written[k] != v)
        if changed:
            raise JournalError("{} line {}: conversion would change {}".format(source, i, ", ".join(changed)))
    problems = replay(events)
    if problems:
        raise JournalError("the converted log breaks the write rules: {}".format(json.dumps(problems)))

    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    with open(out, "x", encoding="utf-8") as f:
        f.writelines(json.dumps(serialise(e), ensure_ascii=False) + "\n" for e in events)
    by_isin: Dict[Isin, set] = {}
    for e in events:
        by_isin.setdefault(e.isin, set()).add(e.symbol.value)
    return {"converted": len(events), "source": source, "out": out,
            "symbols_sharing_an_isin": sorted(sorted(s) for s in by_isin.values() if len(s) > 1)}


# --- cli ---------------------------------------------------------------------

def _arg(parse_value):
    """An argparse `type`: text becomes the value at once, or the call is refused with the reason."""
    def convert_text(text):
        try:
            return parse_value(text)
        except ValueError as e:
            raise argparse.ArgumentTypeError(str(e))
    return convert_text


# flag -> (event field, how its text is read)
FLAGS: Dict[str, Tuple[str, object]] = {
    "--isin": ("isin", Isin),
    "--symbol": ("symbol", Symbol),
    "--name": ("name", Name),
    "--role": ("role", Role),
    "--qty": ("qty", lambda t: Quantity(_count(float(t)))),      # typed by a person: 4 places
    "--price": ("price", lambda t: Price(float(t))),
    "--level": ("level", lambda t: Price(float(t))),
    "--amount-per-share": ("amount_per_share", lambda t: Price(float(t))),
    "--currency": ("currency", Currency),
    "--date": ("as_of", _day),
}
COMMANDS = {"opened": Opened, "closed": Closed, "stop-set": StopSet,
            "stop-cancelled": StopCancelled, "dividend-earned": DividendEarned}


def build_parser():
    # Accepted before the command and after it; SUPPRESS keeps the second from erasing the first.
    shared = argparse.ArgumentParser(add_help=False)
    shared.add_argument("--journal", default=argparse.SUPPRESS, metavar="FILE")

    ap = argparse.ArgumentParser(prog="journal.py", description=__doc__.split("\n")[0],
                                 parents=[shared])
    sub = ap.add_subparsers(dest="command", required=True)

    for command, cls in COMMANDS.items():
        p = sub.add_parser(command, parents=[shared], help="record " + cls.NAME)
        names = {f.name for f in fields(cls)}
        for flag, (name, reader) in FLAGS.items():
            if name in names:
                p.add_argument(flag, dest=name, required=True, type=_arg(reader))

    s = sub.add_parser("state", parents=[shared], help="what we hold, folded from the log")
    s.add_argument("--on", type=_arg(_day), metavar="YYYY-MM-DD",
                   help="the portfolio as it stood when this day ended")
    sub.add_parser("check", parents=[shared], help="validate the whole log")

    h = sub.add_parser("history", parents=[shared], help="every episode for one company")
    h.add_argument("--isin", required=True, type=_arg(Isin))

    o = sub.add_parser("held", parents=[shared], help="how many shares we held on a date")
    o.add_argument("--isin", required=True, type=_arg(Isin))
    o.add_argument("--on", required=True, type=_arg(_day), metavar="YYYY-MM-DD")

    c = sub.add_parser("convert", parents=[shared], help="rewrite a journal without ISINs into a new file")
    c.add_argument("--mapping", required=True, metavar="FILE",
                   help='JSON: {"NOVA.PL": {"isin": ..., "name": ..., "role": ...}}')
    c.add_argument("--out", required=True, metavar="FILE")

    return ap


def run(args):
    path = getattr(args, "journal", DEFAULT_JOURNAL)
    if args.command in COMMANDS:
        cls = COMMANDS[args.command]
        candidate = cls(**{f.name: getattr(args, f.name) for f in fields(cls)})
        return write(path, candidate)
    if args.command == "state":
        return state(load(path), args.on), 0
    if args.command == "history":
        return history(load(path), args.isin), 0
    if args.command == "held":
        return held(load(path), args.isin, args.on), 0
    if args.command == "convert":
        return convert(path, args.mapping, args.out), 0
    payload = check(path)
    return payload, (0 if payload["ok"] else 1)


def main(argv=None):
    args = build_parser().parse_args(argv)
    try:
        payload, code = run(args)
    except (JournalError, OSError, json.JSONDecodeError) as e:
        sys.stderr.write("journal.py: {}\n".format(e))
        return 1
    sys.stdout.write(json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
    return code


if __name__ == "__main__":
    sys.exit(main())
