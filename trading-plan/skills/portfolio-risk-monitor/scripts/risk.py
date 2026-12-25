#!/usr/bin/env python3
"""portfolio-risk-monitor: what the open positions have at risk, and whether a stop move is legal."""
import argparse, json, math, os, sys
from datetime import date, datetime, timezone

# Config and Ledger are project state, not skill state: resolved from the working directory (runs
# invoke this from the project root), never from the script's own location — a skill loaded from a
# plugin lives outside the project tree. --config/--ledger override when run from elsewhere.
_PROJECT = os.getcwd()
DEFAULT_CONFIG = os.path.join(_PROJECT, ".claude", "risk-config.json")
# The Ledger is account history, so it lives with the project as kept state — not a cache.
DEFAULT_LEDGER = os.path.join(_PROJECT, "data", "ledger.jsonl")

REQUIRED_CONFIG = ("risk_per_trade_pct", "committed_risk_cap_pct", "heat_signal_pct",
                   "atr_band")


class ConfigError(Exception):
    """The thresholds are unusable. Never resolved by a default — the caller asks the user."""


def load_config(path):
    """Thresholds from the project-level risk config. A missing file or key raises, naming what is
    missing, so the skill can ask for it instead of quietly inventing a limit."""
    try:
        with open(path) as f:
            cfg = json.load(f)
    except OSError:
        raise ConfigError(f"risk config not readable at {path}")
    except ValueError as e:
        raise ConfigError(f"risk config at {path} is not valid JSON: {e}")
    missing = [k for k in REQUIRED_CONFIG if cfg.get(k) is None]
    if missing:
        raise ConfigError(f"risk config at {path} is missing: {', '.join(missing)}")
    return cfg


def _r(x, places=2):
    """Round for reading. Reports get pasted into review notes, and 5.999999999999999 reads as noise
    the reader then has to discount. Money lands at the grosz, which no threshold can turn on; the
    identity check deliberately runs on the unrounded values."""
    return None if x is None else round(x, places)


RESERVE_DEPOSIT, RESERVE_RELEASE = "reserve_deposit", "reserve_release"


class LedgerError(ConfigError):
    """The Ledger cannot be read as written. Never repaired or skipped: a line passed over in silence
    would change what counts as money in play without anyone having decided it."""


def split_ledger(history):
    """(readings, events). A line without `event` is a reading of the account; the two events move
    money into the reserve and out of it. The balance is checked in date order, a day's deposit
    before its release."""
    readings, events = [], []
    for e in history:
        if "event" not in e:
            readings.append(e)
            continue
        if e["event"] not in (RESERVE_DEPOSIT, RESERVE_RELEASE):
            raise LedgerError(f"unknown event in the Ledger: {e['event']!r}")
        amount = e.get("amount")
        if (isinstance(amount, bool) or not isinstance(amount, (int, float))
                or not math.isfinite(amount) or not amount > 0):
            raise LedgerError(f"reserve event needs a positive amount, got {amount!r}")
        try:
            date.fromisoformat(e.get("as_of"))
        except (TypeError, ValueError):
            raise LedgerError(f"reserve event needs an as_of date, got {e.get('as_of')!r}")
        events.append(e)
    balance = 0
    for e in sorted(events, key=lambda e: (e["as_of"], e["event"] == RESERVE_RELEASE)):
        balance += e["amount"] if e["event"] == RESERVE_DEPOSIT else -e["amount"]
        if balance < -1e-9:
            raise LedgerError(f"reserve would go negative on {e['as_of']}: more released than "
                              "deposited")
    return readings, events


def _total(events, kind, until=None, before=None):
    return sum(e["amount"] for e in events if e["event"] == kind
               and (until is None or e["as_of"] <= until)
               and (before is None or e["as_of"] < before))


def reserve_now(events, as_of=None):
    """What the reserve holds, seen from an account value read on `as_of`: the deposits that value
    already contains, less every release recorded. A release counts at once, even one dated after the
    reading (a decision taken over a weekend)."""
    return _total(events, RESERVE_DEPOSIT, until=as_of) - _total(events, RESERVE_RELEASE)


def in_play(account_value, reserve):
    """Money in play: what limits, peak and drawdown are measured on.

    With no reserve the account value comes back untouched. Otherwise the difference is rounded to
    the grosz: float noise would make equal amounts from different days compare as different, and
    move the peak's date."""
    if not reserve:
        return account_value
    held = round(account_value - reserve, 2)
    if held < 0:
        raise LedgerError(f"the reserve ({reserve}) is larger than the account value "
                          f"({account_value})")
    return held


