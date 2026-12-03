"""MarketWindow — sliding 1m candle store and change / volume metrics."""

from __future__ import annotations

from collections import deque
from typing import Deque, Dict, Iterable, List, Optional

import config
from binpulse.models import Candle, SymbolMetrics


def parse_rest_kline(row: list, *, treat_last_open: bool = True, is_last: bool = False) -> Candle:
    """Parse a Binance REST kline array into Candle.

    REST always returns the forming candle as the last element; mark it open
    when treat_last_open and is_last.
    """
    closed = not (treat_last_open and is_last)
    return Candle(
        open_time=int(row[0]),
        open=float(row[1]),
        high=float(row[2]),
        low=float(row[3]),
        close=float(row[4]),
        volume=float(row[5]),
        quote_volume=float(row[7]),
        close_time=int(row[6]),
        is_closed=closed,
    )


def parse_ws_kline(k: dict) -> Candle:
    return Candle(
        open_time=int(k["t"]),
        open=float(k["o"]),
        high=float(k["h"]),
        low=float(k["l"]),
        close=float(k["c"]),
        volume=float(k["v"]),
        quote_volume=float(k["q"]),
        close_time=int(k["T"]),
        is_closed=bool(k["x"]),
    )


class SymbolWindow:
    """Per-symbol store: closed deque (max 15) + optional forming candle."""

    def __init__(self, symbol: str, maxlen: int = config.KLINE_WINDOW) -> None:
        self.symbol = symbol
        self.maxlen = maxlen
        self.closed: Deque[Candle] = deque(maxlen=maxlen)
        self.forming: Optional[Candle] = None

    def prefill(self, rows: List[list]) -> None:
        self.closed.clear()
        self.forming = None
        if not rows:
            return
        n = len(rows)
        for i, row in enumerate(rows):
            c = parse_rest_kline(row, treat_last_open=True, is_last=(i == n - 1))
            if c.is_closed:
                self.closed.append(c)
            else:
                self.forming = c

    def on_kline(self, candle: Candle) -> None:
        """Apply WS kline update using exchange open_time / is_closed."""
        if self.forming is not None and candle.open_time < self.forming.open_time:
            return  # stale
        if self.forming is not None and candle.open_time > self.forming.open_time:
            # New minute arrived without explicit close of previous — close old if needed
            if not self.forming.is_closed:
                old = self.forming
                old.is_closed = True
                self.closed.append(old)
            self.forming = candle
        else:
            self.forming = candle

        if candle.is_closed:
            # Ensure we don't double-append the same open_time
            if self.closed and self.closed[-1].open_time == candle.open_time:
                self.closed[-1] = candle
            else:
                self.closed.append(candle)
            self.forming = None

    def metrics(self) -> Optional[SymbolMetrics]:
        if self.forming is not None:
            price = self.forming.close
            open_1m = self.forming.open
        elif self.closed:
            last = self.closed[-1]
            price = last.close
            open_1m = last.open
        else:
            return None

        change_1m = (price - open_1m) / open_1m if open_1m else 0.0

        def change_over(n: int) -> float:
            # Compare current price to the open of the bar that started n minutes ago.
            if self.forming is not None:
                need = n - 1  # forming is the current minute
                if need == 0:
                    anchor_open = self.forming.open
                else:
                    if len(self.closed) < need:
                        return 0.0
                    anchor_open = self.closed[-need].open
            else:
                if len(self.closed) < n:
                    return 0.0
                anchor_open = self.closed[-n].open
            return (price - anchor_open) / anchor_open if anchor_open else 0.0

        change_3m = change_over(3)
        change_5m = change_over(5)
        change_15m = change_over(15)

        # Volume ratio: last 5 CLOSED / previous 5 CLOSED (forming excluded)
        closed_list = list(self.closed)
        ready = len(closed_list) >= 10
        vol_5m = 0.0
        vol_ratio = 0.0
        if len(closed_list) >= 5:
            recent5 = closed_list[-5:]
            vol_5m = sum(c.quote_volume for c in recent5)
        if ready:
            recent5 = closed_list[-5:]
            prev5 = closed_list[-10:-5]
            prev_sum = sum(c.quote_volume for c in prev5)
            recent_sum = sum(c.quote_volume for c in recent5)
            vol_ratio = (recent_sum / prev_sum) if prev_sum > 0 else 0.0

        return SymbolMetrics(
            symbol=self.symbol,
            price=price,
            open_1m=open_1m,
            change_1m=change_1m,
            change_3m=change_3m,
            change_5m=change_5m,
            change_15m=change_15m,
            vol_5m=vol_5m,
            vol_ratio=vol_ratio,
            ready=ready,
        )


class MarketWindow:
    def __init__(self, maxlen: int = config.KLINE_WINDOW) -> None:
        self.maxlen = maxlen
        self._windows: Dict[str, SymbolWindow] = {}

    def ensure(self, symbol: str) -> SymbolWindow:
        w = self._windows.get(symbol)
        if w is None:
            w = SymbolWindow(symbol, maxlen=self.maxlen)
            self._windows[symbol] = w
        return w

    def prefill(self, symbol: str, rows: List[list]) -> None:
        self.ensure(symbol).prefill(rows)

    def on_ws_kline(self, symbol: str, k: dict) -> Optional[SymbolMetrics]:
        w = self.ensure(symbol)
        w.on_kline(parse_ws_kline(k))
        return w.metrics()

    def metrics(self, symbol: str) -> Optional[SymbolMetrics]:
        w = self._windows.get(symbol)
        return w.metrics() if w else None

    def all_metrics(self) -> List[SymbolMetrics]:
        out: List[SymbolMetrics] = []
        for w in self._windows.values():
            m = w.metrics()
            if m is not None:
                out.append(m)
        return out

    def symbols(self) -> Iterable[str]:
        return self._windows.keys()

    def __len__(self) -> int:
        return len(self._windows)
