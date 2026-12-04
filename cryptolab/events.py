"""Ordered, synchronous event delivery. The backtest clock is market time."""

import json
from collections import defaultdict
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Event:
    symbol: str
    bar: int
    ms: int
    kind: str
    trade_id: int | None
    signal_bar: int | None
    detail: dict


class EventEngine:
    def __init__(self):
        self._handlers = defaultdict(list)
        self._last = None

    def subscribe(self, kind, handler):
        self._handlers[kind].append(handler)

    def emit(self, event):
        if self._last is not None and event.ms < self._last:
            raise ValueError(f"{event.symbol} 事件时间倒退")
        self._last = event.ms
        for kind in (event.kind, "*"):
            for handler in self._handlers.get(kind, ()):
                handler(event)


def journal(db, event):
    db.execute(
        "INSERT INTO events VALUES(NULL,?,?,?,?,?,?,?)",
        (
            event.symbol,
            event.bar,
            event.ms,
            event.kind,
            event.trade_id,
            event.signal_bar,
            json.dumps(event.detail, ensure_ascii=False, allow_nan=False),
        ),
    )
