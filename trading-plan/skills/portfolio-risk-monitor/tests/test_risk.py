#!/usr/bin/env python3
"""Tests for risk.py — deterministic, offline, stdlib-only.

Run:  python3 -m unittest discover -s trading-plan/skills/portfolio-risk-monitor/tests
"""
import io, json, os, shutil, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "scripts"))
import risk  # noqa: E402


def report(payload, cfg=None, gc=None, **kw):
    """Test helper. The governing capital is a separate argument in the real signature; unless a test
    is about the distinction, it defaults to the payload's own session reading."""
    return risk.report(payload, cfg or CONFIG,
                       gc if gc is not None else payload["session_capital"], **kw)

CONFIG = {"risk_per_trade_pct": 1.0, "committed_risk_cap_pct": 6.0, "heat_signal_pct": 10.0,
          "atr_band": [2.0, 3.0], "max_drawdown_pct": 10.0, "atr_n": 14}


class TestPositionRisk(unittest.TestCase):

    def test_winner_with_stop_below_entry_carries_both_categories(self):
        # Arrange — a position in profit whose stop still sits under the entry base
        pos = {"symbol": "X", "qty": 20, "entry": 100.0, "dps": 0.0,
               "stop": 95.0, "price": 130.0}
        # Act
        r = risk.position_risk(pos)
        # Assert — the distance splits *inside* the position: 5 below entry, 30 above
        self.assertEqual(r["capital_risk"], 100.0)
        self.assertEqual(r["give_back"], 600.0)
        self.assertEqual(r["heat"], 700.0)
        self.assertEqual(r["committed"], 100.0)

    def test_losing_position_risks_only_what_is_left_to_the_stop(self):
        # Arrange — price has fallen below entry; part of R is already spent
        pos = {"symbol": "X", "qty": 10, "entry": 100.0, "dps": 0.0,
               "stop": 95.0, "price": 97.0}
        # Act
        r = risk.position_risk(pos)
        # Assert — capital risk answers "how much can I still lose", not "how much did I risk"
        self.assertEqual(r["capital_risk"], 20.0)      # (97 - 95) x 10
        self.assertEqual(r["give_back"], 0.0)
        self.assertEqual(r["committed"], 50.0)         # unchanged by the loss so far

    def test_dividends_lower_the_base_so_a_retired_stop_reads_zero(self):
        # Arrange — a dividend shape: stop was cut by the dividend, so was the base
        pos = {"symbol": "NOVA.PL", "qty": 40, "entry": 90.00, "dps": 5.00,
               "stop": 88.00, "price": 95.00}
        # Act
        r = risk.position_risk(pos)
        # Assert — base 85.00 sits *under* the stop: nothing of the capital is at risk any more
        self.assertEqual(r["committed"], 0.0)
        self.assertEqual(r["capital_risk"], 0.0)
        self.assertAlmostEqual(r["give_back"], 280.0, places=2)

    def test_the_two_categories_always_sum_to_the_whole_stop_distance(self):
        # Arrange — the same three shapes: winner, loser, dividend-adjusted
        shapes = [
            {"qty": 20, "entry": 100.0, "dps": 0.0, "stop": 95.0, "price": 130.0},
            {"qty": 10, "entry": 100.0, "dps": 0.0, "stop": 95.0, "price": 97.0},
            {"qty": 40, "entry": 90.00, "dps": 5.00, "stop": 88.00, "price": 95.00},
        ]
        for pos in shapes:
            with self.subTest(pos=pos):
                # Act
                r = risk.position_risk(pos)
                # Assert — the split is *within* the position, so nothing is created or lost by it
                expected = max(pos["price"] - pos["stop"], 0.0) * pos["qty"]
                self.assertAlmostEqual(r["heat"], expected, places=6)
                self.assertTrue(r["identity_ok"])

    def test_inside_the_ex_dividend_window_the_dividend_is_not_counted_as_risk(self):
        # Arrange — stop already cut by the DPS, price still carries the right to it
        pos = {"symbol": "NOVA.PL", "qty": 40, "entry": 90.00, "dps": 5.00,
               "stop": 88.00, "price": 95.00, "ex_window_dps": 5.00}
        # Act
        r = risk.position_risk(pos)
        # Assert — the dividend is secured whatever the stop does, so it is not profit at risk
        self.assertAlmostEqual(r["give_back"], 80.0, places=2)     # 280 - 5.00 x 40
        self.assertAlmostEqual(r["heat"], 80.0, places=2)
        self.assertTrue(r["identity_ok"])                          # the check moves with it

    def test_market_value_is_the_position_worth_not_the_risk_valuation(self):
        # Arrange — inside the ex-dividend window, where risk is measured at the ex-price
        pos = {"symbol": "NOVA.PL", "qty": 40, "entry": 90.00, "dps": 5.00,
               "stop": 88.00, "price": 95.00, "ex_window_dps": 5.00}
        # Act
        r = risk.position_risk(pos)
        # Assert — the ex-price correction serves the risk measures; the position is still worth what
        # it is worth, and understating it by DPS x qty would shrink every exposure limit downstream
        self.assertEqual(r["market_value"], 3800.0)          # 40 x 95.00, not 40 x 90.00
        self.assertAlmostEqual(r["heat"], 80.0, places=2)    # risk still measured at the ex-price


