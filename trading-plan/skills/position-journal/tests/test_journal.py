"""Deterministic, offline regression tests for scripts/journal.py.

No fixtures and nothing frozen: the script has no network and no clock — every event carries
its own date — so the suite is deterministic by construction.

Symbols, quantities, prices and dates here are invented. They are shaped like real ones —
whole share counts, fractional ETF tranches, two currencies — because that is what exercises
the folds, but no line describes a position anyone holds.

Run:  python3 -m unittest discover -s trading-plan/skills/position-journal/tests
"""
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "scripts"))
import journal  # noqa: E402


def isin_of(symbol):
    """An invented ISIN for an invented symbol: country ZZ is nobody's."""
    body = "ZZ000000" + symbol[:3]
    digits = "".join(str(int(c, 36)) for c in body)
    total = sum(sum(divmod(int(d) * (2 if i % 2 == 0 else 1), 10)) for i, d in enumerate(reversed(digits)))
    return journal.Isin(body + str(-total % 10))


def event(kind, date, symbol, **values):
    return journal.parse(dict({"as_of": date, "event": kind, "isin": isin_of(symbol).value,
                               "symbol": symbol}, **values))


def opened(date, symbol, qty, price, currency="PLN", role="momentum"):
    return event(journal.OPENED, date, symbol, name=symbol.split(".")[0].title(), role=role,
                 qty=qty, price=price, currency=currency)


def closed(date, symbol, qty, price, currency="PLN"):
    return event(journal.CLOSED, date, symbol, qty=qty, price=price, currency=currency)


def stop(date, symbol, level, currency="PLN"):
    return event("stop_set", date, symbol, level=level, currency=currency)


def cancel(date, symbol):
    return event("stop_cancelled", date, symbol)


def dividend(date, symbol, amount, currency="PLN"):
    return event("dividend_earned", date, symbol, amount_per_share=amount, currency=currency)


def day(text):
    return journal._day(text)


class JournalCase(unittest.TestCase):
    """A scratch log per test — nothing leaks between cases, nothing touches a real book."""

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.path = os.path.join(self.dir, "data", "journal.jsonl")

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def given(self, *events):
        for e in events:
            journal.append(self.path, e)

    def events(self):
        return journal.load(self.path)


# --- the transition table ----------------------------------------------------

