import json
import sqlite3
import unittest
from contextlib import closing
from functools import partial
from pathlib import Path
from tempfile import TemporaryDirectory

import pandas as pd

from cryptolab.data import FIELDS, candles, load
from cryptolab.engine import SCHEMA, Costs, replay, valid
from cryptolab.events import EventEngine, journal
from cryptolab.runner import run
from cryptolab.server import query
from cryptolab.strategy import Decision

ROOT = Path(__file__).resolve().parents[1]
FREE = Costs(0, 0, 0, 0, 0)


class Scheduled:
    def __init__(self, targets):
        self.targets = targets
        self.observed = []

    def on_bar(self, ctx):
        self.observed.append(ctx)
        return Decision(
            self.targets[ctx.index], f"scheduled {ctx.index}", {"i": ctx.index}
        )


def bars(n):
    frame = pd.DataFrame(index=pd.RangeIndex(0, n * 300, 300, name="t"))
    for leg in ("spot", "perp"):
        for k in FIELDS:
            frame[leg + "_" + k] = 1.0 if k == "volume" else 100.0
    frame["settled_ms"] = pd.Series(pd.NA, index=frame.index, dtype="Int64")
    frame["rate"] = float("nan")
    frame["mark"] = float("nan")
    return frame


class ReplayTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.db.row_factory = sqlite3.Row
        self.addCleanup(self.db.close)
        self.db.executescript(SCHEMA)
        self.events = []
        self.bus = EventEngine()
        self.bus.subscribe("*", self.events.append)
        self.bus.subscribe("*", partial(journal, self.db))

    def test_same_boundary_funding_and_two_legs(self):
        f = bars(4)
        f.loc[300, ["settled_ms", "rate", "mark"]] = [300000, 0.01, 100]
        f.loc[600, ["settled_ms", "rate", "mark"]] = [600000, 0.02, 100]
        f.loc[600, ["spot_open", "spot_close", "spot_high"]] = 104.0
        f.loc[600, ["perp_open", "perp_close", "perp_high"]] = 101.0
        strategy = Scheduled([1, 0, 0, 0])
        replay(self.db, {"A": f}, {"A": strategy}, 1000, 1, FREE, self.bus)
        tr = self.db.execute("select * from trades").fetchone()
        self.assertEqual(
            (tr["entry_signal"], tr["entry"], tr["exit_signal"], tr["exit"]),
            (0, 300000, 300, 600000),
        )
        self.assertEqual(
            (tr["quantity"], tr["price"], tr["funding"], tr["net"]), (5, 15, 10, 25)
        )
        self.assertEqual(
            [c.last_funding_rate for c in strategy.observed], [None, 0.01, 0.02, 0.02]
        )
        fills = [e for e in self.events if e.kind == "open"][0].detail["legs"]
        self.assertEqual([x["side"] for x in fills], ["buy", "sell"])

    def test_delayed_settlements_and_global_clock(self):
        a, b = bars(3), bars(3)
        for f, ms in [(a, 300005), (b, 300001)]:
            f.loc[300, ["settled_ms", "rate", "mark"]] = [ms, 0.01, 100]
        replay(
            self.db,
            {"A": a, "B": b},
            {s: Scheduled([1, 1, 1]) for s in "AB"},
            2000,
            1,
            FREE,
            self.bus,
        )
        events = [e for e in self.events if e.kind == "funding"]
        self.assertEqual(
            [(e.symbol, e.detail["amount"]) for e in events], [("B", 5), ("A", 5)]
        )
        self.assertEqual([e.ms for e in self.events], sorted(e.ms for e in self.events))
        self.assertEqual(
            self.db.execute(
                "select count(*) from trades where exit_reason like '样本%'"
            ).fetchone()[0],
            2,
        )

    def test_reversal_financing_fees_and_terminal_order(self):
        f = bars(4)
        costs = Costs(10, 5, 1, 2, 0.2)
        replay(
            self.db,
            {"A": f},
            {"A": Scheduled([-1, 1, 1, -1])},
            2000,
            0.75,
            costs,
            self.bus,
        )
        trades = self.db.execute("select * from trades order by id").fetchall()
        self.assertEqual([r["side"] for r in trades], [-1, 1])
        self.assertGreater(trades[0]["borrow"], 0)
        self.assertEqual(trades[1]["borrow"], 0)
        self.assertEqual(
            [e.kind for e in self.events if e.ms == 600000], ["signal", "close", "open"]
        )
        self.assertTrue(any(e.kind == "expired" for e in self.events))
        for tr in trades:
            self.assertAlmostEqual(
                tr["net"],
                tr["price"]
                + tr["funding"]
                - tr["fees"]
                - tr["slippage"]
                - tr["borrow"],
            )
            self.assertGreater(tr["fees"], 0)
            self.assertGreater(tr["slippage"], 0)
        final = self.db.execute(
            "select equity from bars order by t desc limit 1"
        ).fetchone()[0]
        self.assertAlmostEqual(final - 2000, sum(t["net"] for t in trades))

    def test_plugin_contract(self):
        for invalid in [
            Decision(True, "ok"),
            Decision(1, " "),
            Decision(1, "ok", {"bad": float("nan")}),
        ]:
            with self.assertRaises(ValueError):
                valid(invalid)


class WorkflowTests(unittest.TestCase):
    def test_timestamp_units_and_gaps(self):
        rows = [
            [1735689600000, 1, 2, 1, 2, 3, 1735689899999],
            [1735689900000000, 1, 2, 1, 2, 4, 1735690199999999],
        ]
        result = candles(pd.DataFrame(rows), "spot")
        self.assertEqual(list(result.index), [1735689600, 1735689900])
        with self.assertRaisesRegex(ValueError, "行情不完整"):
            load(ROOT / "examples/market", "BTCUSDT", "2024-12-02", "2024-12-04")

    def test_offline_run_report_and_replay(self):
        with TemporaryDirectory() as d:
            dest = Path(d) / "result"
            s = run(ROOT / "configs/demo.json", dest)
            self.assertEqual((s["bars"], s["portfolio"]["trades"]), (2304, 16))
            self.assertEqual(len(s["monthly"]), 1)
            html = (dest / "report.html").read_text()
            self.assertIn("data:image/png;base64,", html)
            self.assertIn('download="trades.csv"', html)
            with closing(sqlite3.connect(dest / "audit.sqlite")) as db:
                db.row_factory = sqlite3.Row
                lo, hi = s["start"], s["end"]
                window = {"symbol": "BTCUSDT", "from": lo, "to": hi}
                spot = query(db, "/api/window", {**window, "leg": "spot"}, s)
                perp = query(db, "/api/window", {**window, "leg": "perp"}, s)
                self.assertLessEqual(len(spot["bars"]), 550)
                self.assertTrue(
                    next(m for m in spot["markers"] if m["kind"] == "open")["buy"]
                )
                self.assertFalse(
                    next(m for m in perp["markers"] if m["kind"] == "open")["buy"]
                )
                first = query(db, "/api/trades", {}, s)["trades"][0]
                detail = query(db, "/api/trade", {"id": first["id"]}, s)
                self.assertEqual(len(detail["events"][0]["detail"]["legs"]), 2)
                reason = query(db, "/api/bar", {"t": first["entry_signal"]}, s)
                self.assertIn(first["id"], reason["trades"])
                self.assertEqual(reason["bar"]["reason"], first["entry_reason"])
            self.assertEqual(
                len(json.loads((dest / "manifest.json").read_text())["input_sha256"]), 4
            )
            with self.assertRaises(FileExistsError):
                run(ROOT / "configs/demo.json", dest)