class TestReport(unittest.TestCase):

    def test_totals_cover_only_positions_carrying_a_stop(self):
        # Arrange — a managed position plus a passive one that deliberately has no stop
        payload = {"session_capital": 10000.0, "positions": [
            {"symbol": "X", "qty": 20, "entry": 100.0, "dps": 0.0, "stop": 95.0, "price": 130.0},
            {"symbol": "ETF", "qty": 10, "role": "passive", "stop": None, "price": 40.0},
        ]}
        # Act
        rep = report(payload, CONFIG)
        # Assert — the stopless position is capital that absorbs losses, never a risk contributor
        self.assertEqual(rep["totals"]["committed"]["pln"], 100.0)
        self.assertEqual(rep["totals"]["heat"]["pln"], 700.0)
        self.assertEqual([e["symbol"] for e in rep["excluded"]], ["ETF"])
        self.assertIn("passive", rep["excluded"][0]["reason"])

    def test_hard_cap_reports_headroom_in_R_not_only_in_currency(self):
        # Arrange — one position committing 100 of a 600 cap, with R = 100
        payload = {"session_capital": 10000.0, "positions": [
            {"symbol": "X", "qty": 20, "entry": 100.0, "dps": 0.0, "stop": 95.0, "price": 130.0},
        ]}
        # Act
        g = report(payload, CONFIG)["gates"]
        # Assert — "five more positions at full risk" is the readable form of 500 zl
        self.assertEqual(g["committed_cap"]["status"], "pass")
        self.assertEqual(g["committed_cap"]["headroom_pln"], 500.0)
        self.assertEqual(g["committed_cap"]["headroom_r"], 5.0)
        # ...and the soft threshold speaks a different vocabulary, so it cannot read as a gate
        self.assertEqual(g["heat_signal"]["status"], "below")

    def test_breach_and_above_are_reported_not_hardcoded(self):
        # Arrange — committed 1000 against a 600 cap, heat 1400 against a 1000 threshold
        payload = {"session_capital": 10000.0, "positions": [
            {"symbol": "X", "qty": 200, "entry": 100.0, "dps": 0.0, "stop": 95.0, "price": 102.0},
        ]}
        # Act
        g = report(payload, CONFIG)["gates"]
        # Assert
        self.assertEqual(g["committed_cap"]["status"], "breach")
        self.assertEqual(g["committed_cap"]["headroom_pln"], -400.0)   # negative, not clamped
        self.assertEqual(g["heat_signal"]["status"], "above")

    def test_a_position_without_a_price_is_marked_never_guessed(self):
        # Arrange — the data layer returned [NO DATA] for one managed position
        payload = {"session_capital": 10000.0, "positions": [
            {"symbol": "X", "qty": 20, "entry": 100.0, "dps": 0.0, "stop": 95.0, "price": 130.0},
            {"symbol": "Y", "qty": 10, "entry": 50.0, "dps": 0.0, "stop": 45.0},
        ]}
        # Act
        rep = report(payload, CONFIG)
        # Assert — Y is named as missing and left out; the totals say so instead of looking whole
        self.assertEqual(rep["incomplete"], [{"symbol": "Y", "missing": ["price"]}])
        self.assertEqual(rep["totals"]["heat"]["pln"], 700.0)
        self.assertFalse(rep["totals_complete"])

    def test_missing_atr_costs_the_volatility_reading_not_the_risk_numbers(self):
        # Arrange — one position with ATR, one without; both fully priced
        payload = {"session_capital": 10000.0, "positions": [
            {"symbol": "X", "qty": 20, "entry": 100.0, "dps": 0.0, "stop": 95.0,
             "price": 130.0, "atr": 10.0},
            {"symbol": "Y", "qty": 10, "entry": 50.0, "dps": 0.0, "stop": 45.0, "price": 60.0},
        ]}
        # Act
        rep = report(payload, CONFIG)
        by = {p["symbol"]: p for p in rep["positions"]}
        # Assert — ATR feeds the distance reading only; risk arithmetic never depends on it
        self.assertEqual(by["X"]["stop_distance_atr"], 3.5)
        self.assertIsNone(by["Y"]["stop_distance_atr"])
        self.assertTrue(rep["totals_complete"])
        self.assertEqual(rep["totals"]["heat"]["pln"], 700.0 + 150.0)

    def test_output_echoes_its_inputs_so_a_transcription_slip_is_visible(self):
        # Arrange — the agent, not a parser, assembles these numbers from portfolio.md
        payload = {"session_capital": 10000.0, "positions": [
            {"symbol": "X", "qty": 20, "entry": 100.0, "dps": 0.0, "stop": 95.0, "price": 130.0},
        ]}
        # Act
        rep = report(payload, CONFIG)
        # Assert — inputs and thresholds sit next to the result, checkable against the state file
        self.assertEqual(rep["inputs"], payload)
        self.assertEqual(rep["config"], CONFIG)

    def test_numbers_are_rounded_for_reading_not_left_as_float_noise(self):
        # Arrange — a book whose headroom lands on a repeating binary fraction
        payload = {"session_capital": 18437.30, "positions": [
            {"symbol": "X", "qty": 10, "entry": 61.20, "dps": 0.0, "stop": 74.40,
             "price": 77.80, "atr": 2.8360},
        ]}
        # Act
        rep = report(payload, CONFIG)
        # Assert — a report read by a human and pasted into a note carries no 5.999999999999999
        self.assertEqual(rep["gates"]["committed_cap"]["headroom_r"], 6.0)
        self.assertEqual(rep["gates"]["committed_cap"]["headroom_pln"], 1106.24)
        self.assertEqual(rep["totals"]["give_back"]["pln"], 34.0)
        self.assertEqual(rep["positions"][0]["stop_distance_atr"], 1.2)

    def test_a_stop_at_or_above_the_market_is_flagged_not_silently_zero(self):
        # Arrange — the stop sits over the last close, so it should already have filled
        payload = {"session_capital": 10000.0, "positions": [
            {"symbol": "X", "qty": 10, "entry": 100.0, "dps": 0.0, "stop": 105.0, "price": 102.0},
            {"symbol": "AT", "qty": 10, "entry": 100.0, "dps": 0.0, "stop": 102.0, "price": 102.0},
            {"symbol": "OK", "qty": 10, "entry": 100.0, "dps": 0.0, "stop": 95.0, "price": 102.0},
        ]}
        # Act
        rep = report(payload, CONFIG)
        by = {p["symbol"]: p for p in rep["positions"]}
        # Assert — zero risk here means "already gone", not "safe"; it must not read as calm
        self.assertTrue(by["X"]["stop_above_market"])
        self.assertTrue(by["AT"]["stop_above_market"])          # at the market counts too
        self.assertFalse(by["OK"]["stop_above_market"])
        self.assertEqual([a["symbol"] for a in rep["anomalies"]], ["X", "AT"])
        self.assertEqual(rep["anomalies"][0]["kind"], "stop_above_market")