class TestWrite(JournalCase):

    def test_an_open_on_a_free_symbol_is_recorded(self):
        payload, code = journal.write(self.path, opened("2024-02-05", "NOVA.PL", 12, 100.00))
        self.assertTrue(payload["written"])
        self.assertEqual(code, 0)
        self.assertEqual(len(self.events()), 1)

    def test_a_second_open_is_an_add_on_not_a_duplicate(self):
        # Arrange — a position already held
        self.given(opened("2024-02-05", "NOVA.PL", 12, 100.00))
        # Act — buying more of the same name
        payload, code = journal.write(self.path, opened("2024-03-14", "NOVA.PL", 8, 110.00))
        # Assert — legal; the rules' gate on add-ons lives in sizing, not here
        self.assertTrue(payload["written"])
        self.assertEqual(code, 0)

    def test_a_close_matching_the_held_quantity_is_recorded(self):
        self.given(opened("2024-04-02", "ACME.PL", 80, 25.00))
        payload, code = journal.write(self.path, closed("2024-04-19", "ACME.PL", 80, 22.50))
        self.assertTrue(payload["written"])
        self.assertEqual(code, 0)

    def test_the_close_of_a_position_built_from_tranches_matches_their_sum(self):
        self.given(opened("2024-02-05", "NOVA.PL", 12, 100.00),
                   opened("2024-03-14", "NOVA.PL", 8, 110.00))
        payload, _ = journal.write(self.path, closed("2024-03-28", "NOVA.PL", 20, 95.00))
        self.assertTrue(payload["written"])

    def test_re_running_the_same_event_writes_nothing_and_does_not_fail(self):
        # Arrange — the morning check already recorded this stop-out
        self.given(closed("2024-04-19", "ACME.PL", 80, 22.50))
        # Act — the same session runs again
        payload, code = journal.write(self.path, closed("2024-04-19", "ACME.PL", 80, 22.50))
        # Assert — a re-run is harmless, so the flow must carry on, not stop
        self.assertFalse(payload["written"])
        self.assertEqual(payload["reason"], "already recorded")
        self.assertEqual(code, 0)
        self.assertEqual(len(self.events()), 1)

    def test_a_harmless_rerun_does_not_report_what_the_log_believes(self):
        # Assert — last_event is for diagnosing a real problem, not noise on the happy path
        self.given(closed("2024-04-19", "ACME.PL", 80, 22.50))
        payload, _ = journal.write(self.path, closed("2024-04-19", "ACME.PL", 80, 22.50))
        self.assertNotIn("last_event", payload)

    def test_a_close_on_a_symbol_we_do_not_hold_is_refused_not_crashed(self):
        payload, code = journal.write(self.path, closed("2024-04-19", "ACME.PL", 80, 22.50))
        self.assertFalse(payload["written"])
        self.assertEqual(payload["reason"], "no open position")
        self.assertEqual(code, 1)
        self.assertEqual(self.events(), [])

    def test_a_close_after_a_close_is_refused(self):
        self.given(opened("2024-04-02", "ACME.PL", 80, 25.00),
                   closed("2024-04-19", "ACME.PL", 80, 22.50))
        payload, code = journal.write(self.path, closed("2024-04-22", "ACME.PL", 80, 22.00))
        self.assertEqual(payload["reason"], "no open position")
        self.assertEqual(code, 1)

    def test_a_partial_close_is_recorded_because_the_log_holds_facts_not_verdicts(self):
        # Scaling out can predate the rule that bans it. Whether it should have happened
        # is the deciding flow's business; that it happened is this file's.
        self.given(opened("2024-04-02", "ACME.PL", 80, 25.00))
        payload, code = journal.write(self.path, closed("2024-04-19", "ACME.PL", 40, 22.50))
        self.assertTrue(payload["written"])
        self.assertEqual(code, 0)

    def test_a_close_for_more_than_we_hold_is_refused(self):
        # A transcription slip off a screenshot looks exactly like this
        self.given(opened("2024-04-02", "ACME.PL", 80, 25.00))
        payload, code = journal.write(self.path, closed("2024-04-19", "ACME.PL", 110, 22.50))
        self.assertEqual(payload["reason"], "qty exceeds position")
        self.assertEqual(code, 1)

    def test_an_event_dated_before_the_symbols_last_one_is_refused(self):
        self.given(opened("2024-04-02", "ACME.PL", 80, 25.00),
                   closed("2024-04-19", "ACME.PL", 80, 22.50))
        payload, code = journal.write(self.path, opened("2024-04-08", "ACME.PL", 10, 26.00))
        self.assertEqual(payload["reason"], "out of order")
        self.assertEqual(code, 1)

    def test_yesterdays_stop_out_is_accepted_because_nothing_newer_exists(self):
        # Arrange — a morning check recording the previous session's exit is normal
        self.given(opened("2024-04-02", "ACME.PL", 80, 25.00))
        # Act — dated yesterday, written today
        payload, code = journal.write(self.path, closed("2024-04-19", "ACME.PL", 80, 22.50))
        # Assert — backdating is only refused when it lands behind something already recorded
        self.assertTrue(payload["written"])
        self.assertEqual(code, 0)

    def test_another_symbols_later_event_does_not_block_this_one(self):
        # Ordering is per symbol; two names have independent timelines
        self.given(closed("2024-08-21", "TERA.PL", 3, 380.00))
        payload, code = journal.write(self.path, opened("2024-08-05", "ORBI.PL", 4, 300.00))
        self.assertTrue(payload["written"])
        self.assertEqual(code, 0)

    def test_a_state_refusal_reports_what_the_log_believes(self):
        # Assert — without this the operator has to open the file mid-error
        self.given(opened("2024-04-02", "ACME.PL", 80, 25.00),
                   closed("2024-04-19", "ACME.PL", 80, 22.50))
        payload, _ = journal.write(self.path, closed("2024-04-22", "ACME.PL", 80, 22.00))
        self.assertEqual(payload["last_event"], "position_closed 2024-04-19")

    def test_a_refused_event_echoes_the_call_so_the_error_names_its_subject(self):
        payload, _ = journal.write(self.path, closed("2024-04-19", "ACME.PL", 80, 22.50))
        self.assertEqual(payload["symbol"], "ACME.PL")
        self.assertEqual(payload["event"], "position_closed")
        self.assertEqual(payload["as_of"], "2024-04-19")

    def keys_written(self, candidate):
        journal.write(self.path, candidate)
        with open(self.path, encoding="utf-8") as f:
            return list(json.loads(f.readlines()[-1]).keys())

    def test_an_opened_line_keeps_its_fields_in_a_fixed_order(self):
        # git diffs are read by humans; a shuffled key order makes them unreadable
        self.assertEqual(self.keys_written(opened("2024-04-02", "ACME.PL", 80, 25.00)),
                         ["as_of", "event", "isin", "symbol", "name", "role", "qty", "price", "currency"])

    def test_a_closed_line_keeps_its_fields_in_a_fixed_order(self):
        self.given(opened("2024-04-02", "ACME.PL", 80, 25.00))
        self.assertEqual(self.keys_written(closed("2024-04-19", "ACME.PL", 80, 22.50)),
                         ["as_of", "event", "isin", "symbol", "qty", "price", "currency"])

    def test_a_stop_set_line_keeps_its_fields_in_a_fixed_order(self):
        self.given(opened("2024-04-02", "ACME.PL", 80, 25.00))
        self.assertEqual(self.keys_written(stop("2024-04-02", "ACME.PL", 23.00)),
                         ["as_of", "event", "isin", "symbol", "level", "currency"])

    def test_a_stop_cancelled_line_keeps_its_fields_in_a_fixed_order(self):
        self.given(opened("2024-04-02", "ACME.PL", 80, 25.00), stop("2024-04-02", "ACME.PL", 23.00))
        self.assertEqual(self.keys_written(cancel("2024-04-03", "ACME.PL")),
                         ["as_of", "event", "isin", "symbol"])

    def test_a_dividend_line_keeps_its_fields_in_a_fixed_order(self):
        self.given(opened("2024-04-02", "ACME.PL", 80, 25.00))
        self.assertEqual(self.keys_written(dividend("2024-04-11", "ACME.PL", 1.20)),
                         ["as_of", "event", "isin", "symbol", "amount_per_share", "currency"])


# --- A: what we hold ---------------------------------------------------------

