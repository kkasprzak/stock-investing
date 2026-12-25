#!/usr/bin/env python3
"""Tests for sizing.py — deterministic, offline, stdlib-only.

Run:  python3 -m unittest discover -s trading-plan/skills/position-sizing/tests
"""
import io, json, os, shutil, sys, tempfile, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "scripts"))
import sizing  # noqa: E402

CONFIG = {"risk_per_trade_pct": 1.0, "committed_risk_cap_pct": 6.0,
          "concentration_cap_pct": 25.0, "cluster_cap_pct": 40.0,
          "atr_band": [2.0, 3.0], "entry_cost_cap_r": 0.05,
          "clusters": {"energy": ["VOLT.PL", "GRID.PL", "WATT.PL"]}}

# Capital 20 000 at 1% gives R = 200. A stop at 40.00 with ATR 1.00 puts the ceiling at 43.00, so the
# distance the size is taken at is 3.00.
BASE = {"governing_capital": 20000.0, "cash": 8000.0, "reserve": 0, "committed_risk_pln": 300.0,
        "holdings": [],
        "candidate": {"symbol": "KITE.PL", "stop": 40.0, "atr": 1.0}}


def payload(**kw):
    base = json.loads(json.dumps(BASE))
    base["candidate"].update(kw.pop("candidate", {}))
    base.update(kw)
    return base