class TestValidateProposal(unittest.TestCase):

    BOOK = {"session_capital": 10000.0, "positions": [
        {"symbol": "X", "qty": 20, "entry": 100.0, "dps": 0.0, "stop": 95.0,
         "price": 130.0, "atr": 10.0},
    ]}

    def proposal(self, stop):
        payload = {**self.BOOK, "proposals": [{"symbol": "X", "stop": stop}]}
        return report(payload, CONFIG)["proposals"][0]

    def test_a_legal_raise_reports_its_effect_on_the_hard_cap(self):
        # Arrange / Act — raise the stop over the entry base, well under the floor at 110
        v = self.proposal(105.0)
        # Assert
        self.assertEqual(v["verdict"], "legal")
        self.assertTrue(v["checks"]["risk_not_increased"])
        self.assertEqual(v["checks"]["trailing_floor"]["floor"], 110.0)
        self.assertTrue(v["checks"]["trailing_floor"]["ok"])
        # ...and what it does to the book: this position stops committing capital altogether
        self.assertEqual(v["effect"]["committed_before"], 100.0)
        self.assertEqual(v["effect"]["committed_after"], 0.0)

    def test_a_stop_that_moves_down_is_illegal(self):
        # Arrange / Act — 90 is below the standing 95
        v = self.proposal(90.0)
        # Assert — we never widen a stop the price is approaching
        self.assertEqual(v["verdict"], "illegal")
        self.assertFalse(v["checks"]["risk_not_increased"])

    def test_a_raise_inside_the_trailing_floor_is_illegal(self):
        # Arrange / Act — 115 is a raise, but it sits above the floor at 130 - 2 x 10
        v = self.proposal(115.0)
        # Assert — too tight a trailing stop pays with the right tail, which is unbounded
        self.assertEqual(v["verdict"], "illegal")
        self.assertTrue(v["checks"]["risk_not_increased"])
        self.assertFalse(v["checks"]["trailing_floor"]["ok"])

    def test_without_atr_the_floor_is_unchecked_so_the_verdict_is_not_legal(self):
        # Arrange — same raise, but the data layer gave us no ATR for this name
        book = {"session_capital": 10000.0, "positions": [
            {"symbol": "X", "qty": 20, "entry": 100.0, "dps": 0.0, "stop": 95.0, "price": 130.0},
        ], "proposals": [{"symbol": "X", "stop": 105.0}]}
        # Act
        v = report(book, CONFIG)["proposals"][0]
        # Assert — a hard rule we could not test must never come back as "legal"
        self.assertEqual(v["verdict"], "unverified")
        self.assertIsNone(v["checks"]["trailing_floor"]["ok"])

    def test_a_proposal_for_a_name_not_in_the_book_is_refused_not_crashed(self):
        # Arrange — a typo'd or already-closed symbol
        book = {**self.BOOK, "proposals": [{"symbol": "ZZZ", "stop": 10.0}]}
        # Act
        v = report(book, CONFIG)["proposals"][0]
        # Assert — say which name we could not find; never validate against nothing
        self.assertEqual(v["symbol"], "ZZZ")
        self.assertEqual(v["verdict"], "unknown_position")