class TestState(JournalCase):

    def test_a_closed_symbol_does_not_appear(self):
        self.given(opened("2024-04-02", "ACME.PL", 80, 25.00),
                   closed("2024-04-19", "ACME.PL", 80, 22.50))
        self.assertEqual(journal.state(self.events())["positions"], [])

    def test_quantity_is_the_sum_of_tranches(self):
        self.given(opened("2024-02-05", "NOVA.PL", 12, 100.00),
                   opened("2024-03-14", "NOVA.PL", 8, 110.00))
        self.assertEqual(journal.state(self.events())["positions"][0]["qty"], 20)

    def test_entry_is_the_weighted_average_of_tranches(self):
        # 10 @ 40.00 and 10 @ 30.00 average to 35.00
        self.given(opened("2024-02-05", "NOVA.PL", 10, 40.00),
                   opened("2024-03-14", "NOVA.PL", 10, 30.00))
        self.assertEqual(journal.state(self.events())["positions"][0]["entry"], 35.00)

    def test_a_single_tranche_position_reports_the_price_it_was_bought_at(self):
        self.given(opened("2024-02-05", "NOVA.PL", 12, 100.00))
        self.assertEqual(journal.state(self.events())["positions"][0]["entry"], 100.00)

    def test_opened_is_the_first_tranche_not_the_last(self):
        self.given(opened("2023-11-06", "VEGA.DE", 4.1111, 30.00, "EUR"),
                   opened("2024-02-19", "VEGA.DE", 2.3333, 32.00, "EUR"))
        self.assertEqual(journal.state(self.events())["positions"][0]["opened"], "2023-11-06")

    def test_a_re_entry_shows_only_the_current_episode(self):
        # Arrange — a name sold in April and bought back in June
        self.given(opened("2024-03-05", "ZEN.PL", 20, 60.00),
                   closed("2024-04-18", "ZEN.PL", 20, 55.00),
                   opened("2024-06-11", "ZEN.PL", 15, 58.00))
        position = journal.state(self.events())["positions"][0]
        # Assert — the old episode must not leak into what we hold now
        self.assertEqual(position["qty"], 15)
        self.assertEqual(position["opened"], "2024-06-11")

    def test_positions_keep_their_own_currency(self):
        self.given(opened("2024-02-05", "NOVA.PL", 12, 100.00),
                   opened("2023-11-06", "VEGA.DE", 9.6666, 31.00, "EUR"))
        by_symbol = {p["symbol"]: p for p in journal.state(self.events())["positions"]}
        self.assertEqual(by_symbol["NOVA.PL"]["currency"], "PLN")
        self.assertEqual(by_symbol["VEGA.DE"]["currency"], "EUR")

    def test_a_partial_close_reduces_the_position_without_ending_it(self):
        self.given(opened("2024-01-08", "LUNA.PL", 6, 200.00),
                   opened("2024-01-29", "LUNA.PL", 2.5, 210.00),
                   closed("2024-02-26", "LUNA.PL", 6, 190.00))
        position = journal.state(self.events())["positions"][0]
        self.assertEqual(position["qty"], 2.5)
        self.assertEqual(position["opened"], "2024-01-08")   # still the same holding

    def test_a_close_that_takes_the_balance_to_zero_ends_the_episode(self):
        self.given(opened("2024-01-08", "LUNA.PL", 6, 200.00),
                   closed("2024-02-26", "LUNA.PL", 3, 190.00),
                   closed("2024-05-20", "LUNA.PL", 3, 175.00))
        self.assertEqual(journal.state(self.events())["positions"], [])

    def test_entry_stays_the_average_of_what_we_bought_not_of_what_is_left(self):
        # Selling part of a position does not re-price the shares still held
        self.given(opened("2024-02-05", "NOVA.PL", 10, 40.00),
                   opened("2024-03-14", "NOVA.PL", 10, 30.00),
                   closed("2024-03-28", "NOVA.PL", 5, 35.00))
        self.assertEqual(journal.state(self.events())["positions"][0]["entry"], 35.00)

    def test_three_fractional_tranches_sum_without_float_noise(self):
        self.given(opened("2023-11-06", "VEGA.DE", 4.1111, 30.00, "EUR"),
                   opened("2024-01-15", "VEGA.DE", 3.2222, 31.50, "EUR"),
                   opened("2024-02-19", "VEGA.DE", 2.3333, 32.00, "EUR"))
        self.assertEqual(journal.state(self.events())["positions"][0]["qty"], 9.6666)


# --- B: was this name ever ours ----------------------------------------------

class TestHistory(JournalCase):

    def test_a_name_never_held_has_no_episodes(self):
        self.given(opened("2024-02-05", "NOVA.PL", 12, 100.00))
        self.assertEqual(journal.history(self.events(), isin_of("KITE.PL"))["episodes"], [])

    def test_a_closed_episode_carries_the_date_and_price_we_left_at(self):
        # The weekly needs both to say what changed since the exit
        self.given(opened("2024-02-12", "HELM.PL", 25, 80.00),
                   closed("2024-05-03", "HELM.PL", 25, 92.50))
        episode = journal.history(self.events(), isin_of("HELM.PL"))["episodes"][0]
        self.assertEqual(episode["closed"], "2024-05-03")
        self.assertEqual(episode["exit"], 92.50)

    def test_an_open_position_has_an_episode_with_nothing_on_the_exit_side(self):
        # One shape, no special case — null rather than an absent key
        self.given(opened("2024-06-11", "ZEN.PL", 15, 58.00))
        episode = journal.history(self.events(), isin_of("ZEN.PL"))["episodes"][0]
        self.assertIsNone(episode["closed"])
        self.assertIsNone(episode["exit"])

    def test_a_re_entry_shows_both_episodes_in_order(self):
        # Arrange — the case the journal exists for
        self.given(opened("2024-03-05", "ZEN.PL", 20, 60.00),
                   closed("2024-04-18", "ZEN.PL", 20, 55.00),
                   opened("2024-06-11", "ZEN.PL", 15, 58.00))
        episodes = journal.history(self.events(), isin_of("ZEN.PL"))["episodes"]
        self.assertEqual(len(episodes), 2)
        self.assertEqual(episodes[0]["closed"], "2024-04-18")
        self.assertIsNone(episodes[1]["closed"])


# --- C: how many shares on a date --------------------------------------------

