"""The complete interface implemented by a strategy plug-in."""

from dataclasses import dataclass, field
from typing import Protocol


@dataclass(frozen=True, slots=True)
class Candle:
    open: float
    high: float
    low: float
    close: float
    volume: float


@dataclass(frozen=True, slots=True)
class Context:
    symbol: str
    close_time: int  # UTC epoch seconds. Both candles have now closed.
    index: int
    spot: Candle
    perp: Candle
    position: int  # +1 long spot / short perpetual, -1 is the opposite
    equity: float
    last_funding_rate: float | None


@dataclass(frozen=True, slots=True)
class Decision:
    target: int
    reason: str
    indicators: dict[str, float | int | str | bool] = field(default_factory=dict)


class Strategy(Protocol):
    def on_bar(self, context: Context) -> Decision: ...