class TestAnchor(unittest.TestCase):
    """A raise names the swing low, not the level. The buffer, the floor and the only-up comparison
    are arithmetic and belong here; picking the low is the one step that needs eyes."""

    BOOK = {"session_capital": 10000.0, "positions": [
        {"symbol": "X", "qty": 20, "entry": 100.0, "dps": 0.0, "stop": 95.0,
         "price": 130.0, "atr": 10.0},
    ]}

    def anchor(self, value, **kw):
        payload = {**self.BOOK, "proposals": [{"symbol": "X", "anchor": value, **kw}]}
        return report(payload, {**CONFIG, "trailing_buffer_atr": 1.0})["proposals"][0]

    def test_the_level_is_derived_from_the_anchor(self):
        # Arrange / Act — swing low at 118, buffer 1 x ATR, floor at 130 - 2 x 10
        v = self.anchor(118.0)
        # Assert
        self.assertEqual(v["derived_stop"], 108.0)
        self.assertEqual(v["anchor"], 118.0)
        self.assertEqual(v["verdict"], "legal")

    def test_an_anchor_too_close_to_price_yields_no_move_not_a_refusal(self):
        # Arrange / Act — swing low at 125 gives 115, inside the floor at 110
        v = self.anchor(125.0)
        # Assert — nothing to propose tonight is a different finding from "you may not do that";
        # the floor delays the trailing stop, so the answer is to wait for the next swing low
        self.assertEqual(v["verdict"], "no_move")
        self.assertEqual(v["reason"], "inside_floor")
        self.assertEqual(v["derived_stop"], 115.0)

    def test_an_anchor_below_the_standing_stop_yields_no_move(self):
        # Arrange / Act — swing low at 104 gives 94, under the stop already in the market at 95
        v = self.anchor(104.0)
        # Assert — structure has not caught up with the stop yet; nothing to do, nothing broken
        self.assertEqual(v["verdict"], "no_move")
        self.assertEqual(v["reason"], "not_above_stop")
        self.assertEqual(v["derived_stop"], 94.0)

    def test_an_anchor_a_later_session_traded_through_is_refused_before_the_floor(self):
        # Arrange / Act — swing low at 118, but a later session printed 117.9; the level it would
        # give (108) clears the floor at 110 comfortably, so only the anchor rule can catch this
        v = self.anchor(118.0, lowest_low_since_anchor=117.9)
        # Assert — a low price has traded through is not structure; the order of the two checks is
        # the point, since the floor would have let this move pass
        self.assertEqual(v["verdict"], "no_move")
        self.assertEqual(v["reason"], "anchor_undercut")
        self.assertIsNone(v["derived_stop"])

    def test_an_anchor_only_retested_still_stands(self):
        # Arrange / Act — price came back to the low to the grosz, but never through it
        v = self.anchor(118.0, lowest_low_since_anchor=118.0)
        # Assert — an exact retest is a level defended, not a level lost
        self.assertEqual(v["verdict"], "legal")
        self.assertEqual(v["derived_stop"], 108.0)

    def test_without_atr_the_level_cannot_be_derived_at_all(self):
        # Arrange — no ATR for this name, so neither the buffer nor the floor can be computed
        payload = {"session_capital": 10000.0, "positions": [
            {"symbol": "X", "qty": 20, "entry": 100.0, "dps": 0.0, "stop": 95.0, "price": 130.0},
        ], "proposals": [{"symbol": "X", "anchor": 118.0}]}
        # Act
        v = report(payload, {**CONFIG, "trailing_buffer_atr": 1.0})["proposals"][0]
        # Assert — untestable is never permission, and here it is not even computable
        self.assertEqual(v["verdict"], "unverified")
        self.assertIsNone(v["derived_stop"])

    def test_an_anchor_and_an_explicit_stop_together_are_ambiguous(self):
        # Arrange / Act — two different ways of saying where the stop goes, in one proposal
        v = self.anchor(118.0, stop=108.0)
        # Assert — refuse rather than silently pick one of them
        self.assertEqual(v["verdict"], "ambiguous_proposal")

    def test_deriving_a_level_without_the_buffer_in_config_is_refused(self):
        # Arrange — a config that never declared how far under the anchor the stop belongs
        cfg = {k: v for k, v in CONFIG.items() if k != "trailing_buffer_atr"}
        payload = {**self.BOOK, "proposals": [{"symbol": "X", "anchor": 118.0}]}
        # Assert — asked for by name; never resolved by a number baked into the code
        with self.assertRaises(risk.ConfigError) as e:
            report(payload, cfg)
        self.assertIn("trailing_buffer_atr", str(e.exception))