class TestHeld(JournalCase):

    def test_before_the_first_purchase_we_held_nothing(self):
        # The dividend case: ex-date 2024-07-15, position opened six sessions later
        self.given(opened("2024-07-23", "TERA.PL", 3, 400.00))
        self.assertEqual(journal.held(self.events(), isin_of("TERA.PL"), day("2024-07-15"))["qty_on_date"], 0)

    def test_on_the_open_date_we_already_held_it(self):
        self.given(opened("2024-07-23", "TERA.PL", 3, 400.00))
        self.assertEqual(journal.held(self.events(), isin_of("TERA.PL"), day("2024-07-23"))["qty_on_date"], 3)

    def test_between_tranches_only_the_shares_bought_so_far_count(self):
        # Assert — returning the current size here would treble a dividend
        self.given(opened("2023-11-06", "VEGA.DE", 4.1111, 30.00, "EUR"),
                   opened("2024-01-15", "VEGA.DE", 3.2222, 31.50, "EUR"),
                   opened("2024-02-19", "VEGA.DE", 2.3333, 32.00, "EUR"))
        self.assertEqual(journal.held(self.events(), isin_of("VEGA.DE"), day("2024-01-02"))["qty_on_date"], 4.1111)

    def test_on_the_close_date_we_still_held_the_position(self):
        # The day of the sale still counts. Dividend entitlement is judged separately.
        self.given(opened("2024-04-02", "ACME.PL", 80, 25.00),
                   closed("2024-04-19", "ACME.PL", 80, 22.50))
        self.assertEqual(journal.held(self.events(), isin_of("ACME.PL"), day("2024-04-19"))["qty_on_date"], 80)

    def test_after_the_close_we_held_nothing(self):
        self.given(opened("2024-04-02", "ACME.PL", 80, 25.00),
                   closed("2024-04-19", "ACME.PL", 80, 22.50))
        self.assertEqual(journal.held(self.events(), isin_of("ACME.PL"), day("2024-04-22"))["qty_on_date"], 0)

    def test_after_a_partial_close_only_the_remaining_shares_count(self):
        self.given(opened("2024-01-08", "LUNA.PL", 6, 200.00),
                   opened("2024-01-29", "LUNA.PL", 2.5, 210.00),
                   closed("2024-02-26", "LUNA.PL", 6, 190.00))
        self.assertEqual(journal.held(self.events(), isin_of("LUNA.PL"), day("2024-03-04"))["qty_on_date"], 2.5)

    def test_on_the_day_of_a_partial_close_we_still_held_the_larger_position(self):
        # Same boundary as a full close: the session's holding is what counts
        self.given(opened("2024-01-08", "LUNA.PL", 6, 200.00),
                   closed("2024-02-26", "LUNA.PL", 3, 190.00))
        self.assertEqual(journal.held(self.events(), isin_of("LUNA.PL"), day("2024-02-26"))["qty_on_date"], 6)

    def test_a_name_never_held_is_zero_not_an_error(self):
        self.assertEqual(journal.held(self.events(), isin_of("KITE.PL"), day("2024-04-19"))["qty_on_date"], 0)

    def test_a_date_between_two_episodes_is_zero(self):
        self.given(opened("2024-03-05", "ZEN.PL", 20, 60.00),
                   closed("2024-04-18", "ZEN.PL", 20, 55.00),
                   opened("2024-06-11", "ZEN.PL", 15, 58.00))
        self.assertEqual(journal.held(self.events(), isin_of("ZEN.PL"), day("2024-05-10"))["qty_on_date"], 0)

    def test_the_answer_is_a_count_so_it_cannot_be_multiplied_by_the_wrong_size(self):
        self.given(opened("2024-03-05", "ZEN.PL", 20, 60.00),
                   closed("2024-04-18", "ZEN.PL", 20, 55.00),
                   opened("2024-06-11", "ZEN.PL", 15, 58.00))
        self.assertEqual(journal.held(self.events(), isin_of("ZEN.PL"), day("2024-03-20"))["qty_on_date"], 20)


# --- the log as a whole ------------------------------------------------------

class TestCheck(JournalCase):

    def test_a_clean_log_passes(self):
        self.given(opened("2024-04-02", "ACME.PL", 80, 25.00),
                   closed("2024-04-19", "ACME.PL", 80, 22.50))
        report = journal.check(self.path)
        self.assertTrue(report["ok"])
        self.assertEqual(report["events"], 2)

    def test_a_missing_journal_is_an_empty_one_not_a_crash(self):
        report = journal.check(self.path)
        self.assertTrue(report["ok"])
        self.assertEqual(report["events"], 0)

    def test_a_close_without_an_open_is_found_with_its_line_number(self):
        # A hand-built log is exactly where this happens
        self.given(opened("2024-04-02", "ACME.PL", 80, 25.00),
                   closed("2024-04-19", "ACME.PL", 80, 22.50),
                   closed("2024-04-22", "ACME.PL", 80, 22.00))
        report = journal.check(self.path)
        self.assertFalse(report["ok"])
        self.assertEqual(report["problems"][0]["line"], 3)
        self.assertEqual(report["problems"][0]["reason"], "no open position")

    def test_check_uses_the_same_rule_as_the_write_path(self):
        # Two copies of the invariant would drift; this pins that they are one
        self.given(opened("2024-04-02", "ACME.PL", 80, 25.00),
                   opened("2024-03-11", "ACME.PL", 10, 26.00))
        self.assertEqual(journal.check(self.path)["problems"][0]["reason"], "out of order")


# --- stops -------------------------------------------------------------------

