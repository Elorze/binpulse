"""AlertEngine — threshold + cooldown + breakout state machine."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Optional

import config
from binpulse.models import AlertEvent, Direction, SymbolMetrics


@dataclass(slots=True)
class _AlertState:
    last_alert_time: float  # seconds (monotonic-ish wall clock from caller)
    last_alert_price: float
    last_alert_direction: Direction


class AlertEngine:
    def __init__(
        self,
        thr_1m: float = config.THR_1M,
        thr_3m: float = config.THR_3M,
        vol_5m_abs: float = config.VOL_5M_ABS,
        vol_ratio: float = config.VOL_RATIO,
        cooldown: float = config.COOLDOWN_SECONDS,
        breakout_pct: float = config.BREAKOUT_PCT,
        min_interval: float = config.MIN_INTERVAL_SECONDS,
        direction_mode: str = config.MONITOR_DIRECTION,
    ) -> None:
        self.thr_1m = thr_1m
        self.thr_3m = thr_3m
        self.vol_5m_abs = vol_5m_abs
        self.vol_ratio = vol_ratio
        self.cooldown = cooldown
        self.breakout_pct = breakout_pct
        self.min_interval = min_interval
        self.direction_mode = direction_mode
        self._state: Dict[str, _AlertState] = {}

    def _volume_ok(self, m: SymbolMetrics) -> bool:
        return m.vol_5m > self.vol_5m_abs and m.vol_ratio > self.vol_ratio

    def _base_signal(self, m: SymbolMetrics) -> Optional[Direction]:
        """Return direction if base move thresholds fire (volume checked separately)."""
        up = m.change_1m >= self.thr_1m or m.change_3m >= self.thr_3m
        down = m.change_1m <= -self.thr_1m or m.change_3m <= -self.thr_3m
        if self.direction_mode == "UP_ONLY":
            return "UP" if up else None
        if up:
            return "UP"
        if down:
            return "DOWN"
        return None

    def _breakout(self, m: SymbolMetrics, st: _AlertState) -> bool:
        if st.last_alert_direction == "UP":
            return (m.price - st.last_alert_price) / st.last_alert_price >= self.breakout_pct
        return (st.last_alert_price - m.price) / st.last_alert_price >= self.breakout_pct

    def evaluate(self, m: SymbolMetrics, now: float) -> Optional[AlertEvent]:
        """Evaluate one symbol. `now` is unix seconds (caller supplies)."""
        if not m.ready:
            # Still allow 1m-only style alerts once we have 5m vol at least?
            # Doc requires volume gate; without 10 closed bars ratio is 0 → skip.
            return None
        if not self._volume_ok(m):
            return None

        direction = self._base_signal(m)
        st = self._state.get(m.symbol)

        if st is None:
            if direction is None:
                return None
            return self._emit(m, direction, now, "TRIGGER")

        elapsed = now - st.last_alert_time
        if elapsed < self.min_interval:
            return None

        in_cooldown = elapsed < self.cooldown
        if in_cooldown:
            # Only breakout in same direction can fire
            if self._breakout(m, st):
                # Breakout implies continuing last direction
                return self._emit(m, st.last_alert_direction, now, "BREAKOUT")
            return None

        # Cooldown expired — fresh trigger if base signal present
        if direction is None:
            return None
        return self._emit(m, direction, now, "TRIGGER")

    def _emit(
        self,
        m: SymbolMetrics,
        direction: Direction,
        now: float,
        reason: str,
    ) -> AlertEvent:
        self._state[m.symbol] = _AlertState(
            last_alert_time=now,
            last_alert_price=m.price,
            last_alert_direction=direction,
        )
        return AlertEvent(
            symbol=m.symbol,
            direction=direction,
            price=m.price,
            change_1m=m.change_1m,
            change_3m=m.change_3m,
            vol_5m=m.vol_5m,
            vol_ratio=m.vol_ratio,
            reason=reason,
            ts_ms=int(now * 1000),
            detail=f"1m={m.change_1m:.2%} 3m={m.change_3m:.2%} vol5m={m.vol_5m:.0f} ratio={m.vol_ratio:.2f}",
        )