def peak_in_play(readings, events, today=None, as_of=None):
    """(peak, peak_date) of the money in play, walking the readings and releases in date order.

    A reading holds the deposits dated on or before it and the releases dated before it. A release
    acts after the last reading of its own date or earlier — today's included — and lifts the peak by
    the factor it lifts the money in play, so the drawdown in percent does not move. `today` is the
    session's own account value, not yet (or not only) in the Ledger."""
    latest = {}
    for e in readings:                     # append-only file, but one point of history per date
        latest[e["as_of"]] = e["capital"]
    points = [(d, 0, v) for d, v in latest.items()]
    releases = [e for e in events if e["event"] == RESERVE_RELEASE]
    session = as_of or date.max.isoformat()
    if today is not None:
        # Today wins a tie with any reading, also one dated after a backdated run; only a release
        # makes its place among the dates matter.
        points.append((session if releases else date.max.isoformat(), 1, today))
    points += [(e["as_of"], 2, e["amount"]) for e in releases]

    peak, peak_date, last = None, None, None
    for day, kind, value in sorted(points, key=lambda p: (p[0], p[1])):
        if kind == 2:
            if last is None:               # nothing read yet, so there is no peak to carry over
                continue
            if last <= 0:
                raise LedgerError(f"release on {day} with nothing in play: no factor can carry the "
                                  "peak over")
            peak *= (last + value) / last
            last += value
            continue
        held = session if kind == 1 else day
        last = in_play(value, _total(events, RESERVE_DEPOSIT, until=held)
                       - _total(events, RESERVE_RELEASE, before=held))
        if peak is None or last >= peak:
            peak, peak_date = last, day if kind == 0 else None
    return peak, peak_date


def position_risk(pos):
    """Risk split for one position carrying a stop."""
    qty, stop = pos["qty"], pos["stop"]
    # Inside the ex-dividend window the stop is already cut by the DPS while the price still carries
    # the right to it. Valuing the position at its ex-price is the whole correction: the dividend is
    # secured whatever the stop does, so it is neither capital nor profit at risk.
    price = pos["price"] - pos.get("ex_window_dps", 0.0)
    base = pos["entry"] - pos.get("dps", 0.0)
    capital_risk = max(min(price, base) - stop, 0.0) * qty
    give_back = max(price - max(base, stop), 0.0) * qty
    heat = capital_risk + give_back
    atr = pos.get("atr")
    return {
        # What the position is worth, from the actual market price: the ex-price correction above
        # serves the risk measures only, and valuing at it would understate exposure by DPS x qty.
        "market_value": _r(pos["price"] * qty),
        "stop_distance": _r(price - stop),
        "stop_distance_atr": _r((price - stop) / atr) if atr else None,
        "committed": _r(max(base - stop, 0.0) * qty),
        "capital_risk": _r(capital_risk),
        "give_back": _r(give_back),
        "heat": _r(heat),
        # checked on the unrounded values — the identity is arithmetic, not presentation
        "identity_ok": abs(heat - max(price - stop, 0.0) * qty) < 1e-9,
        # every measure is zero here, and that zero means "should already have filled", not "safe"
        "stop_above_market": stop >= price,
    }


CATEGORIES = ("committed", "capital_risk", "give_back", "heat")
MEASURED_FIELDS = ("qty", "entry", "price")


def classify(raw):
    """Split the book into (measured, excluded, incomplete). A stopless position is capital that
    absorbs losses but contributes no risk; a position missing a number is named as missing rather
    than measured on a guess."""
    measured, excluded, incomplete = [], [], []
    for pos in raw:
        if pos.get("stop") is None:
            excluded.append({"symbol": pos["symbol"],
                             "reason": f"no stop (role {pos.get('role', 'unknown')})"})
            continue
        missing = [k for k in MEASURED_FIELDS if pos.get(k) is None]
        if missing:
            incomplete.append({"symbol": pos["symbol"], "missing": missing})
            continue
        measured.append({**pos, **position_risk(pos)})
    return measured, excluded, incomplete