class TestStops(JournalCase):

    def position(self):
        return journal.state(self.events())["positions"][0]

    def record(self, *candidates):
        return [journal.write(self.path, c) for c in candidates]

    def setUp(self):
        super().setUp()
        self.given(opened("2024-04-02", "ACME.PL", 80, 25.00))

    def test_a_set_stop_shows_with_the_day_it_was_seen(self):
        self.record(stop("2024-04-03", "ACME.PL", 23.00))
        p = self.position()
        self.assertEqual((p["stop_status"], p["stop_level"], p["stop_as_of"]), ("set", 23.0, "2024-04-03"))

    def test_a_second_different_move_on_the_same_day_is_written(self):
        # The (date, event, symbol) key would have dropped it without a word
        results = self.record(stop("2024-04-03", "ACME.PL", 23.00), stop("2024-04-03", "ACME.PL", 24.00))
        self.assertTrue(results[1][0]["written"])
        self.assertEqual(self.position()["stop_level"], 24.0)

    def test_moving_back_to_an_earlier_level_the_same_day_is_written(self):
        results = self.record(stop("2024-04-03", "ACME.PL", 23.00), stop("2024-04-03", "ACME.PL", 24.00),
                              stop("2024-04-03", "ACME.PL", 23.00))
        self.assertTrue(results[2][0]["written"])
        self.assertEqual(self.position()["stop_level"], 23.0)

    def test_seeing_the_same_level_again_writes_nothing_and_keeps_the_first_date(self):
        results = self.record(stop("2024-04-03", "ACME.PL", 23.00), stop("2024-04-08", "ACME.PL", 23.00))
        self.assertEqual(results[1], (dict(results[1][0], reason="already recorded"), 0))
        self.assertEqual(self.position()["stop_as_of"], "2024-04-03")

    def test_a_re_run_of_an_earlier_session_is_harmless(self):
        self.record(stop("2024-04-03", "ACME.PL", 23.00), stop("2024-04-08", "ACME.PL", 24.00))
        payload, code = journal.write(self.path, stop("2024-04-03", "ACME.PL", 23.00))
        self.assertEqual((payload["reason"], code), ("already recorded", 0))
        self.assertEqual(self.position()["stop_level"], 24.0)

    def test_a_re_run_after_the_position_closed_is_harmless(self):
        self.record(stop("2024-04-03", "ACME.PL", 23.00), closed("2024-04-03", "ACME.PL", 80, 23.00))
        payload, code = journal.write(self.path, stop("2024-04-03", "ACME.PL", 23.00))
        self.assertEqual((payload["reason"], code), ("already recorded", 0))

    def test_a_new_level_dated_before_the_last_event_is_out_of_order(self):
        self.record(stop("2024-04-08", "ACME.PL", 24.00))
        payload, code = journal.write(self.path, stop("2024-04-03", "ACME.PL", 22.00))
        self.assertEqual((payload["reason"], code), ("out of order", 1))

    def test_a_cancelled_stop_is_missing_for_momentum(self):
        self.record(stop("2024-04-03", "ACME.PL", 23.00), cancel("2024-04-08", "ACME.PL"))
        p = self.position()
        self.assertEqual((p["stop_status"], p["stop_level"], p["stop_as_of"]), ("missing", None, None))

    def test_cancelling_where_there_is_no_stop_writes_nothing(self):
        payload, code = journal.write(self.path, cancel("2024-04-08", "ACME.PL"))
        self.assertEqual((payload["reason"], code), ("already recorded", 0))
        self.assertEqual(len(self.events()), 1)

    def test_a_passive_position_without_a_stop_does_not_require_one(self):
        self.given(opened("2024-04-02", "HELM.PL", 5, 80.00, role="passive"))
        by_symbol = {p["symbol"]: p for p in journal.state(self.events())["positions"]}
        self.assertEqual(by_symbol["HELM.PL"]["stop_status"], "not_required")

    def test_a_stop_in_another_currency_is_refused(self):
        payload, code = journal.write(self.path, stop("2024-04-03", "ACME.PL", 23.00, "EUR"))
        self.assertEqual((payload["reason"], code), ("currency mismatch", 1))

    def test_a_stop_without_a_position_is_refused(self):
        payload, code = journal.write(self.path, stop("2024-04-03", "KITE.PL", 23.00))
        self.assertEqual((payload["reason"], code), ("no open position", 1))

    def test_a_re_entry_starts_without_the_old_stop(self):
        self.record(stop("2024-04-03", "ACME.PL", 23.00), closed("2024-04-08", "ACME.PL", 80, 23.00),
                    opened("2024-05-02", "ACME.PL", 40, 26.00))
        self.assertEqual(self.position()["stop_status"], "missing")

    def test_a_partial_close_keeps_the_stop(self):
        self.record(stop("2024-04-03", "ACME.PL", 23.00), closed("2024-04-08", "ACME.PL", 40, 27.00))
        self.assertEqual(self.position()["stop_level"], 23.0)


# --- the order of dates, and add-ons that contradict the position -------------

