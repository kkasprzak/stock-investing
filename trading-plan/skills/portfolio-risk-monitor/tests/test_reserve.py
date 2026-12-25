#!/usr/bin/env python3
"""Tests for the reserve: money on the account that is not in play. Invented amounts throughout.

Run:  python3 -m unittest discover -s trading-plan/skills/portfolio-risk-monitor/tests
"""
import io, json, os, shutil, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SKILLS = os.path.join(HERE, "..", "..")
sys.path.insert(0, os.path.join(HERE, "..", "scripts"))
sys.path.insert(0, os.path.join(SKILLS, "position-sizing", "scripts"))
import reserve, risk, sizing  # noqa: E401,E402

CONFIG = {"risk_per_trade_pct": 1.0, "committed_risk_cap_pct": 6.0, "heat_signal_pct": 10.0,
          "atr_band": [2.0, 3.0], "max_drawdown_pct": 10.0}
SIZING_CONFIG = {"risk_per_trade_pct": 1.0, "committed_risk_cap_pct": 6.0,
                 "concentration_cap_pct": 25.0, "cluster_cap_pct": 40.0, "atr_band": [2.0, 3.0],
                 "entry_cost_cap_r": 0.05, "clusters": {}}


def reading(day, capital, kind="daily"):
    return {"as_of": day, "reading": kind, "capital": capital}


def deposit(day, amount):
    return {"as_of": day, "event": "reserve_deposit", "amount": amount}


def release(day, amount):
    return {"as_of": day, "event": "reserve_release", "amount": amount}


# Peak 60 000, then 51 000 (weekly). 8 000 is deposited: the account shows 59 000. The shares then
# lose 2 550.
HISTORY = [reading("2026-06-05", 60000.0, "weekly"), reading("2026-06-12", 51000.0, "weekly"),
           reading("2026-06-19", 59000.0), deposit("2026-06-19", 8000),
           reading("2026-06-22", 56450.0)]

BOOK = [{"symbol": "KITE.PL", "qty": 100, "entry": 40.0, "stop": 37.0, "price": 46.0, "atr": 1.0}]


class Ledger(unittest.TestCase):

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)
        self.path = os.path.join(self.dir, "ledger.jsonl")
        self.cfg = os.path.join(self.dir, "risk-config.json")
        with open(self.cfg, "w") as f:
            json.dump(CONFIG, f)

    def write(self, history):
        with open(self.path, "w") as f:
            f.write("".join(json.dumps(e) + "\n" for e in history))

    def run_monitor(self, history, value, day, book=BOOK, argv=()):
        self.write(history)
        out = io.StringIO()
        risk.main(["--config", self.cfg, "--ledger", self.path, *argv],
                  stdin=io.StringIO(json.dumps({"session_capital": value, "as_of": day,
                                                "positions": book})), stdout=out)
        return json.loads(out.getvalue())


