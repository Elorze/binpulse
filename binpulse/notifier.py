"""Notifier — console output for alerts and rankings."""

from __future__ import annotations

from datetime import datetime
from typing import Iterable, List, Protocol

from binpulse.models import AlertEvent, SymbolMetrics


class Notifier(Protocol):
    def on_alert(self, event: AlertEvent) -> None: ...

    def on_ranking(self, top_1m: List[SymbolMetrics], top_5m: List[SymbolMetrics]) -> None: ...


class ConsoleNotifier:
    def on_alert(self, event: AlertEvent) -> None:
        ts = datetime.now().strftime("%H:%M:%S")
        print(
            f"[{ts}] ALERT {event.reason} {event.direction} {event.symbol} "
            f"px={event.price:.8g} {event.detail or ''}",
            flush=True,
        )

    def on_ranking(self, top_1m: List[SymbolMetrics], top_5m: List[SymbolMetrics]) -> None:
        ts = datetime.now().strftime("%H:%M:%S")
        print(f"\n[{ts}] === Top {len(top_1m)} by 1m / 5m ===", flush=True)
        print("  1m:", _fmt_rank(top_1m, "change_1m"), flush=True)
        print("  5m:", _fmt_rank(top_5m, "change_5m"), flush=True)

    @staticmethod
    def rank(metrics: Iterable[SymbolMetrics], key: str, n: int = 5) -> List[SymbolMetrics]:
        items = list(metrics)
        items.sort(key=lambda m: getattr(m, key), reverse=True)
        return items[:n]


def _fmt_rank(rows: List[SymbolMetrics], attr: str) -> str:
    if not rows:
        return "(empty)"
    parts = []
    for m in rows:
        pct = getattr(m, attr) * 100
        parts.append(f"{m.symbol} {pct:+.2f}%")
    return " | ".join(parts)