class TestOrder(JournalCase):

    def setUp(self):
        super().setUp()
        self.given(opened("2024-04-02", "ACME.PL", 80, 25.00))

    def record(self, candidate):
        payload, code = journal.write(self.path, candidate)
        return ("written" if payload["written"] else payload["reason"]), code

    def test_a_late_add_on_is_not_blocked_by_a_stop_seen_since(self):
        self.record(stop("2024-04-08", "ACME.PL", 23.00))
        self.assertEqual(self.record(opened("2024-04-05", "ACME.PL", 10, 26.00)), ("written", 0))
        self.assertTrue(journal.check(self.path)["ok"])

    def test_a_late_partial_sale_is_not_blocked_by_a_stop_seen_since(self):
        self.record(stop("2024-04-08", "ACME.PL", 23.00))
        self.assertEqual(self.record(closed("2024-04-05", "ACME.PL", 30, 26.00)), ("written", 0))

    def test_a_full_close_dated_before_a_stop_record_contradicts_it(self):
        self.record(stop("2024-04-08", "ACME.PL", 23.00))
        self.assertEqual(self.record(closed("2024-04-05", "ACME.PL", 80, 26.00)), ("out of order", 1))

    def test_trades_still_keep_order_among_themselves(self):
        self.record(opened("2024-04-08", "ACME.PL", 10, 26.00))
        self.assertEqual(self.record(closed("2024-04-05", "ACME.PL", 30, 26.00)), ("out of order", 1))

    def test_a_stop_is_not_blocked_by_a_later_trade(self):
        self.record(opened("2024-04-08", "ACME.PL", 10, 26.00))
        self.assertEqual(self.record(stop("2024-04-05", "ACME.PL", 23.00)), ("written", 0))

    def test_a_stop_dated_before_the_position_was_opened_is_refused(self):
        self.assertEqual(self.record(stop("2024-04-01", "ACME.PL", 23.00)), ("out of order", 1))

    def test_an_unchanged_stop_re_run_after_a_later_move_is_harmless(self):
        # Seen on the 6th with no change, so no line of its own; raised on the 7th
        self.record(stop("2024-04-03", "ACME.PL", 23.00))
        self.record(stop("2024-04-07", "ACME.PL", 24.00))
        self.assertEqual(self.record(stop("2024-04-06", "ACME.PL", 23.00)), ("already recorded", 0))
        self.assertEqual(self.record(stop("2024-04-06", "ACME.PL", 22.00)), ("out of order", 1))

    def test_a_line_already_in_the_log_is_harmless_once_a_later_one_exists(self):
        # Two moves on one day, a third later: re-running that first day must not stop the review
        self.record(stop("2024-04-04", "ACME.PL", 22.00))
        self.record(stop("2024-04-04", "ACME.PL", 24.00))
        self.record(stop("2024-04-06", "ACME.PL", 23.00))
        self.assertEqual(self.record(stop("2024-04-04", "ACME.PL", 22.00)), ("already recorded", 0))

    def test_a_cancellation_is_compared_with_the_day_it_speaks_of(self):
        self.record(stop("2024-04-07", "ACME.PL", 24.00))
        self.assertEqual(self.record(cancel("2024-04-05", "ACME.PL")), ("already recorded", 0))
        self.record(cancel("2024-04-09", "ACME.PL"))
        self.assertEqual(self.record(cancel("2024-04-08", "ACME.PL")), ("out of order", 1))

    def test_an_add_on_with_another_role_is_refused(self):
        self.assertEqual(self.record(opened("2024-04-05", "ACME.PL", 10, 26.00, role="passive")),
                         ("role differs from the position", 1))

    def test_an_add_on_in_another_currency_is_refused(self):
        self.assertEqual(self.record(opened("2024-04-05", "ACME.PL", 10, 26.00, "EUR")), ("currency mismatch", 1))

    def test_a_sale_in_another_currency_is_refused(self):
        self.assertEqual(self.record(closed("2024-04-05", "ACME.PL", 10, 26.00, "EUR")), ("currency mismatch", 1))

    def test_check_names_the_line_of_a_contradicting_add_on(self):
        self.given(opened("2024-04-05", "ACME.PL", 10, 26.00, "EUR"))
        report = journal.check(self.path)
        self.assertEqual([(p["line"], p["reason"]) for p in report["problems"]], [(2, "currency mismatch")])


# --- dividends ---------------------------------------------------------------

class TestDividends(JournalCase):

    def setUp(self):
        super().setUp()
        self.given(opened("2024-04-02", "ACME.PL", 80, 25.00))

    def dps(self, on=None):
        return journal.state(self.events(), on and day(on))["positions"][0]["dps"]

    def test_dividends_since_the_open_add_up(self):
        journal.write(self.path, dividend("2024-04-11", "ACME.PL", 1.20))
        journal.write(self.path, dividend("2024-07-11", "ACME.PL", 0.30))
        self.assertEqual(self.dps(), 1.5)
        self.assertEqual(self.dps("2024-04-11"), 1.2)
        self.assertEqual(self.dps("2024-04-10"), 0)

    def test_tomorrows_dividend_does_not_block_todays_stop_or_close(self):
        journal.write(self.path, dividend("2024-04-11", "ACME.PL", 1.20))
        moved, _ = journal.write(self.path, stop("2024-04-10", "ACME.PL", 23.00))
        sold, _ = journal.write(self.path, closed("2024-04-10", "ACME.PL", 40, 27.00))
        self.assertTrue(moved["written"])
        self.assertTrue(sold["written"])
        self.assertTrue(journal.check(self.path)["ok"])

    def test_the_same_dividend_again_writes_nothing(self):
        journal.write(self.path, dividend("2024-04-11", "ACME.PL", 1.20))
        payload, code = journal.write(self.path, dividend("2024-04-11", "ACME.PL", 1.20))
        self.assertEqual((payload["reason"], code), ("already recorded", 0))

    def test_another_amount_on_the_same_date_is_an_error_not_a_silent_skip(self):
        journal.write(self.path, dividend("2024-04-11", "ACME.PL", 1.20))
        payload, code = journal.write(self.path, dividend("2024-04-11", "ACME.PL", 1.30))
        self.assertEqual((payload["reason"], code), ("conflicting dividend", 1))

    def test_a_dividend_in_another_currency_is_refused(self):
        payload, code = journal.write(self.path, dividend("2024-04-11", "ACME.PL", 1.20, "EUR"))
        self.assertEqual((payload["reason"], code), ("currency mismatch", 1))

    def test_shares_bought_on_the_ex_date_carry_no_dividend(self):
        payload, code = journal.write(self.path, dividend("2024-04-02", "ACME.PL", 1.20))
        self.assertEqual((payload["reason"], code), ("no shares held before the ex-date", 1))

    def test_after_a_close_a_dividend_is_accepted_if_the_shares_were_held_into_the_ex_date(self):
        journal.write(self.path, closed("2024-04-11", "ACME.PL", 80, 27.00))   # sold on the ex-date
        payload, code = journal.write(self.path, dividend("2024-04-11", "ACME.PL", 1.20))
        self.assertTrue(payload["written"])

    def test_shares_sold_the_day_before_the_ex_date_do_not_count(self):
        journal.write(self.path, closed("2024-04-10", "ACME.PL", 80, 27.00))
        payload, code = journal.write(self.path, dividend("2024-04-11", "ACME.PL", 1.20))
        self.assertEqual((payload["reason"], code), ("no open position", 1))

    def test_a_dividend_of_the_previous_holding_does_not_follow_into_the_new_one(self):
        journal.write(self.path, dividend("2024-04-11", "ACME.PL", 1.20))
        journal.write(self.path, closed("2024-04-19", "ACME.PL", 80, 22.50))
        journal.write(self.path, opened("2024-05-02", "ACME.PL", 40, 26.00))
        self.assertEqual(self.dps(), 0)


