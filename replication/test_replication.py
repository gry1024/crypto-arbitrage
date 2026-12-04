"""Deterministic event-order and accounting checks, plus the published sample boundaries."""

import unittest

import numpy as np
import pandas as pd
from engine import FEES, GRID, bounds, events, run
from market_data import INPUT, RESULT
from theory import verify


class LedgerTests(unittest.TestCase):
    def replay(
        self,
        signals,
        funding,
        fees=(0.0, 0.0),
        long_only=False,
        exit_band=0.0,
        band=False,
    ):
        n = len(signals)
        data = np.column_stack(
            (
                np.full(n, 100.0),
                np.full(n, 100.0),
                signals,
                funding,
                np.zeros(n),
                np.zeros(n),
            )
        )
        return events(
            data,
            np.ones(n),
            -np.ones(n),
            np.full(n, exit_band),
            *fees,
            long_only,
            False,
            band,
        )

    def test_only_existing_position_earns_funding(self):
        x = self.replay([2, 0, 0], [1, 2, 4])
        np.testing.assert_array_equal(x[:, 4], [1, 0, 0])
        np.testing.assert_allclose(x[:, 1], [0, 0.01, 0])

    def test_reversal_pays_both_legs_twice(self):
        x = self.replay([2, -2, -2], [0, 0, 0], fees=(0.001, 0.001))
        np.testing.assert_array_equal(x[:, 4], [1, -1, 0])
        self.assertLess(x[1, 2], 1.99 * x[0, 2])
        self.assertTrue((x[:, 2] < 0).all())
        self.assertEqual(x[:, 6].sum(), 2)

    def test_gap_and_short_restriction(self):
        x = self.replay([2, np.nan, -2, -2], [0, 0, 0, 0], long_only=True)
        np.testing.assert_array_equal(x[:, 4], [1, 1, 0, 0])

    def test_positive_exit_band(self):
        x = self.replay([2, -0.8, 0.2, 0], [0] * 4, exit_band=0.5, band=True)
        np.testing.assert_array_equal(x[:, 4], [1, 1, 0, 0])

    def test_theory_and_fee_bounds(self):
        verify()
        self.assertEqual(len(GRID), 210)
        np.testing.assert_array_equal(
            np.round(np.array(bounds(FEES["high"])) * 100, 1), [-179.5, 179.2]
        )

    def test_net_equals_components_and_training_uses_past(self):
        p = pd.read_parquet(RESULT / "high_fee_ledger.parquet")
        np.testing.assert_allclose(
            p.net, p[["price", "funding", "fees", "carry"]].sum(axis=1), atol=1e-13
        )
        s = pd.read_csv(
            RESULT / "monthly_thresholds.csv",
            parse_dates=["train_start", "train_end", "month"],
        )
        self.assertTrue((s.train_end < s.month).all())
        self.assertTrue((s.train_start == s.month - pd.DateOffset(months=6)).all())
        self.assertTrue((s.exit < s.entry).all())
        for _, l in p.groupby(["asset", "rule"]):
            self.assertEqual(l.position.iloc[-1], 0)
            self.assertTrue(l.index.is_unique and l.index.is_monotonic_increasing)

    def test_new_month_cannot_change_its_own_threshold(self):
        # Replay the same six-month history with two mutually incompatible August paths.
        idx = pd.date_range("2020-01-08", "2020-08-03", freq="h", tz="UTC")
        n = len(idx)
        wave = np.sin(np.arange(n) / 10)
        data = pd.DataFrame(
            {
                "spot": 100.0,
                "perp": 100.0 + wave,
                "signal": 2 * wave,
                "funding": 0.0,
                "borrow": 0.01,
                "supply": 0.01,
            },
            index=idx,
        )
        _, first = run(data, FEES["high"], rolling=True)
        data.loc["2020-08-01":, "perp"] += 20
        data.loc["2020-08-01":, "signal"] *= -2
        _, second = run(data, FEES["high"], rolling=True)
        self.assertEqual(len(first), 1)
        self.assertEqual(first, second)

    def test_paper_coverage_and_denominators(self):
        sample = pd.read_csv(RESULT / "sample.csv")
        np.testing.assert_array_equal(sample.hours, sample.paper)
        self.assertTrue((sample.observed < sample.hours).all())
        pd.testing.assert_index_equal(
            pd.read_parquet(INPUT / "BTC.parquet").index,
            pd.read_parquet(INPUT / "ETH.parquet").index,
        )
        c = pd.read_csv(RESULT / "paper_comparison.csv")
        self.assertEqual(set(c.table), set(range(2, 15)))
        self.assertEqual(len(c[c.table == 5]), 105)


if __name__ == "__main__":
    unittest.main()
