"""Deterministic two-leg execution and accounting. Each symbol owns one capital sleeve."""

import json
import math
from dataclasses import dataclass

import pandas as pd

from .data import FIELDS, STEP
from .events import Event
from .strategy import Candle, Context, Decision

SCHEMA = """
CREATE TABLE bars(symbol TEXT,t INTEGER,so REAL,sh REAL,sl REAL,sc REAL,sv REAL,
 po REAL,ph REAL,pl REAL,pc REAL,pv REAL,target INTEGER,reason TEXT,indicators TEXT,
 position INTEGER,equity REAL,trade_id INTEGER,PRIMARY KEY(symbol,t)) WITHOUT ROWID;
CREATE TABLE events(id INTEGER PRIMARY KEY,symbol TEXT,bar INTEGER,ms INTEGER,kind TEXT,
 trade_id INTEGER,signal_bar INTEGER,detail TEXT);
CREATE INDEX events_bar ON events(symbol,bar);
CREATE INDEX events_trade ON events(trade_id);
CREATE TABLE trades(id INTEGER PRIMARY KEY,symbol TEXT,side INTEGER,quantity REAL,
 entry INTEGER,exit INTEGER,entry_signal INTEGER,exit_signal INTEGER,entry_reason TEXT,
 exit_reason TEXT,price REAL,funding REAL,fees REAL,slippage REAL,borrow REAL,net REAL,
 return_pct REAL,hold_minutes REAL);
CREATE INDEX trades_entry_signal ON trades(symbol,entry_signal);
CREATE INDEX trades_exit_signal ON trades(symbol,exit_signal);
"""


@dataclass(frozen=True)
class Costs:
    spot_fee_bp: float
    perp_fee_bp: float
    half_spread_bp: float
    slippage_bp: float
    short_borrow_apr: float

    def __post_init__(self):
        if any(not math.isfinite(v) or v < 0 for v in vars(self).values()):
            raise ValueError("成本参数必须为有限非负数")
        if self.half_spread_bp + self.slippage_bp >= 10000:
            raise ValueError("执行成本超出价格范围")


def valid(decision):
    if (
        not isinstance(decision, Decision)
        or type(decision.target) is not int
        or decision.target not in (-1, 0, 1)
    ):
        raise ValueError("on_bar 必须返回 Decision，target 取 -1、0、1")
    if not isinstance(decision.reason, str) or not decision.reason.strip():
        raise ValueError("每次决策均需给出 reason")
    if not isinstance(decision.indicators, dict) or any(
        not isinstance(k, str) or type(v) not in (int, float, str, bool)
        for k, v in decision.indicators.items()
    ):
        raise ValueError("indicators 需要字符串键及标量值")
    return json.dumps(decision.indicators, ensure_ascii=False, allow_nan=False)


class Account:
    def __init__(self, db, symbol, capital, fraction, costs, events):
        self.events = events
        self.db, self.symbol, self.cash = db, symbol, capital
        self.costs, self.fraction = costs, fraction
        self.side = 0
        self.trade = None

    def event(self, bar, ms, kind, trade, signal, detail):
        self.events.emit(Event(self.symbol, bar, ms, kind, trade, signal, detail))

    def equity(self, s, p):
        if self.trade is None:
            return self.cash
        tr = self.trade
        return self.cash + tr["qty"] * ((s - tr["s"]) - (p - tr["p"]))

    def fill(self, t, ms, s, p, target, reason, signal):
        entering = self.side == 0
        if entering:
            base = self.cash
            if base <= 0:
                raise ValueError(f"{self.symbol} 开仓前权益耗尽")
            q = target * self.fraction * base / (s + p)
            tr = dict(
                qty=q,
                s=s,
                p=p,
                entry=ms,
                signal=signal,
                reason=reason,
                base=base,
                funding=0.0,
                fees=0.0,
                slip=0.0,
                borrow=0.0,
            )
            tr["id"] = self.db.execute(
                "INSERT INTO trades(symbol,side) VALUES(?,?)", (self.symbol, target)
            ).lastrowid
            self.trade = tr
        else:
            tr = self.trade
            q = -tr["qty"]
        impact = (self.costs.half_spread_bp + self.costs.slippage_bp) / 10000
        details = []
        for leg, qty, ref, bp in (
            ("spot", q, s, self.costs.spot_fee_bp),
            ("perp", -q, p, self.costs.perp_fee_bp),
        ):
            price = ref * (1 + math.copysign(impact, qty))
            fee = abs(qty) * price * bp / 10000
            slip = qty * (price - ref)
            tr["fees"] += fee
            tr["slip"] += slip
            self.cash -= fee + slip
            details.append(
                dict(
                    leg=leg,
                    side="buy" if qty > 0 else "sell",
                    quantity=abs(qty),
                    price=price,
                    reference=ref,
                    fee=fee,
                    impact=slip,
                )
            )
        self.event(
            t,
            ms,
            "open" if entering else "close",
            tr["id"],
            signal,
            dict(reason=reason, legs=details),
        )
        if not entering:
            price = tr["qty"] * ((s - tr["s"]) - (p - tr["p"]))
            self.cash += price
            net = price + tr["funding"] - tr["fees"] - tr["slip"] - tr["borrow"]
            self.db.execute(
                """UPDATE trades SET quantity=?,entry=?,exit=?,entry_signal=?,exit_signal=?,
                entry_reason=?,exit_reason=?,price=?,funding=?,fees=?,slippage=?,borrow=?,net=?,return_pct=?,
                hold_minutes=? WHERE id=?""",
                (
                    abs(q),
                    tr["entry"],
                    ms,
                    tr["signal"],
                    signal,
                    tr["reason"],
                    reason,
                    price,
                    tr["funding"],
                    tr["fees"],
                    tr["slip"],
                    tr["borrow"],
                    net,
                    100 * net / tr["base"],
                    (ms - tr["entry"]) / 60000,
                    tr["id"],
                ),
            )
            self.trade = None
        self.side = target

    def fund(self, t, ms, rate, mark):
        tr = self.trade
        amount = tr["qty"] * rate * mark if tr else 0.0
        if tr:
            tr["funding"] += amount
        self.cash += amount
        self.event(
            t,
            ms,
            "funding",
            tr["id"] if tr else None,
            None,
            dict(rate=rate, mark=mark, amount=amount, mark_source="5m_mark_open"),
        )