class TestSize(unittest.TestCase):
    """Size is an output. Three limits cut it — per-issuer, cluster, cash — because a smaller
    position is always legal; the aggregate risk cap blocks instead, because its lever is how many
    positions are held, not how big this one is."""

    def test_size_follows_from_the_risk_budget(self):
        # Arrange / Act — R = 200, distance 3.00 -> 66.67 shares, floored
        out = sizing.size(payload(), CONFIG)
        # Assert — flooring keeps the risk under R; rounding up would spend over the budget
        self.assertEqual(out["qty"], 66)
        self.assertEqual(out["binding"], "risk")
        self.assertEqual(out["risk_pln"], 198.0)
        self.assertEqual(out["risk_pct"], 0.99)
        self.assertEqual(out["verdict"], "sized")

    def test_a_tight_stop_is_cut_by_the_per_issuer_cap(self):
        # Arrange / Act — 0.30 of distance buys 666 shares on the risk budget alone
        out = sizing.size(payload(candidate={"atr": 0.10}), CONFIG)
        # Assert — sizing by risk is unbounded above; the cap is what stops a tight stop from
        # turning the whole account into one name
        self.assertEqual(out["caps"]["risk"], 666)
        self.assertEqual(out["qty"], 124)                  # floor(25% x 20 000 / 40.30)
        self.assertEqual(out["binding"], "concentration")
        self.assertEqual(out["verdict"], "sized")

    def test_a_fund_has_no_per_issuer_cap(self):
        # Arrange / Act — a basket is not a single issuer, so the concentration cap does not apply
        out = sizing.size(payload(cash=40000.0, candidate={
            "symbol": "BASK.PL", "atr": 0.10, "is_fund": True}), CONFIG)
        # Assert — the same tight stop that was cut to 124 shares above is sized on risk alone
        self.assertEqual(out["qty"], 666)
        self.assertEqual(out["binding"], "risk")
        self.assertNotIn("concentration", out["caps"])

    def test_inputs_and_thresholds_come_back_with_the_answer(self):
        p = payload()
        out = sizing.size(p, CONFIG)
        # Assert — the caller transcribed these numbers; nothing else in the chain catches a slip
        self.assertEqual(out["inputs"], p)
        self.assertEqual(out["config"], CONFIG)

    ENERGY = [{"symbol": "VOLT.PL", "market_value": 3000.0},
              {"symbol": "GRID.PL", "market_value": 3500.0}]

    def test_a_third_name_in_a_cluster_is_cut_by_what_the_cluster_has_left(self):
        # Arrange — two energy positions already hold 6 500 of an 8 000 cluster cap
        out = sizing.size(payload(holdings=self.ENERGY,
                                  candidate={"symbol": "WATT.PL"}), CONFIG)
        # Assert — correlated names jump both stops on one headline, so the cap is on exposure and
        # it binds before either the risk budget (66) or the per-issuer cap (116)
        self.assertEqual(out["qty"], 34)                   # floor(1 500 / 43.00)
        self.assertEqual(out["binding"], "cluster")
        self.assertEqual(out["cluster"]["name"], "energy")
        self.assertEqual(out["cluster"]["members_held"], ["VOLT.PL", "GRID.PL"])

    def test_a_name_outside_every_cluster_has_no_cluster_limit(self):
        # Arrange / Act — KITE is in no cluster, and two energy names are held
        out = sizing.size(payload(holdings=self.ENERGY), CONFIG)
        # Assert — the limit is reported as not applicable, not silently passed
        self.assertEqual(out["qty"], 66)
        self.assertEqual(out["binding"], "risk")
        self.assertIsNone(out["cluster"])

    def test_cash_cuts_the_size_rather_than_refusing_the_trade(self):
        # Arrange / Act — the risk budget allows 66 shares, the account holds enough for two
        out = sizing.size(payload(cash=100.0), CONFIG)
        # Assert — there is no minimum position size in the rules, so a smaller one is always legal
        self.assertEqual(out["qty"], 2)
        self.assertEqual(out["binding"], "cash")
        self.assertEqual(out["verdict"], "sized")

    def test_a_limit_that_cuts_to_zero_is_no_size_with_the_reason_named(self):
        # Arrange — one share at the 1 660.00 ceiling costs more than the cluster has left
        out = sizing.size(payload(holdings=self.ENERGY, candidate={
            "symbol": "WATT.PL", "stop": 1600.0, "atr": 20.0}), CONFIG)
        # Assert — blocked arithmetically at any size, and it says which limit did it
        self.assertEqual(out["qty"], 0)
        self.assertEqual(out["binding"], "cluster")
        self.assertEqual(out["verdict"], "no_size")

    def test_a_cluster_already_over_its_cap_is_no_size_not_a_negative_position(self):
        # Arrange — the cap was breached before this candidate existed, by a held position
        # appreciating. Cluster headroom measures what is *left*, so it can already be spent.
        over = [{"symbol": "VOLT.PL", "market_value": 5000.0},
                {"symbol": "GRID.PL", "market_value": 3600.0}]   # 8 600 against an 8 000 cap
        out = sizing.size(payload(holdings=over, candidate={"symbol": "WATT.PL"}), CONFIG)
        # Assert — the precondition this test exists for
        self.assertLess(out["cluster"]["headroom_pln"], 0)
        # Assert — an exceeded cap means zero shares, never a negative position. floor() on a
        # negative headroom rounds *away* from zero (-13.95 -> -14), so an unclamped cut is both
        # nonsense and worse than the number it came from.
        self.assertEqual(out["qty"], 0)
        self.assertEqual(out["binding"], "cluster")
        self.assertEqual(out["verdict"], "no_size")
        # Assert — and the nonsense must not travel. A negative qty makes risk negative, which
        # *subtracts* from the aggregate and reports a breached book as having gained headroom.
        self.assertEqual(out["risk_pln"], 0.0)
        self.assertGreaterEqual(out["committed_cap"]["after_pln"],
                                out["committed_cap"]["before_pln"])

    def test_negative_cash_is_no_size_not_a_negative_position(self):
        # Arrange — an overdrawn account, and a book already over its 1 200 committed-risk cap. Cash,
        # like cluster headroom, measures what is left, so it too can be below zero.
        out = sizing.size(payload(cash=-500.0, committed_risk_pln=1201.0), CONFIG)
        # Assert — nothing to buy with is a true answer, not an error, and never a negative position
        self.assertEqual(out["qty"], 0)
        self.assertEqual(out["binding"], "cash")
        self.assertEqual(out["risk_pln"], 0.0)
        self.assertEqual(out["verdict"], "no_size")
        # Assert — a negative qty would subtract from the aggregate and pass a breached cap
        self.assertEqual(out["committed_cap"]["after_pln"], out["committed_cap"]["before_pln"])
        self.assertEqual(out["committed_cap"]["status"], "breach")


class TestReserve(unittest.TestCase):
    """The broker's free cash includes the reserve; only the rest can be spent on a position."""

    def test_the_cash_limit_is_measured_without_the_reserve(self):
        # Arrange / Act — 7 000 free, 6 900 of it reserved: 100 to spend
        out = sizing.size(payload(cash=7000.0, reserve=6900.0), CONFIG)
        # Assert
        self.assertEqual(out["qty"], 2)
        self.assertEqual(out["binding"], "cash")
        self.assertFalse(out["readings"]["cash_covers_full_r"])
        self.assertEqual((out["cash"], out["reserve"], out["cash_in_play"]),
                         (7000.0, 6900.0, 100.0))

    def test_a_reserve_larger_than_the_free_cash_is_no_size(self):
        out = sizing.size(payload(cash=500.0, reserve=7000.0), CONFIG)
        self.assertEqual(out["qty"], 0)
        self.assertEqual(out["verdict"], "no_size")

    def test_an_omitted_reserve_is_an_error_not_zero(self):
        p = payload()
        del p["reserve"]
        with self.assertRaises(sizing.PayloadError) as e:
            sizing.size(p, CONFIG)
        self.assertIn("reserve", str(e.exception))

    def test_a_negative_reserve_is_refused(self):
        with self.assertRaises(sizing.PayloadError):
            sizing.size(payload(reserve=-1.0), CONFIG)


