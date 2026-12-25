#!/usr/bin/env python3
"""The reserve: money on the account that is not in play. Records the user's two decisions in the
Ledger and shows what it holds.

  reserve.py deposit --amount N --date YYYY-MM-DD    money paid into the account goes to the reserve
  reserve.py release --amount N --date YYYY-MM-DD    money moves from the reserve into play
  reserve.py show

Run only on the user's decision."""
import argparse, json, sys
from datetime import date

import risk

EVENTS = {"deposit": risk.RESERVE_DEPOSIT, "release": risk.RESERVE_RELEASE}


def _amount(text):
    value = float(text)
    return int(value) if value.is_integer() else value


def record(path, entry):
    """(answer, exit code). The whole Ledger with the new line must read cleanly before it is written;
    the same decision recorded twice is not an error."""
    history = risk.read_ledger(path)
    if any(all(e.get(k) == v for k, v in entry.items()) for e in history):
        return {"written": False, "reason": "already recorded", "entry": entry}, 0
    try:
        readings, events = risk.split_ledger(history + [entry])
        risk.peak_in_play(readings, events)
    except risk.LedgerError as e:
        return {"written": False, "reason": str(e), "entry": entry}, 1
    risk.append_ledger(path, entry)
    return {"written": True, "entry": entry, "reserve": risk.reserve_now(events)}, 0


def main(argv=None, stdout=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--ledger", default=risk.DEFAULT_LEDGER, metavar="FILE")
    sub = ap.add_subparsers(dest="command", required=True)
    for name in EVENTS:
        p = sub.add_parser(name, parents=[common])
        p.add_argument("--amount", type=_amount, required=True)
        p.add_argument("--date", type=date.fromisoformat, required=True,
                       help="for a deposit: the date of the first reading that shows the money")
    sub.add_parser("show", parents=[common])
    args = ap.parse_args(argv)
    stdout = stdout or sys.stdout

    if args.command == "show":
        _, events = risk.split_ledger(risk.read_ledger(args.ledger))
        answer, code = {"reserve": risk.reserve_now(events), "events": events}, 0
    else:
        answer, code = record(args.ledger, {"as_of": args.date.isoformat(),
                                            "event": EVENTS[args.command], "amount": args.amount})
    stdout.write(json.dumps(answer, ensure_ascii=False, indent=2) + "\n")
    return code


if __name__ == "__main__":
    sys.exit(main())