class TestExDividendCorrection(unittest.TestCase):
    """The one move that may take a stop *down*: at an ex-dividend the price and the structure both
    fall by the DPS, so the stop follows and the entry base follows with it. The proposal states the
    resulting `dps`; nothing here inspects a state file."""

    BOOK = {"session_capital": 18437.30, "positions": [
        {"symbol": "NOVA.PL", "qty": 40, "entry": 90.00, "dps": 0.0, "stop": 86.50,
         "price": 88.20, "atr": 2.10},
    ]}

    def proposal(self, **kw):
        # as_of = the session being evaluated: the last one carrying the right to the dividend
        payload = {**self.BOOK, "as_of": "2026-06-12", "proposals": [{"symbol": "NOVA.PL", **kw}]}
        return report(payload, CONFIG)["proposals"][0]

    def test_stop_and_base_moving_down_together_is_legal(self):
        # Arrange / Act — 86.50 - 5.00, with the base taking the same step
        v = self.proposal(stop=81.50, dps=5.00, ex_date="2026-06-15")
        # Assert — risk per share is unchanged, so nothing was loosened
        self.assertEqual(v["verdict"], "legal")
        self.assertTrue(v["checks"]["risk_not_increased"])

    def test_a_half_correction_is_illegal(self):
        # Arrange / Act — stop cut by the dividend, base left where it was
        v = self.proposal(stop=81.50)
        # Assert — risk per share jumps 3.50 -> 8.50; the silent version of loosening a stop
        self.assertEqual(v["verdict"], "illegal")
        self.assertFalse(v["checks"]["risk_not_increased"])

    def test_a_correction_deeper_than_the_dividend_is_illegal(self):
        # Arrange / Act — "let's go to 79 so the gap surely misses it": 2.50 of extra room
        v = self.proposal(stop=79.00, dps=5.00)
        # Assert — the only move allowed away from price is exactly the dividend, never more
        self.assertEqual(v["verdict"], "illegal")
        self.assertFalse(v["checks"]["risk_not_increased"])

    def test_the_trailing_floor_does_not_govern_a_corporate_action(self):
        # Arrange / Act — a small dividend leaves the corrected stop above the floor (88.20 - 2x2.10)
        v = self.proposal(stop=86.10, dps=0.40, ex_date="2026-06-15")
        # Assert — the floor governs tightening; this is not one, and that is said, not assumed
        self.assertFalse(v["checks"]["trailing_floor"]["applies"])
        self.assertIsNone(v["checks"]["trailing_floor"]["floor"])
        self.assertEqual(v["verdict"], "legal")

    def test_the_correction_is_valid_only_before_the_price_goes_ex(self):
        # Arrange / Act — the same correction proposed on the ex-date itself, one evening too late
        payload = {**self.BOOK, "as_of": "2026-06-15",
                   "proposals": [{"symbol": "NOVA.PL", "stop": 81.50, "dps": 5.00,
                                  "ex_date": "2026-06-15"}]}
        v = report(payload, CONFIG)["proposals"][0]
        # Assert — once the price is ex, the structure is read on ex prices and this is plain
        # loosening. Missing the correction costs a tighter stop; it is not undone afterwards.
        self.assertEqual(v["verdict"], "illegal")
        self.assertFalse(v["checks"]["window"]["ok"])

    def test_the_same_correction_proposed_twice_is_refused_the_second_time(self):
        # Arrange — evening one corrects it, evening two reads the same ex-date off the carry-forward
        payload = {**self.BOOK, "as_of": "2026-06-16",
                   "proposals": [{"symbol": "NOVA.PL", "stop": 81.50, "dps": 5.00,
                                  "ex_date": "2026-06-15"}]}
        # Act
        v = report(payload, CONFIG)["proposals"][0]
        # Assert — without this, two 5.00 steps look legal one at a time and the stop drops 10.00
        self.assertEqual(v["verdict"], "illegal")

    def test_a_correction_without_its_ex_date_cannot_be_verified(self):
        # Arrange / Act — the amounts are consistent, but nothing says which evening this is valid on
        v = self.proposal(stop=81.50, dps=5.00)
        # Assert — untestable is not permission, the same way a missing ATR is not permission
        self.assertEqual(v["verdict"], "unverified")
        self.assertIsNone(v["checks"]["window"]["ok"])