class TestCommittedCap(unittest.TestCase):
    """The one limit that blocks instead of cutting: it bounds the portfolio's aggregate risk, whose
    lever is how many positions are held. Cutting against it would let many half-sized positions sit
    where `cap / R` says fewer full ones may."""

    def test_a_full_book_blocks_the_entry_and_says_how_much_room_is_left(self):
        # Arrange / Act — 1 100 of a 1 200 cap already committed; this trade would add 198
        out = sizing.size(payload(committed_risk_pln=1100.0), CONFIG)
        # Assert — the size still computes, so the note can say what was refused and by how much
        self.assertEqual(out["qty"], 66)
        self.assertEqual(out["verdict"], "blocked")
        self.assertEqual(out["committed_cap"]["headroom_r"], 0.5)
        self.assertEqual(out["committed_cap"]["after_pln"], 1298.0)

    def test_room_for_this_trade_leaves_the_verdict_alone(self):
        out = sizing.size(payload(committed_risk_pln=900.0), CONFIG)
        self.assertEqual(out["verdict"], "sized")
        self.assertEqual(out["committed_cap"]["status"], "pass")


class TestReadings(unittest.TestCase):
    """Volatility and cost inform whether to take the setup. Neither is ever a gate, and neither is
    ever a reason to widen the stop — the level comes from structure."""

    def test_the_stop_distance_in_atr_is_no_longer_a_reading(self):
        # Assert — sizing runs off `max_entry`, so the distance is the band's upper edge x ATR by
        # construction. A constant dressed as a reading invites a decision that cannot vary.
        out = sizing.size(payload(), CONFIG)
        self.assertNotIn("atr_multiple", out["readings"])
        self.assertNotIn("atr_reading", out["readings"])

    def test_round_trip_cost_is_expressed_in_R(self):
        # Arrange / Act — 0.06 of spread against 3.00 of stop distance
        out = sizing.size(payload(candidate={"spread_pln": 0.06}), CONFIG)
        # Assert — a tight stop buys a large position for the same R and pays the spread on all of it
        self.assertEqual(out["readings"]["cost_in_r"], 0.02)

    def test_without_a_spread_the_cost_is_absent_not_assumed(self):
        out = sizing.size(payload(), CONFIG)
        self.assertIsNone(out["readings"]["cost_in_r"])

    def test_the_position_R_implies_is_measured_against_available_cash(self):
        # Act — R / stop distance % is what a full-R position would cost: 200 / (3.00 / 43.00)
        out = sizing.size(payload(), CONFIG)
        # Assert — the condition for revisiting the capital definition: the day this stops fitting
        # in cash, the basis needs revisiting
        self.assertEqual(out["readings"]["full_r_position_pln"], 2866.67)
        self.assertTrue(out["readings"]["cash_covers_full_r"])