class TestStateOnADate(JournalCase):
    """`state --on D` is the portfolio as it stood when D ended."""

    def setUp(self):
        super().setUp()
        self.given(opened("2024-04-02", "ACME.PL", 80, 25.00), stop("2024-04-02", "ACME.PL", 23.00),
                   opened("2024-05-06", "HELM.PL", 10, 80.00), stop("2024-05-08", "ACME.PL", 24.00),
                   closed("2024-06-03", "ACME.PL", 80, 27.00))

    def on(self, text):
        return {p["symbol"]: p for p in journal.state(self.events(), day(text))["positions"]}

    def test_a_position_opened_later_is_not_there(self):
        self.assertEqual(list(self.on("2024-05-03")), ["ACME.PL"])

    def test_a_position_closed_later_is_there(self):
        self.assertEqual(list(self.on("2024-05-31")), ["ACME.PL", "HELM.PL"])
        self.assertEqual(self.on("2024-05-31")["ACME.PL"]["qty"], 80)

    def test_the_stop_is_the_one_of_that_day(self):
        p = self.on("2024-05-07")["ACME.PL"]
        self.assertEqual((p["stop_level"], p["stop_as_of"]), (23.0, "2024-04-02"))

    def test_an_add_on_made_later_does_not_count(self):
        self.given(opened("2024-07-01", "HELM.PL", 10, 90.00))
        p = self.on("2024-06-28")["HELM.PL"]
        self.assertEqual((p["qty"], p["entry"]), (10, 80.0))

    def test_without_a_date_it_is_everything_recorded(self):
        self.assertEqual([p["symbol"] for p in journal.state(self.events())["positions"]], ["HELM.PL"])


# --- types -------------------------------------------------------------------

class TestTypes(unittest.TestCase):

    def test_isin_examples_shared_with_stock_market_data(self):
        with open(os.path.join(HERE, "..", "..", "..", "testdata", "isin.json"), encoding="utf-8") as f:
            examples = json.load(f)
        for text in examples["valid"]:
            self.assertEqual(journal.Isin(text).value, text)
        for text in examples["invalid"]:
            with self.subTest(text=text), self.assertRaises(ValueError):
                journal.Isin(text)

    def test_a_line_with_a_bad_value_is_not_an_event(self):
        good = {"as_of": "2024-04-02", "event": "stop_set", "isin": isin_of("ACME.PL").value,
                "symbol": "ACME.PL", "level": 23.0, "currency": "PLN"}
        journal.parse(good)
        for key, bad in (("as_of", "2024-4-2"), ("as_of", "2024-02-30"), ("isin", "ACME.PL"),
                         ("symbol", "acme"), ("level", 0), ("level", -1), ("level", "23"),
                         ("level", float("nan")), ("currency", "zl"), ("event", "stop_moved")):
            with self.subTest(key=key, bad=bad), self.assertRaises(ValueError):
                journal.parse(dict(good, **{key: bad}))
        with self.assertRaises(ValueError):
            journal.parse(dict(good, note="free text"))


# --- the command line, and a journal from before ISINs -----------------------

FIXTURES = os.path.join(HERE, "fixtures")