class TestDrawdown(unittest.TestCase):
    """Peak and drawdown come from the run log — the only memory this skill has. Reported, not
    enforced: what a deep drawdown should trigger is the user's decision, not this script's."""

    HISTORY = [{"as_of": "2026-07-15", "capital": 10400.0},
               {"as_of": "2026-08-01", "capital": 10000.0}]

    def test_peak_is_the_highest_equity_ever_recorded(self):
        # Act
        d = risk.drawdown(self.HISTORY, capital=9854.0, threshold_pct=10.0)
        # Assert — measured from the peak, not from deposits or from the last reading
        self.assertEqual(d["peak"], 10400.0)
        self.assertEqual(d["peak_date"], "2026-07-15")
        self.assertEqual(d["dd_pct"], -5.25)
        self.assertEqual(d["status"], "within")

    def test_a_new_high_today_is_the_peak(self):
        d = risk.drawdown(self.HISTORY, capital=10800.0, threshold_pct=10.0)
        self.assertEqual(d["peak"], 10800.0)
        self.assertEqual(d["dd_pct"], 0.0)

    def test_a_rerun_on_the_same_date_replaces_that_days_point(self):
        # Arrange — the monitor ran twice one evening; only one of them is that day's history
        history = [{"as_of": "2026-08-01", "capital": 10400.0},   # superseded
                   {"as_of": "2026-08-01", "capital": 10000.0},
                   {"as_of": "2026-08-02", "capital": 9800.0}]
        # Act
        d = risk.drawdown(history, capital=9600.0, threshold_pct=10.0)
        # Assert — the discarded reading must not leave a phantom peak behind
        self.assertEqual(d["peak"], 10000.0)
        self.assertEqual(d["dd_pct"], -4.0)

    def test_an_empty_log_says_so_instead_of_reporting_no_drawdown(self):
        # Act
        d = risk.drawdown([], capital=9854.0, threshold_pct=10.0)
        # Assert — "0%" with no history behind it is false comfort
        self.assertEqual(d["status"], "no_history")
        self.assertIsNone(d["peak_date"])

    def test_a_drawdown_past_the_threshold_is_reported_as_beyond(self):
        # Act
        d = risk.drawdown(self.HISTORY, capital=9200.0, threshold_pct=10.0)
        # Assert — a reading, not a gate: nothing here blocks anything
        self.assertEqual(d["dd_pct"], -11.54)
        self.assertEqual(d["status"], "beyond")


class TestGoverningCapital(unittest.TestCase):
    """One quantity, two readings. The weekly one governs until the next, so a decision does not move
    because price moved on Wednesday."""

    HISTORY = [{"as_of": "2026-07-31", "capital": 10400.0},                        # before `reading`
               {"as_of": "2026-08-01", "reading": "weekly", "capital": 10000.0},
               {"as_of": "2026-08-08", "reading": "weekly", "capital": 9600.0},
               {"as_of": "2026-08-12", "reading": "daily", "capital": 9200.0}]

    def test_the_latest_weekly_reading_governs(self):
        # Act
        gc = risk.governing_capital_of(self.HISTORY, "2026-08-15")
        # Assert — later dailies do not displace it, and entries written before the field existed
        # cannot claim to govern: they came from close checks
        self.assertEqual(gc["capital"], 9600.0)
        self.assertEqual(gc["as_of"], "2026-08-08")
        self.assertEqual(gc["age_days"], 7)
        self.assertFalse(gc["stale"])

    def test_a_basis_older_than_the_cadence_is_stale(self):
        # Act — a fortnight after the last weekly review
        gc = risk.governing_capital_of(self.HISTORY, "2026-08-22")
        # Assert — flagged, not refused: a week-old basis beats no basis, and blocking the daily
        # process over a missed weekend would cost more than the miss
        self.assertEqual(gc["age_days"], 14)
        self.assertTrue(gc["stale"])

    def test_without_a_session_date_the_age_is_unknown_not_guessed(self):
        gc = risk.governing_capital_of(self.HISTORY)
        self.assertIsNone(gc["age_days"])
        self.assertFalse(gc["stale"])          # unknown age never reads as stale

    def test_a_ledger_with_no_weekly_reading_has_no_governing_capital(self):
        # Arrange — a Ledger kept before readings were labelled: one close-check entry
        history = [{"as_of": "2026-05-11", "capital": 10040.0}]
        # Assert — absent, never substituted by whatever was read today
        self.assertIsNone(risk.governing_capital_of(history, "2026-05-15"))
        self.assertIsNone(risk.governing_capital_of([], "2026-05-15"))


