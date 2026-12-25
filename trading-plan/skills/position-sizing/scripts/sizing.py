#!/usr/bin/env python3
"""position-sizing: how many shares a setup gets, and whether the portfolio may take it.

  echo '<payload>' | python3 sizing.py            # payload in on stdin, result out on stdout

Pure compute: it parses no state file and fetches nothing. The caller assembles the payload — the
book's aggregate risk and each holding's market value are copied from the risk monitor's output, not
recomputed here.
"""
import argparse, json, math, os, sys
from datetime import datetime, timezone

# The config is project state, not skill state: resolved from the working directory (runs invoke
# this from the project root), never from the script's own location — a skill loaded from a plugin
# lives outside the project tree. --config overrides when run from elsewhere. Read at call time, so
# the directory that counts is the one the run starts in.
def default_config():
    return os.path.join(os.getcwd(), ".claude", "risk-config.json")


REQUIRED_CONFIG = ("risk_per_trade_pct", "committed_risk_cap_pct", "concentration_cap_pct",
                   "cluster_cap_pct", "atr_band", "entry_cost_cap_r", "clusters")


class ConfigError(Exception):
    """The limits are unusable. Never resolved by a default — the caller asks the user."""


def load_config(path):
    """Limits from the project-level risk config, shared with portfolio-risk-monitor. `clusters` is
    required even when empty: an absent mapping cannot be told apart from "no clusters defined", and
    guessing the second would pass the cluster limit without anyone deciding it."""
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
    """Round for reading; comparisons run on the unrounded values."""
    return None if x is None else round(x, places)


PRIORITY = ("risk", "concentration", "cluster", "cash")
REQUIRED = ("governing_capital", "cash", "reserve", "committed_risk_pln", "holdings", "candidate")


class PayloadError(Exception):
    """The payload cannot be sized on. Never patched with a default: a missing aggregate risk would
    make the hard cap pass unconditionally, and absent holdings would empty both the cluster sum and
    the add-on check — failures that would pass for answers."""


def _check(payload):
    missing = [k for k in REQUIRED if payload.get(k) is None]
    if missing:
        raise PayloadError(f"payload is missing: {', '.join(missing)}")
    if payload["reserve"] < 0:
        raise PayloadError("reserve cannot be negative: it would count as cash that is not there")


def _cluster(symbol, holdings, capital, config):
    """The candidate's cluster with what it has left, or None when the name is in no cluster.

    Correlated names gap through both stops on one headline, so this limit is measured in market
    value: risk-to-stop reads zero exactly when the danger is highest."""
    for name, members in (config.get("clusters") or {}).items():
        if symbol in members:
            held = sum(h["market_value"] for h in holdings if h["symbol"] in members)
            cap_pln = config["cluster_cap_pct"] / 100 * capital
            return {"name": name, "members_held": [h["symbol"] for h in holdings
                                                   if h["symbol"] in members],
                    "exposure_pln": _r(held), "cap_pln": _r(cap_pln),
                    "headroom_pln": _r(cap_pln - held)}
    return None