def report(payload, config, governing_capital, history=None):
    """Risk read over a whole book: per-position split, totals, and what was left out of them.

    `governing_capital` — the weekly reading every limit is measured against — is an argument, not a
    payload field: it is a fact of record resolved from the Ledger at the edge (see main), so no
    caller can hand in the wrong one. The payload's own `session_capital` is today's reading, and it
    feeds only the drawdown and what gets written back."""
    positions, excluded, incomplete = classify(payload["positions"])
    totals = {}
    for k in CATEGORIES:
        pln = sum(p[k] for p in positions)
        totals[k] = {"pln": _r(pln),
                     "pct": _r(pln / governing_capital * 100) if governing_capital else None}
    anomalies = [{"symbol": p["symbol"], "kind": "stop_above_market"}
                 for p in positions if p["stop_above_market"]]
    out = {"inputs": payload, "config": config, "anomalies": anomalies,
           "governing_capital": governing_capital, "positions": positions, "totals": totals,
           "totals_complete": not incomplete, "excluded": excluded, "incomplete": incomplete,
           "gates": gates(totals, governing_capital, config)}
    if history is not None:
        if config.get("max_drawdown_pct") is None:
            raise ConfigError("risk config is missing: max_drawdown_pct")
        if payload.get("session_capital") is not None:
            out["drawdown"] = drawdown(history, payload["session_capital"],
                                       config["max_drawdown_pct"], as_of=payload.get("as_of"))
        readings, events = split_ledger(history)
        reserve = reserve_now(events, payload.get("as_of"))
        if reserve < -1e-9:
            raise LedgerError("a release draws on money deposited after this session")
        value = payload.get("session_capital")
        out["account"] = {"account_value": _r(value), "reserve": _r(reserve),
                          "in_play": None if value is None else _r(in_play(value, reserve))}
        last = readings[-1]["as_of"] if readings else None
        # Facts, no verdict: there is no trading calendar here, so a Monday always sits three
        # calendar days after a Friday with nothing missed. The caller reads the gap.
        gap = ((date.fromisoformat(payload["as_of"]) - date.fromisoformat(last)).days
               if last and payload.get("as_of") else None)
        out["ledger"] = {"entries": len(readings), "last_as_of": last, "gap_days": gap,
                         "governing_capital": governing_capital_of(history, payload.get("as_of"))}
    if payload.get("proposals"):
        by_symbol = {p["symbol"]: p for p in positions}
        out["proposals"] = [validate(by_symbol.get(pr["symbol"]), pr, config, symbol=pr["symbol"],
                                     as_of=payload.get("as_of")) for pr in payload["proposals"]]
    return out


def _no_move(pos, anchor, derived, reason, floor=None):
    """Nothing to propose from this anchor tonight — reported apart from `illegal`, because the two
    call for different things: one waits, the other is a rule being broken."""
    return {"symbol": pos["symbol"], "current_stop": pos["stop"], "anchor": anchor,
            "derived_stop": derived, "trailing_floor": floor,
            "verdict": "no_move", "reason": reason}