class TestEntryWindow(unittest.TestCase):
    """The entry price is an output, not an input. Size comes off the ceiling `stop + 3 x ATR`, so
    every fill inside the window costs at most 1R by construction; the floor is the highest of three
    candidates, and which one binds is worth reporting — it says how the setup is constrained."""

    def window(self, **cand):
        return payload(candidate={"spread_pln": 0.04, "trigger": 41.20, **cand})

    def test_the_window_stands_beside_the_readings_not_inside_them(self):
        # Assert — `readings` promises that none of its entries is a limit; the window is one
        out = sizing.size(self.window(), CONFIG)
        self.assertIn("entry_window", out)
        self.assertNotIn("entry_window", out["readings"])

    def test_the_atr_noise_band_can_be_the_binding_floor(self):
        # Arrange / Act — cost floor 40.80, noise floor 42.00, trigger 41.20
        out = sizing.size(self.window(), CONFIG)
        w = out["entry_window"]
        # Assert — the ceiling is 3 x ATR above the stop, the floor is the highest of the three
        self.assertEqual(w["max_entry"], 43.0)
        self.assertEqual(w["min_entry"], 42.0)
        self.assertEqual(w["min_entry_set_by"], "ATR noise band")
        self.assertEqual(w["min_entry_from_cost"], 40.8)
        self.assertEqual(w["min_entry_from_atr"], 42.0)
        self.assertEqual(w["min_entry_from_trigger"], 41.2)

    def test_the_trigger_can_be_the_binding_floor(self):
        # Arrange / Act — cost floor 25.40, noise floor 26.00, trigger 26.40. A different gate binds
        # under a different name, which is what catches one of the three hardcoded.
        out = sizing.size(payload(governing_capital=30000.0, cash=12000.0, candidate={
            "symbol": "LUNA.PL", "stop": 25.0, "atr": 0.5,
            "spread_pln": 0.02, "trigger": 26.40}), CONFIG)
        w = out["entry_window"]
        self.assertEqual(w["max_entry"], 26.5)
        self.assertEqual(w["min_entry"], 26.4)
        self.assertEqual(w["min_entry_set_by"], "trigger")
        self.assertEqual(w["min_entry_from_cost"], 25.4)
        self.assertEqual(w["min_entry_from_atr"], 26.0)

    def test_the_round_trip_cost_can_be_the_binding_floor(self):
        # Arrange / Act — a 0.12 spread puts the cost floor at 42.40, above the noise floor
        out = sizing.size(self.window(spread_pln=0.12), CONFIG)
        w = out["entry_window"]
        self.assertEqual(w["min_entry"], 42.4)
        self.assertEqual(w["min_entry_set_by"], "round-trip cost")
        self.assertEqual(out["verdict"], "sized")

    def test_the_size_is_taken_at_the_ceiling(self):
        # Arrange / Act — R = 200 against a 3.00 distance
        out = sizing.size(self.window(), CONFIG)
        # Assert — sizing off the worst fill in the window is what makes every fill fit inside 1R
        self.assertEqual(out["qty"], 66)
        self.assertEqual(out["binding"], "risk")
        self.assertEqual(out["verdict"], "sized")

    def test_a_floor_above_the_ceiling_leaves_no_window(self):
        # Arrange — a 0.20 spread puts the cost floor at 44.00, above the 43.00 ceiling: no price
        # in the window both pays for itself and keeps the risk inside 1R
        out = sizing.size(self.window(spread_pln=0.20), CONFIG)
        # Assert — named as its own verdict, not reported as a tradeable window backwards
        self.assertEqual(out["verdict"], "no_window")
        self.assertGreater(out["entry_window"]["min_entry"], out["entry_window"]["max_entry"])

    def test_a_floor_without_its_input_is_absent_not_assumed(self):
        # Arrange — no spread quoted in the evening; no trigger on a candidate without one
        no_spread = sizing.size(self.window(spread_pln=None), CONFIG)["entry_window"]
        no_trigger = sizing.size(self.window(trigger=None), CONFIG)["entry_window"]
        # Assert — a missing input drops its candidate out of the max(), it does not zero it
        self.assertIsNone(no_spread["min_entry_from_cost"])
        self.assertIsNone(no_trigger["min_entry_from_trigger"])
        self.assertEqual(no_spread["min_entry"], 42.0)
        self.assertEqual(no_trigger["min_entry"], 42.0)


class TestRefusals(unittest.TestCase):

    def test_an_omitted_aggregate_risk_is_an_error_not_an_empty_book(self):
        # Arrange — the caller forgot to pass the monitor's reading
        p = {k: v for k, v in payload().items() if k != "committed_risk_pln"}
        # Assert — defaulting to 0 would make the hard cap pass unconditionally, and silently
        with self.assertRaises(sizing.PayloadError) as e:
            sizing.size(p, CONFIG)
        self.assertIn("committed_risk_pln", str(e.exception))

    def test_omitted_holdings_are_an_error_not_an_empty_portfolio(self):
        # Arrange — without them the cluster sum is zero and the add-on check sees nothing
        p = {k: v for k, v in payload().items() if k != "holdings"}
        # Assert — an explicitly empty list is a statement; an absent one is a gap
        with self.assertRaises(sizing.PayloadError) as e:
            sizing.size(p, CONFIG)
        self.assertIn("holdings", str(e.exception))

    def test_adding_to_a_held_name_is_refused_while_the_rule_is_open(self):
        # Arrange — KITE is already in the book
        p = payload(holdings=[{"symbol": "KITE.PL", "market_value": 2600.0}])
        # Act
        out = sizing.size(p, CONFIG)
        # Assert — whether the base becomes a weighted average or stays per tranche is undecided, and
        # the two give different committed risk; refuse rather than pick one quietly
        self.assertEqual(out["verdict"], "unresolved_add_on")
        self.assertIsNone(out.get("qty"))

    def test_without_an_atr_there_is_no_entry_window_and_no_setup(self):
        # Arrange — ATR is what places the window; without it there is no distance to size on
        for atr in (None, 0):
            with self.subTest(atr=atr):
                p = payload()
                del p["candidate"]["atr"]
                if atr is not None:
                    p["candidate"]["atr"] = atr
                out = sizing.size(p, CONFIG)
                # Assert — no distance means no size; dividing by it would be a nonsense number
                self.assertEqual(out["verdict"], "invalid_setup")