class TestTwoReadings(unittest.TestCase):
    """Frozen for decisions, fresh for measurement: limits are measured against the governing
    capital, the drawdown against the session's own reading."""

    HISTORY = [{"as_of": "2026-08-01", "reading": "weekly", "capital": 10000.0},
               {"as_of": "2026-08-14", "reading": "daily", "capital": 9800.0}]

    PAYLOAD = {"session_capital": 9000.0, "as_of": "2026-08-17", "positions": [
        {"symbol": "X", "qty": 20, "entry": 100.0, "dps": 0.0, "stop": 95.0, "price": 130.0}]}

    def test_limits_use_the_governing_reading_and_the_drawdown_uses_todays(self):
        # Act — the book is measured against 10 000 while equity has fallen to 9 000
        rep = risk.report(self.PAYLOAD, CONFIG, 10000.0, history=self.HISTORY)
        # Assert — a gate must not move because price moved mid-week...
        self.assertEqual(rep["gates"]["committed_cap"]["headroom_pln"], 500.0)    # 6% of 10 000 - 100
        # ...while the drawdown is a measurement and takes the fresh number
        self.assertEqual(rep["drawdown"]["dd_pct"], -10.0)                        # 9 000 vs peak

    def test_the_ledger_block_reports_facts_about_the_file(self):
        # Act
        led = risk.report(self.PAYLOAD, CONFIG, 10000.0, history=self.HISTORY)["ledger"]
        # Assert — no verdict on the gap: there is no trading calendar here, so Monday always sits
        # three calendar days after Friday with nothing missed. The caller reads it.
        self.assertEqual(led["entries"], 2)
        self.assertEqual(led["last_as_of"], "2026-08-14")
        self.assertEqual(led["gap_days"], 3)
        self.assertEqual(led["governing_capital"]["capital"], 10000.0)

    def test_logging_without_a_session_reading_is_refused(self):
        # Arrange — a payload that never said what today's equity was
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d)
        path = os.path.join(d, "ledger.jsonl")
        risk.append_ledger(path, {"as_of": "2026-08-01", "reading": "weekly", "capital": 10000.0})
        cfg = os.path.join(d, "risk-config.json")
        with open(cfg, "w") as f:
            json.dump(CONFIG, f)
        payload = {"as_of": "2026-08-17", "positions": []}
        # Assert — a reading that gets written to history must be a real reading
        with self.assertRaises(risk.ConfigError) as e:
            risk.main(["--config", cfg, "--ledger", path, "--log", "daily"],
                      stdin=io.StringIO(json.dumps(payload)), stdout=io.StringIO())
        self.assertIn("session_capital", str(e.exception))


