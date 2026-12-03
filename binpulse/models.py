"""Shared data objects."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, Optional


@dataclass(slots=True)
class Candle:
    open_time: int  # ms, exchange
    open: float
    high: float
    low: float
    close: float
    volume: float
    quote_volume: float
    close_time: int
    is_closed: bool = True


@dataclass(slots=True)
class SymbolMetrics:
    symbol: str
    price: float
    open_1m: float
    change_1m: float
    change_3m: float
    change_5m: float
    change_15m: float
    vol_5m: float
    vol_ratio: float
    ready: bool  # enough closed bars for ratio / multi-window


Direction = Literal["UP", "DOWN"]


@dataclass(slots=True)
class AlertEvent:
    symbol: str
    direction: Direction
    price: float
    change_1m: float
    change_3m: float
    vol_5m: float
    vol_ratio: float
    reason: str  # "TRIGGER" | "BREAKOUT"
    ts_ms: int
    detail: Optional[str] = None