def validate(pos, prop, config, symbol=None, as_of=None):
    """Is this stop move legal, given these inputs? One invariant carries it: **risk per share may
    never increase**. An ordinary raise shrinks it. An ex-dividend correction takes the stop down and
    the entry base down by the same amount, so it leaves the risk untouched — the only move that may
    ever take a stop away from price. A half-correction (stop down, base unchanged) and a generous one
    (stop down further than the dividend) both increase it, so both fall out as illegal without a rule
    of their own.

    The proposal states the resulting values; this function inspects no state file and remembers
    nothing between runs. Whether the book is then written correctly is the caller's business."""
    if pos is None:
        return {"symbol": symbol, "proposed_stop": prop.get("stop"), "verdict": "unknown_position"}
    price, atr = pos["price"], pos.get("atr")
    # Two ways to ask. An explicit `stop` is validated as given (an ordinary raise, or a dividend
    # correction). An `anchor` — the swing low the caller read off the chart — has its level derived
    # here: picking the low needs eyes, subtracting the buffer does not.
    anchor = prop.get("anchor")
    stop = prop.get("stop")
    if anchor is not None and stop is not None:
        return {"symbol": pos["symbol"], "anchor": anchor, "proposed_stop": stop,
                "verdict": "ambiguous_proposal"}
    if anchor is not None:
        if config.get("trailing_buffer_atr") is None:
            raise ConfigError("risk config is missing: trailing_buffer_atr")
        # The anchor rule rejects **before** the floor: a low price has since traded through is not
        # structure any more, however comfortably the level derived from it would clear 2 x ATR.
        # Checking the floor first would put the stop under a level the market already took out.
        lowest_since = prop.get("lowest_low_since_anchor")
        if lowest_since is not None and lowest_since < anchor:
            return _no_move(pos, anchor, None, "anchor_undercut")
        if atr is None:
            # Both the buffer and the floor are measured in ATR — without it there is no level to
            # check, let alone to recommend.
            return {"symbol": pos["symbol"], "current_stop": pos["stop"], "anchor": anchor,
                    "derived_stop": None, "verdict": "unverified", "reason": "no_atr"}
        stop = _r(anchor - config["trailing_buffer_atr"] * atr)
        floor = price - config["atr_band"][0] * atr
        # "No move tonight" is not "you may not do that". The floor delays a trailing stop rather
        # than reversing one, so an anchor still too close to price means: wait for the next low.
        if stop > floor:
            return _no_move(pos, anchor, stop, "inside_floor", _r(floor))
        if stop <= pos["stop"]:
            # Structure has not caught up with the stop already in the market. Nothing to do.
            return _no_move(pos, anchor, stop, "not_above_stop", _r(floor))
    dps_before = pos.get("dps", 0.0)
    dps_after = prop.get("dps", dps_before)
    risk_before = max(pos["entry"] - dps_before - pos["stop"], 0.0)
    risk_after = max(pos["entry"] - dps_after - stop, 0.0)
    risk_ok = risk_after <= risk_before + 1e-6

    # The floor governs *tightening*. A corporate-action correction is not a tightening, so the floor
    # has nothing to say about it — reported as not applicable rather than quietly passed.
    floor_applies = dps_after == dps_before
    floor = price - config["atr_band"][0] * atr if (floor_applies and atr) else None
    floor_ok = None if not floor_applies else (None if atr is None else stop <= floor)

    # A dividend correction is valid on one evening only: the last session carrying the right. Once
    # the price has gone ex, the structure is re-read on ex prices and the same move is plain
    # loosening — and without the date nothing stops the correction being applied twice.
    window = {"applies": not floor_applies, "ok": None}
    if window["applies"]:
        ex_date = prop.get("ex_date")
        window.update({"ex_date": ex_date, "as_of": as_of,
                       "ok": (as_of < ex_date) if (ex_date and as_of) else None})

    after = position_risk({**pos, "stop": stop, "dps": dps_after})
    return {
        "symbol": pos["symbol"],
        "current_stop": pos["stop"],
        "proposed_stop": stop,
        **({"anchor": anchor, "derived_stop": stop} if anchor is not None else {}),
        "checks": {"risk_not_increased": risk_ok,
                   "trailing_floor": {"applies": floor_applies, "floor": _r(floor), "ok": floor_ok},
                   "window": window},
        "effect": {"committed_before": pos["committed"],
                   "committed_after": after["committed"],
                   "heat_after": after["heat"]},
        # A rule that could not be tested never reads as "legal" — same principle as the ATR floor.
        "verdict": ("illegal" if not risk_ok or floor_ok is False or window["ok"] is False
                    else "unverified" if (floor_applies and floor_ok is None)
                    or (window["applies"] and window["ok"] is None) else "legal"),
    }


def gates(totals, capital, config):
    """The two portfolio-level readings. Their status vocabularies differ on purpose: the hard cap
    passes or is breached, the soft threshold merely sits below or above — so a soft signal can never
    be misread as a gate that blocks anything."""
    cap_pln = config["committed_risk_cap_pct"] / 100 * capital
    r_pln = config["risk_per_trade_pct"] / 100 * capital
    committed = totals["committed"]["pln"]
    headroom = cap_pln - committed
    return {
        "committed_cap": {
            "threshold_pct": config["committed_risk_cap_pct"],
            "reading_pct": totals["committed"]["pct"],
            "headroom_pln": _r(headroom),
            "headroom_r": _r(headroom / r_pln) if r_pln else None,
            "status": "pass" if committed <= cap_pln else "breach",
        },
        "heat_signal": {
            "threshold_pct": config["heat_signal_pct"],
            "reading_pct": totals["heat"]["pct"],
            "status": "below" if totals["heat"]["pln"] <= config["heat_signal_pct"] / 100 * capital
                      else "above",
        },
    }


def read_ledger(path):
    """Ledger entries, oldest first. A Ledger that is not there yet is no history, not an error."""
    if not path or not os.path.exists(path):
        return []
    with open(path) as f:
        return [json.loads(line) for line in f if line.strip()]