class TestRunLog(unittest.TestCase):

    def setUp(self):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d)
        self.path = os.path.join(d, "equity-log.jsonl")

    def test_a_missing_log_reads_as_no_history(self):
        self.assertEqual(risk.read_ledger(self.path), [])

    def test_entries_append_and_read_back_in_order(self):
        risk.append_ledger(self.path, {"as_of": "2026-08-01", "capital": 10000.0})
        risk.append_ledger(self.path, {"as_of": "2026-08-02", "capital": 9800.0})
        self.assertEqual([e["capital"] for e in risk.read_ledger(self.path)], [10000.0, 9800.0])

    def test_drawdown_is_reported_only_when_a_history_is_supplied(self):
        payload = {"session_capital": 9600.0, "positions": [
            {"symbol": "X", "qty": 20, "entry": 100.0, "dps": 0.0, "stop": 95.0, "price": 130.0},
        ]}
        cfg = CONFIG
        # Act
        without = report(payload, cfg)
        with_hist = report(payload, cfg, history=[{"as_of": "2026-08-01", "capital": 10000.0}])
        # Assert — an ad-hoc "what if" run says nothing about drawdown rather than inventing one
        self.assertNotIn("drawdown", without)
        self.assertEqual(with_hist["drawdown"]["dd_pct"], -4.0)

    def run_cli(self, args, capital=9600.0, as_of="2026-08-22"):
        if not os.path.exists(self.path):     # a CLI run needs a governing reading to measure against
            risk.append_ledger(self.path, {"as_of": "2026-08-01", "reading": "weekly",
                                           "capital": 9600.0})
        d = os.path.dirname(self.path)
        cfg = os.path.join(d, "risk-config.json")
        with open(cfg, "w") as f:
            json.dump(CONFIG, f)
        payload = {"session_capital": capital, "as_of": as_of, "positions": [
            {"symbol": "X", "qty": 20, "entry": 100.0, "dps": 0.0, "stop": 95.0, "price": 130.0},
        ]}
        out = io.StringIO()
        risk.main(["--config", cfg, "--ledger", self.path] + args,
                  stdin=io.StringIO(json.dumps(payload)), stdout=out)
        return json.loads(out.getvalue())

    def test_writing_is_opt_in_so_a_what_if_run_cannot_pollute_the_ledger(self):
        # Act — no --log flag
        self.run_cli([])
        # Assert — only the seeded governing reading, nothing appended by this run
        self.assertEqual(len(risk.read_ledger(self.path)), 1)

    def test_log_appends_todays_point_and_reports_the_drawdown(self):
        # Arrange — a peak already on record
        risk.append_ledger(self.path, {"as_of": "2026-08-01", "reading": "weekly",
                                       "capital": 10000.0})
        # Act
        rep = self.run_cli(["--log", "daily"])
        # Assert
        self.assertEqual(rep["drawdown"]["dd_pct"], -4.0)
        self.assertEqual([e["capital"] for e in risk.read_ledger(self.path)], [10000.0, 9600.0])

    def test_the_writer_declares_which_kind_of_reading_it_is(self):
        # Act — the weekly review's run
        self.run_cli(["--log", "weekly"])
        # Assert — the script cannot tell which flow called it, so the caller says so. Without this
        # the governing reading would be indistinguishable from any Tuesday evening.
        self.assertEqual(risk.read_ledger(self.path)[-1]["reading"], "weekly")

    def test_a_bare_log_flag_is_refused(self):
        # Assert — defaulting to "daily" would mean the governing reading never gets recorded, and
        # nothing would ever error to say so
        with self.assertRaises(SystemExit):
            self.run_cli(["--log"])

    def test_logging_an_undated_run_is_refused(self):
        # Assert — an undated point cannot be placed in a history, and must not be guessed a date
        with self.assertRaises(risk.ConfigError) as e:
            self.run_cli(["--log", "daily"], as_of=None)
        self.assertIn("as_of", str(e.exception))

    def test_measuring_drawdown_without_its_threshold_is_refused(self):
        # Arrange — a config that never declared how deep a drawdown is tolerated
        cfg = {k: v for k, v in CONFIG.items() if k != "max_drawdown_pct"}
        payload = {"session_capital": 9600.0, "positions": []}
        # Assert — the threshold is only needed when a drawdown is actually reported, and then it is
        # asked for by name rather than assumed
        with self.assertRaises(risk.ConfigError) as e:
            report(payload, cfg, history=[{"as_of": "2026-08-01", "capital": 10000.0}])
        self.assertIn("max_drawdown_pct", str(e.exception))


class TestConfig(unittest.TestCase):
    """Thresholds live in one project-level file. Nothing may fall back to a value baked into code —
    a silent default is a risk limit nobody decided."""

    def write(self, body):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d)
        path = os.path.join(d, "risk-config.json")
        with open(path, "w") as f:
            f.write(body)
        return path

    def test_reads_the_thresholds(self):
        path = self.write(json.dumps(CONFIG))
        self.assertEqual(risk.load_config(path)["committed_risk_cap_pct"], 6.0)

    def test_a_missing_key_names_itself_so_the_skill_can_ask(self):
        cfg = {k: v for k, v in CONFIG.items() if k != "atr_band"}
        path = self.write(json.dumps(cfg))
        with self.assertRaises(risk.ConfigError) as e:
            risk.load_config(path)
        self.assertIn("atr_band", str(e.exception))

    def test_a_missing_file_names_the_path(self):
        with self.assertRaises(risk.ConfigError) as e:
            risk.load_config("/nonexistent/risk-config.json")
        self.assertIn("risk-config.json", str(e.exception))


class TestCli(unittest.TestCase):

    def test_reads_a_payload_from_stdin_and_prints_the_report(self):
        # Arrange
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d)
        cfg = os.path.join(d, "risk-config.json")
        with open(cfg, "w") as f:
            json.dump(CONFIG, f)
        ledger = os.path.join(d, "ledger.jsonl")
        risk.append_ledger(ledger, {"as_of": "2026-07-25", "reading": "weekly", "capital": 10000.0})
        payload = {"session_capital": 10000.0, "as_of": "2026-07-25", "positions": [
            {"symbol": "X", "qty": 20, "entry": 100.0, "dps": 0.0, "stop": 95.0, "price": 130.0},
        ]}
        out = io.StringIO()
        # Act — an explicit log path keeps the run hermetic: without it the default resolves against
        # the working directory and the suite would read the developer's real ledger.
        rc = risk.main(["--config", cfg, "--ledger", ledger],
                       stdin=io.StringIO(json.dumps(payload)), stdout=out)
        # Assert
        self.assertEqual(rc, 0)
        rep = json.loads(out.getvalue())
        self.assertEqual(rep["totals"]["heat"]["pln"], 700.0)
        self.assertIn("generated", rep)


if __name__ == "__main__":
    unittest.main(verbosity=2)