class InstrumentReplay:
    """One strategy instance, one pair of legs and one pending target per symbol."""

    def __init__(self, db, symbol, strategy, capital, fraction, costs, events):
        self.account = Account(db, symbol, capital, fraction, costs, events)
        self.strategy = strategy
        self.pending = None
        self.last_rate = None

    def on_open(self, t, spot, perp):
        if self.pending is None:
            return
        signal, decision = self.pending
        account = self.account
        if account.side:
            account.fill(t, t * 1000, spot, perp, 0, decision.reason, signal)
        if decision.target:
            account.fill(
                t, t * 1000, spot, perp, decision.target, decision.reason, signal
            )
        self.pending = None

    def on_funding(self, t, ms, rate, mark):
        self.account.fund(t, ms, rate, mark)
        self.last_rate = rate

    def on_close(self, t, i, row, last):
        account = self.account
        spot, perp = Candle(*row[:5]), Candle(*row[5:10])
        if account.side < 0:
            cost = (
                abs(account.trade["qty"])
                * spot.open
                * account.costs.short_borrow_apr
                * STEP
                / (365 * 86400)
            )
            account.trade["borrow"] += cost
            account.cash -= cost
        equity = account.equity(spot.close, perp.close)
        if not math.isfinite(equity) or equity <= 0:
            raise ValueError(f"{account.symbol} 权益耗尽 @ {t}")
        ctx = Context(
            account.symbol,
            t + STEP,
            i,
            spot,
            perp,
            account.side,
            equity,
            self.last_rate,
        )
        decision = self.strategy.on_bar(ctx)
        indicators = valid(decision)
        trade_id = account.trade["id"] if account.trade else None
        if decision.target != account.side:
            account.event(
                t,
                (t + STEP) * 1000,
                "expired" if last else "signal",
                trade_id,
                t,
                dict(reason=decision.reason, target=decision.target),
            )
            if not last:
                self.pending = (t, decision)
        if last and account.side:
            account.fill(
                t,
                (t + STEP) * 1000,
                spot.close,
                perp.close,
                0,
                "样本期结束，两腿按最后收盘价强制平仓",
                None,
            )
            equity = account.cash
            if equity <= 0:
                raise ValueError(f"{account.symbol} 期末权益耗尽")
        return (
            account.symbol,
            t,
            *row[:10],
            decision.target,
            decision.reason,
            indicators,
            ctx.position,
            equity,
            trade_id,
        )


def replay(db, frames, strategies, capital, fraction, costs, events):
    """Advance all symbols on the same market clock, in configuration order on ties."""
    clock = next(iter(frames.values())).index
    columns = [f"{leg}_{field}" for leg in ("spot", "perp") for field in FIELDS] + [
        "settled_ms",
        "rate",
        "mark",
    ]
    streams = {}
    instruments = {}
    for symbol, frame in frames.items():
        if not frame.index.equals(clock):
            raise ValueError("币对时钟不一致")
        streams[symbol] = frame[columns].itertuples(index=False, name=None)
        instruments[symbol] = InstrumentReplay(
            db,
            symbol,
            strategies[symbol],
            capital / len(frames),
            fraction,
            costs,
            events,
        )
    for symbol, instrument in instruments.items():
        instrument.account.event(
            int(clock[0]),
            int(clock[0]) * 1000,
            "start",
            None,
            None,
            dict(reason="样本开始，策略以空仓启动"),
        )
    audit = []
    for i, t in enumerate(clock):
        rows = {symbol: next(stream) for symbol, stream in streams.items()}
        intrabar = []
        for symbol, row in rows.items():
            ms, rate, mark = row[10:]
            if pd.isna(ms):
                continue
            if not (
                t * 1000 <= ms < (t + STEP) * 1000
                and math.isfinite(rate)
                and math.isfinite(mark)
                and mark > 0
            ):
                raise ValueError(f"{symbol} 资金费记录异常 @ {t}")
            if ms == t * 1000:
                instruments[symbol].on_funding(t, int(ms), rate, mark)
            else:
                intrabar.append((int(ms), symbol, rate, mark))
        for symbol, row in rows.items():
            instruments[symbol].on_open(t, row[0], row[5])
        for ms, symbol, rate, mark in sorted(intrabar, key=lambda event: event[0]):
            instruments[symbol].on_funding(t, ms, rate, mark)
        last = i == len(clock) - 1
        for symbol, row in rows.items():
            audit.append(instruments[symbol].on_close(t, i, row, last))
        if len(audit) >= 1000 or last:
            db.executemany("INSERT INTO bars VALUES(" + ",".join("?" * 18) + ")", audit)
            audit.clear()