class TestWorkedExample(Ledger):

    def test_drawdown_along_the_way(self):
        # Assert — the deposit moves neither the peak nor the drawdown; the loss after it counts
        # against the money in play alone
        for history, value, day, dd in (
                (HISTORY[:1], 60000.0, "2026-06-05", 0.0),
                (HISTORY[:2], 51000.0, "2026-06-12", -15.0),
                (HISTORY[:4], 59000.0, "2026-06-19", -15.0),
                (HISTORY, 56450.0, "2026-06-22", -19.25)):
            with self.subTest(day):
                d = self.run_monitor(history, value, day)["drawdown"]
                self.assertEqual((d["dd_pct"], d["peak"]), (dd, 60000.0))

    def test_the_account_is_reported_apart_from_what_is_in_play(self):
        out = self.run_monitor(HISTORY, 56450.0, "2026-06-22")
        self.assertEqual(out["account"],
                         {"account_value": 56450.0, "reserve": 8000, "in_play": 48450.0})
        self.assertEqual(out["drawdown"]["equity"], 48450.0)
        self.assertEqual(out["governing_capital"], 51000.0)
        self.assertEqual(out["ledger"]["entries"], 4)          # readings only

    def test_a_release_raises_the_limits_and_leaves_the_drawdown_percent(self):
        out = self.run_monitor(HISTORY + [release("2026-06-22", 3000)], 56450.0, "2026-06-22")
        d = out["drawdown"]
        self.assertEqual((d["dd_pct"], d["peak"], d["equity"], d["peak_date"]),
                         (-19.25, 63715.17, 51450.0, "2026-06-05"))
        self.assertEqual(out["account"]["reserve"], 5000)
        self.assertEqual(out["governing_capital"], 54000.0)

    def test_a_release_decided_over_a_weekend_raises_the_limits_at_once(self):
        out = self.run_monitor(HISTORY + [release("2026-06-27", 3000)], 56450.0, "2026-06-22")
        self.assertEqual(out["governing_capital"], 54000.0)
        self.assertEqual(out["drawdown"]["dd_pct"], -19.25)

    def test_later_readings_carry_the_raised_peak(self):
        history = HISTORY + [release("2026-06-22", 3000)]
        d = self.run_monitor(history, 56450.0, "2026-06-23")["drawdown"]
        self.assertEqual((d["dd_pct"], d["peak"], d["equity"]), (-19.25, 63715.17, 51450.0))

    def test_a_new_high_after_a_release_is_the_peak(self):
        d = self.run_monitor(HISTORY + [release("2026-06-22", 3000)], 70000.0,
                             "2026-06-29")["drawdown"]
        self.assertEqual((d["dd_pct"], d["peak_date"], d["equity"]), (0.0, None, 65000.0))

    def test_a_logged_reading_still_records_the_whole_account(self):
        self.run_monitor(HISTORY, 56450.0, "2026-06-26", argv=["--log", "weekly"])
        with open(self.path) as f:
            last = json.loads(f.read().splitlines()[-1])
        self.assertEqual(last["capital"], 56450.0)


class TestAmountsWithGrosze(Ledger):

    def test_an_equal_peak_on_a_later_day_stays_equal_after_a_deposit(self):
        # Arrange — the same money in play on two days, the second with a deposit on top whose
        # subtraction does not come out exact in floating point (91 716.70 - 2 470.21)
        history = [reading("2026-06-05", 89246.49, "weekly"), deposit("2026-06-12", 2470.21),
                   reading("2026-06-12", 91716.70)]
        # Act
        d = self.run_monitor(history, 91716.70, "2026-06-19")["drawdown"]
        # Assert — the later reading ties the peak, as it would without the deposit
        self.assertEqual((d["peak"], d["equity"], str(d["dd_pct"])), (89246.49, 89246.49, "0.0"))
        d = self.run_monitor(history, 20000.0 + 2470.21, "2026-06-19")["drawdown"]
        self.assertEqual((d["peak"], d["peak_date"]), (89246.49, "2026-06-12"))


class TestADepositChangesNothing(Ledger):
    """The same positions and prices, before and after money is paid in."""

    BEFORE = HISTORY[:2]

    def measure(self, history, value, cash, reserve_held):
        out = self.run_monitor(history, value, "2026-06-19")
        size = sizing.size({"governing_capital": out["governing_capital"], "cash": cash,
                            "reserve": reserve_held,
                            "committed_risk_pln": out["totals"]["committed"]["pln"],
                            "holdings": [{"symbol": "KITE.PL", "market_value": 4600.0}],
                            "candidate": {"symbol": "VOLT.PL", "stop": 40.0, "atr": 1.0}},
                           SIZING_CONFIG)
        d = out["drawdown"]
        return {"peak": d["peak"], "dd": d["dd_pct"], "equity": d["equity"],
                "capital": out["governing_capital"], "gates": out["gates"], "totals": out["totals"],
                "r": size["r_pln"], "qty": size["qty"], "caps": size["caps"],
                "cash_in_play": size["cash_in_play"]}

    def test_peak_drawdown_limits_heat_cash_and_size_are_the_same(self):
        for cash in (900.0, 8000.0):                 # cash binding, and not
            with self.subTest(cash=cash):
                before = self.measure(self.BEFORE, 51000.0, cash, 0)
                after = self.measure(self.BEFORE + [deposit("2026-06-19", 8000)], 59000.0,
                                     cash + 8000, 8000)
                self.assertEqual(before, after)