def size(payload, config):
    """Turn a planned stop into a share count and a verdict.

    Size is an output: it follows from the risk budget and the distance to the stop, and is then cut
    by whichever exposure limit binds first. So is the entry price — sizing runs off the ceiling of
    the entry window, so any fill inside the window stays within 1R without anyone re-checking."""
    _check(payload)
    capital = payload["governing_capital"]
    # `cash` is all the free cash the broker shows; the reserve sits in it but is not in play.
    free_cash = payload["cash"] - payload["reserve"]
    cand = payload["candidate"]
    stop = cand["stop"]

    if any(h["symbol"] == cand["symbol"] for h in payload["holdings"]):
        # Whether the entry base becomes a weighted average or stays per tranche is undecided, and
        # the two give different committed risk. Refuse rather than settle it by accident.
        return {"symbol": cand["symbol"], "verdict": "unresolved_add_on",
                "reason": "sizing an addition needs the entry-base convention, which is unresolved"}

    r_pln = config["risk_per_trade_pct"] / 100 * capital
    atr = cand.get("atr")
    if not atr or atr <= 0:
        return {"symbol": cand["symbol"], "verdict": "invalid_setup",
                "reason": "ATR is what places the entry window; without it there is no distance"}

    lo, hi = config["atr_band"]
    spread = cand.get("spread_pln")
    trigger = cand.get("trigger")
    max_entry = stop + hi * atr
    d = max_entry - stop
    # Three independent reasons not to pay less than a price; the highest of them is the floor. Each
    # is kept alongside the answer: how close the runner-up came is what a later review cannot
    # reconstruct.
    floors = {"round-trip cost": stop + spread / config["entry_cost_cap_r"]
                                 if spread is not None else None,
              "ATR noise band": stop + lo * atr,
              "trigger": trigger}
    set_by = max((k for k, v in floors.items() if v is not None), key=lambda k: floors[k])
    min_entry = floors[set_by]
    entry_window = {"min_entry": _r(min_entry), "max_entry": _r(max_entry),
                    "min_entry_set_by": set_by,
                    "min_entry_from_cost": _r(floors["round-trip cost"]),
                    "min_entry_from_atr": _r(floors["ATR noise band"]),
                    "min_entry_from_trigger": _r(floors["trigger"])}
    # Every limit here is an upper bound on the same quantity, so the smallest one binds and the
    # rest are reported alongside it. Sizing by risk alone is unbounded above: a tight stop buys an
    # arbitrarily large position for the same R.
    # Two limits measure what is *left* rather than a ceiling, and both can already be below zero:
    # cash (an account can be overdrawn) and cluster headroom (a held position appreciating can spend
    # it before the candidate exists). Both are clamped. floor() on a negative amount rounds away
    # from zero, and a negative qty carries negative risk that subtracts from the aggregate —
    # reporting a breached book as having gained headroom.
    caps = {"risk": math.floor(r_pln / d), "cash": max(0, math.floor(free_cash / max_entry))}
    if not cand.get("is_fund"):        # a basket is not a single issuer
        caps["concentration"] = math.floor(
            config["concentration_cap_pct"] / 100 * capital / max_entry)
    cluster = _cluster(cand["symbol"], payload["holdings"], capital, config)
    if cluster:
        caps["cluster"] = max(0, math.floor(cluster["headroom_pln"] / max_entry))
    # Ties keep the earlier name in PRIORITY: with two limits allowing the same size, the risk budget
    # is the more informative thing to have produced it.
    binding = min(PRIORITY, key=lambda k: (caps.get(k, math.inf), PRIORITY.index(k)))
    qty = caps[binding]
    risk = qty * d

    # Tested on the size actually taken, so a cut position that now fits is not refused. A fresh
    # position contributes qty x d — less than R once flooring or a cap has trimmed it.
    cap_pln = config["committed_risk_cap_pct"] / 100 * capital
    before = payload["committed_risk_pln"]
    after = before + risk
    committed_cap = {"cap_pln": _r(cap_pln), "before_pln": _r(before), "after_pln": _r(after),
                     "headroom_pln": _r(cap_pln - before),
                     "headroom_r": _r((cap_pln - before) / r_pln) if r_pln else None,
                     "status": "pass" if after <= cap_pln else "breach"}

    d_pct = d / max_entry * 100
    # The position a full R would buy: value = R / distance%. It is also the condition for revisiting
    # the capital definition in trading-plan:trading-rules — the day this stops fitting in the cash
    # available, reading capital as all money in play, passive holdings included, needs revisiting.
    full_r = r_pln / (d_pct / 100)

    return {
        "inputs": payload,
        "config": config,
        "symbol": cand["symbol"],
        "qty": qty,
        "binding": binding,
        "cash": _r(payload["cash"]),
        "reserve": _r(payload["reserve"]),
        "cash_in_play": _r(free_cash),
        "caps": caps,
        "cluster": cluster,
        "r_pln": _r(r_pln),
        "stop_distance": _r(d),
        "entry_window": entry_window,
        "risk_pln": _r(risk),
        "risk_pct": _r(risk / capital * 100),
        "committed_cap": committed_cap,
        "readings": {
            "stop_distance_pct": _r(d_pct),
            "atr_band": [lo, hi],
            "cost_in_r": _r(spread / d, 3) if spread is not None else None,
            "full_r_position_pln": _r(full_r),
            "cash_covers_full_r": full_r <= free_cash,
        },
        "verdict": ("no_window" if min_entry > max_entry
                    else "no_size" if qty == 0
                    else "blocked" if committed_cap["status"] == "breach" else "sized"),
    }


def main(argv=None, stdin=None, stdout=None):
    """Payload in on stdin, sizing out on stdout."""
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--config", default=None,
                    help="path to the risk config (default: .claude/risk-config.json in the "
                         "working directory)")
    ap.add_argument("--input", metavar="FILE", help="read the payload from FILE instead of stdin")
    args = ap.parse_args(argv)
    stdin = stdin or sys.stdin
    stdout = stdout or sys.stdout

    config = load_config(args.config or default_config())
    if args.input:
        with open(args.input) as f:
            payload = json.load(f)
    else:
        payload = json.load(stdin)

    out = size(payload, config)
    out["generated"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    json.dump(out, stdout, ensure_ascii=False, indent=2)
    stdout.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