def append_ledger(path, entry):
    """One line per run, append-only. The file is an audit trail, so a re-run on the same date adds a
    line rather than rewriting one; drawdown() keeps only the last entry per date."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "a") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


WEEKLY_CADENCE_DAYS = 7      # a basis older than the cadence means a weekly review was skipped


def governing_capital_of(history, as_of=None):
    """The money in play at the weekly reading that governs, or None if the Ledger holds none yet.

    Every limit and R are measured against this one number until the next weekly replaces it, so a
    gate cannot flip because price moved mid-week. Entries written before the `reading` field existed
    are invisible here: they came from close checks and cannot claim to govern. Age is measured
    against the session being evaluated, never the wall clock.

    The reserve is taken out of the reading: the deposits it already contains, less every release, so
    a release raises the limits at once."""
    readings, events = split_ledger(history)
    for e in reversed(readings):
        if e.get("reading") == "weekly":
            age = ((date.fromisoformat(as_of) - date.fromisoformat(e["as_of"])).days
                   if as_of else None)
            capital = in_play(e["capital"], reserve_now(events, e["as_of"]))
            return {"capital": capital, "as_of": e["as_of"], "age_days": age,
                    "stale": age is not None and age > WEEKLY_CADENCE_DAYS}
    return None


def drawdown(history, capital, threshold_pct, as_of=None):
    """Peak and drawdown of the money in play, from the Ledger plus today's account value
    (`capital`). Reported, never enforced: what a deep drawdown should trigger is not settled in the
    rules (trading-plan:trading-rules), so this states the fact and stops there."""
    readings, events = split_ledger(history)
    peak, peak_date = peak_in_play(readings, events, today=capital, as_of=as_of)
    equity = in_play(capital, reserve_now(events, as_of))
    dd = (equity - peak) / peak * 100 if peak else 0.0
    return {"peak": _r(peak), "peak_date": peak_date, "equity": _r(equity), "dd_pct": _r(dd),
            "threshold_pct": threshold_pct,
            "status": "no_history" if not readings else "beyond" if -dd > threshold_pct else "within"}


def main(argv=None, stdin=None, stdout=None):
    """Payload in on stdin, report out on stdout. Assembling the payload is the agent's job — this
    script parses no state files, so what it computed is always visible in the echoed `inputs`."""
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--config", default=DEFAULT_CONFIG,
                    help="path to the project-level risk config (thresholds)")
    ap.add_argument("--input", metavar="FILE", help="read the payload from FILE instead of stdin")
    ap.add_argument("--ledger", default=DEFAULT_LEDGER, metavar="FILE",
                    help="Ledger used for peak/drawdown; read when present")
    ap.add_argument("--log", choices=("weekly", "daily"), metavar="KIND",
                    help="append this run to the Ledger as a weekly or daily reading — opt-in, so a "
                         "what-if run cannot enter the account's history. The kind has no default: "
                         "the script cannot tell which flow called it, and guessing 'daily' would "
                         "mean the governing reading never gets recorded")
    args = ap.parse_args(argv)
    stdin = stdin or sys.stdin
    stdout = stdout or sys.stdout

    config = load_config(args.config)
    if args.input:
        with open(args.input) as f:
            payload = json.load(f)
    else:
        payload = json.load(stdin)

    history = read_ledger(args.ledger) if args.ledger else None
    gc = governing_capital_of(history or [], payload.get("as_of"))
    if gc is None:
        raise ConfigError("the Ledger holds no weekly reading, so there is no governing capital to "
                          "measure limits against — run the weekly review, or record its reading")
    out = report(payload, config, gc["capital"], history=history)
    if args.log:
        if payload.get("session_capital") is None:
            raise ConfigError("cannot log a run without session_capital — what gets written to the "
                              "Ledger is the reading taken for this session, and there is none")
        if not payload.get("as_of"):
            raise ConfigError("cannot log a run without as_of — an undated point has no place in a "
                              "history, and its date is not ours to guess")
        append_ledger(args.ledger, {"as_of": payload["as_of"], "reading": args.log,
                                    "capital": payload["session_capital"],
                                   "committed_pln": out["totals"]["committed"]["pln"],
                                   "heat_pln": out["totals"]["heat"]["pln"],
                                   "positions": len(out["positions"])})
    out["generated"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    json.dump(out, stdout, ensure_ascii=False, indent=2)
    stdout.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