class TestADepositRecordedLate(Ledger):
    """The events carry their own date, so one written down afterwards reads the same as one written
    down on time — also when a weekly reading already contains the money."""

    def test_same_result_as_recorded_on_time(self):
        history = [reading("2026-06-05", 60000.0, "weekly"),
                   reading("2026-06-19", 59000.0, "weekly"), reading("2026-06-22", 56450.0)]
        on_time = history[:1] + [deposit("2026-06-19", 8000)] + history[1:]
        late = history + [deposit("2026-06-19", 8000)]
        a = self.run_monitor(on_time, 56450.0, "2026-06-23")
        b = self.run_monitor(late, 56450.0, "2026-06-23")
        for out in (a, b):
            out.pop("generated")
        self.assertEqual(a, b)
        self.assertEqual(b["governing_capital"], 51000.0)
        self.assertEqual(b["drawdown"]["dd_pct"], -19.25)


class TestLedgerRefusals(Ledger):

    def assert_refused(self, history, words, value=56450.0, day="2026-06-22"):
        with self.assertRaises(risk.LedgerError) as e:
            self.run_monitor(history, value, day)
        self.assertIn(words, str(e.exception))

    def test_an_unknown_event_is_never_skipped(self):
        self.assert_refused(HISTORY + [{"as_of": "2026-06-22", "event": "withdrawal",
                                        "amount": 1}], "unknown event")

    def test_releasing_more_than_was_deposited(self):
        self.assert_refused(HISTORY + [release("2026-06-22", 8001)], "negative")

    def test_releasing_before_the_deposit(self):
        self.assert_refused(HISTORY + [release("2026-06-01", 100)], "negative")

    def test_a_reserve_larger_than_the_account(self):
        self.assert_refused(HISTORY[:1] + [deposit("2026-06-05", 70000)],
                            "larger than the account", value=60000.0, day="2026-06-05")

    def test_a_release_with_nothing_in_play(self):
        history = [reading("2026-06-05", 8000.0, "weekly"), deposit("2026-06-05", 8000),
                   release("2026-06-06", 100)]
        self.assert_refused(history, "nothing in play", value=8000.0, day="2026-06-08")

    def test_an_amount_that_is_not_positive(self):
        for amount in (0, -5, "100", True, float("inf"), float("nan")):
            with self.subTest(amount=amount):
                self.assert_refused(HISTORY + [deposit("2026-06-22", amount)], "positive amount")


class TestReserveCli(Ledger):

    def cli(self, *argv):
        out = io.StringIO()
        code = reserve.main([*argv, "--ledger", self.path], stdout=out)
        return code, json.loads(out.getvalue())

    def lines(self):
        with open(self.path) as f:
            return [json.loads(line) for line in f]

    def test_records_the_two_events_and_shows_the_balance(self):
        self.write(HISTORY[:2])
        self.cli("deposit", "--amount", "8000", "--date", "2026-06-19")
        code, answer = self.cli("release", "--amount", "3000", "--date", "2026-06-22")
        self.assertEqual((code, answer["written"], answer["reserve"]), (0, True, 5000))
        self.assertEqual(self.lines()[2:], [deposit("2026-06-19", 8000),
                                            release("2026-06-22", 3000)])
        self.assertEqual(self.cli("show")[1]["reserve"], 5000)

    def test_the_same_entry_twice_is_already_recorded(self):
        self.write([deposit("2026-06-19", 8000)])
        code, answer = self.cli("deposit", "--amount", "8000", "--date", "2026-06-19")
        self.assertEqual((code, answer["reason"], len(self.lines())), (0, "already recorded", 1))

    def test_refusals_write_nothing(self):
        self.write(HISTORY[:4])
        for argv in (("deposit", "--amount", "0"), ("deposit", "--amount", "-1"),
                     ("release", "--amount", "8001")):
            with self.subTest(argv=argv):
                code, answer = self.cli(*argv, "--date", "2026-06-22")
                self.assertEqual((code, answer["written"]), (1, False))
        self.assertEqual(len(self.lines()), 4)


if __name__ == "__main__":
    unittest.main(verbosity=2)