class TestConfig(unittest.TestCase):
    """Limits live in one project-level file. Nothing falls back to a value baked into code."""

    def write(self, cfg):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d)
        path = os.path.join(d, "risk-config.json")
        with open(path, "w") as f:
            json.dump(cfg, f)
        return path

    def test_reads_the_limits(self):
        self.assertEqual(sizing.load_config(self.write(CONFIG))["cluster_cap_pct"], 40.0)

    def test_a_missing_key_names_itself(self):
        cfg = {k: v for k, v in CONFIG.items() if k != "concentration_cap_pct"}
        with self.assertRaises(sizing.ConfigError) as e:
            sizing.load_config(self.write(cfg))
        self.assertIn("concentration_cap_pct", str(e.exception))

    def test_clusters_are_required_even_when_there_are_none(self):
        # Arrange — no `clusters` key at all
        cfg = {k: v for k, v in CONFIG.items() if k != "clusters"}
        # Assert — an absent mapping is indistinguishable from "no clusters defined", and guessing
        # the second would pass the cluster limit silently. `{}` says it out loud.
        with self.assertRaises(sizing.ConfigError) as e:
            sizing.load_config(self.write(cfg))
        self.assertIn("clusters", str(e.exception))
        self.assertEqual(sizing.load_config(self.write({**CONFIG, "clusters": {}}))["clusters"], {})

    def test_a_missing_file_names_the_path(self):
        with self.assertRaises(sizing.ConfigError) as e:
            sizing.load_config("/nonexistent/risk-config.json")
        self.assertIn("/nonexistent/risk-config.json", str(e.exception))


class TestCli(unittest.TestCase):

    def project(self, with_config=True):
        """A project root with the config where a run started from it looks."""
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d)
        if with_config:
            os.makedirs(os.path.join(d, ".claude"))
            with open(os.path.join(d, ".claude", "risk-config.json"), "w") as f:
                json.dump(CONFIG, f)
        return d

    def run_in(self, cwd, argv):
        before = os.getcwd()
        os.chdir(cwd)
        self.addCleanup(os.chdir, before)
        out = io.StringIO()
        rc = sizing.main(argv, stdin=io.StringIO(json.dumps(payload())), stdout=out)
        return rc, out

    def test_reads_a_payload_from_stdin_and_prints_the_result(self):
        d = self.project()
        rc, out = self.run_in(d, ["--config", os.path.join(d, ".claude", "risk-config.json")])
        self.assertEqual(rc, 0)
        res = json.loads(out.getvalue())
        self.assertEqual(res["qty"], 66)
        self.assertIn("generated", res)

    def test_the_config_is_found_from_the_working_directory(self):
        # Arrange — a skill loaded from a plugin lives outside the project, so the project is
        # wherever the run starts; no environment variable is consulted
        d = self.project()
        elsewhere = self.project(with_config=False)
        # Act — CLAUDE_PROJECT_DIR pointing elsewhere must not move the lookup
        with mock.patch.dict(os.environ, {"CLAUDE_PROJECT_DIR": elsewhere}):
            rc, out = self.run_in(d, [])
        # Assert
        self.assertEqual(rc, 0)
        self.assertEqual(json.loads(out.getvalue())["config"], CONFIG)

    def test_a_working_directory_without_the_config_is_an_error_naming_the_path(self):
        d = self.project(with_config=False)
        with self.assertRaises(sizing.ConfigError) as e:
            self.run_in(d, [])
        self.assertIn(os.path.join(".claude", "risk-config.json"), str(e.exception))


if __name__ == "__main__":
    unittest.main(verbosity=2)