class CliCase(JournalCase):

    def cli(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            try:
                code = journal.main(list(argv))
            except SystemExit as e:
                code = e.code
        return code, (json.loads(out.getvalue()) if out.getvalue() else None), err.getvalue()


class TestCli(CliCase):

    ARGS = ["--isin", isin_of("ACME.PL").value, "--symbol", "ACME.PL", "--name", "Acme Tools",
            "--role", "momentum", "--qty", "80", "--price", "25.00", "--currency", "PLN",
            "--date", "2024-04-02"]

    def test_journal_is_accepted_before_the_command_and_after_it(self):
        code, _, _ = self.cli("--journal", self.path, "opened", *self.ARGS)
        self.assertEqual(code, 0)
        code, report, _ = self.cli("check", "--journal", self.path)
        self.assertEqual((code, report["events"]), (0, 1))

    def test_every_write_argument_is_required(self):
        for i in range(0, len(self.ARGS), 2):
            with self.subTest(flag=self.ARGS[i]):
                code, _, _ = self.cli("--journal", self.path, "opened", *(self.ARGS[:i] + self.ARGS[i + 2:]))
                self.assertEqual(code, 2)
        self.assertFalse(os.path.exists(self.path))

    def test_a_bad_value_is_refused_and_nothing_is_written(self):
        args = list(self.ARGS)
        args[1] = "ZZ000000ACM0" if args[1][-1] != "0" else "ZZ000000ACM1"
        code, _, err = self.cli("--journal", self.path, "opened", *args)
        self.assertEqual(code, 2)
        self.assertIn("check digit", err)
        self.assertFalse(os.path.exists(self.path))


class TestConversion(CliCase):

    def setUp(self):
        super().setUp()
        self.old = os.path.join(self.dir, "old.jsonl")
        shutil.copy(os.path.join(FIXTURES, "legacy.jsonl"), self.old)
        self.mapping = os.path.join(FIXTURES, "mapping.json")
        with open(self.old, "rb") as f:
            self.original = f.read()

    def untouched(self):
        with open(self.old, "rb") as f:
            return f.read() == self.original

    def test_a_converted_journal_answers_as_the_old_tool_did(self):
        # before-conversion.json was produced by the tool as it was before ISINs, from legacy.jsonl
        with open(os.path.join(FIXTURES, "before-conversion.json"), encoding="utf-8") as f:
            before = json.load(f)
        with open(self.mapping, encoding="utf-8") as f:
            isins = {s: journal.Isin(who["isin"]) for s, who in json.load(f).items()}
        code, _, err = self.cli("convert", "--journal", self.old, "--mapping", self.mapping, "--out", self.path)
        self.assertEqual(code, 0, err)
        events = journal.load(self.path)

        todays = ("symbol", "qty", "currency", "opened", "entry")
        now = [{k: p[k] for k in todays} for p in journal.state(events)["positions"]]
        self.assertEqual(now, before["state"]["positions"])
        for symbol, isin in isins.items():
            with self.subTest(symbol=symbol):
                self.assertEqual(journal.history(events, isin)["episodes"], before["history"][symbol])
                self.assertEqual({d: journal.held(events, isin, day(d))["qty_on_date"]
                                  for d in before["held"][symbol]}, before["held"][symbol])
        self.assertTrue(journal.check(self.path)["ok"])
        self.assertTrue(self.untouched())

    def test_quantities_are_carried_over_exactly_as_written(self):
        # Rounded to four places these two buys would outweigh the sale and reopen a closed position
        rows = [("2024-04-02", "opened", 1.11115), ("2024-04-03", "opened", 1.11115),
                ("2024-04-19", "closed", 2.2223)]
        with open(self.old, "w", encoding="utf-8") as f:
            for date, kind, qty in rows:
                f.write(json.dumps({"as_of": date, "event": "position_" + kind, "symbol": "ACME.PL",
                                    "qty": qty, "price": 25.0, "currency": "PLN"}) + "\n")
        code, _, err = self.cli("convert", "--journal", self.old, "--mapping", self.mapping, "--out", self.path)
        self.assertEqual(code, 0, err)
        self.assertEqual([e.qty.value for e in journal.load(self.path)], [1.11115, 1.11115, 2.2223])
        self.assertEqual(journal.state(journal.load(self.path))["positions"], [])

    def test_conversion_names_the_line_that_contradicts_the_position(self):
        with open(self.old, "a", encoding="utf-8") as f:
            f.write(json.dumps({"as_of": "2024-07-24", "event": "position_closed", "symbol": "TERA.PL",
                                "qty": 1, "price": 410.0, "currency": "EUR"}) + "\n")
        code, _, err = self.cli("convert", "--journal", self.old, "--mapping", self.mapping, "--out", self.path)
        self.assertEqual(code, 1)
        self.assertIn('"line": 16, "reason": "currency mismatch"', err)
        self.assertFalse(os.path.exists(self.path))

    def test_a_mapping_of_the_wrong_shape_is_an_error_not_a_crash(self):
        wrong = os.path.join(self.dir, "list.json")
        with open(wrong, "w", encoding="utf-8") as f:
            f.write("[]")
        code, _, err = self.cli("convert", "--journal", self.old, "--mapping", wrong, "--out", self.path)
        self.assertEqual(code, 1)
        self.assertIn("expected", err)

    def test_a_write_after_a_line_without_its_newline_does_not_glue_them(self):
        first = opened("2024-04-02", "ACME.PL", 80, 25.00)
        self.given(first)
        with open(self.path, "rb+") as f:
            f.seek(-1, os.SEEK_END)
            f.truncate()
        journal.write(self.path, closed("2024-04-19", "ACME.PL", 80, 22.50))
        self.assertEqual(len(self.events()), 2)

    def test_every_command_refuses_an_unconverted_journal_and_leaves_it_alone(self):
        isin = isin_of("ACME.PL").value
        commands = [["state"], ["check"], ["history", "--isin", isin],
                    ["held", "--isin", isin, "--on", "2024-04-19"],
                    ["stop-set", "--isin", isin, "--symbol", "ACME.PL", "--level", "23",
                     "--currency", "PLN", "--date", "2024-08-01"]]
        for command in commands:
            with self.subTest(command=command[0]):
                code, payload, err = self.cli("--journal", self.old, *command)
                self.assertEqual(code, 1)
                self.assertIsNone(payload)          # never the answers of an empty journal
                self.assertIn("Convert it first", err)
                self.assertTrue(self.untouched())

    def test_a_symbol_without_a_mapping_is_an_error_and_writes_nothing(self):
        with open(self.mapping, encoding="utf-8") as f:
            mapping = json.load(f)
        del mapping["HELM.PL"]                      # a closed position: still required
        partial = os.path.join(self.dir, "partial.json")
        with open(partial, "w", encoding="utf-8") as f:
            json.dump(mapping, f)
        code, _, err = self.cli("convert", "--journal", self.old, "--mapping", partial, "--out", self.path)
        self.assertEqual(code, 1)
        self.assertIn("HELM.PL", err)
        self.assertFalse(os.path.exists(self.path))

    def test_conversion_never_writes_over_a_file(self):
        code, _, _ = self.cli("convert", "--journal", self.old, "--mapping", self.mapping, "--out", self.old)
        self.assertEqual(code, 1)
        self.assertTrue(self.untouched())


if __name__ == "__main__":
    unittest.main()
