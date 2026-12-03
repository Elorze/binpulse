"""SymbolFilter — select liquid USDT spot pairs suitable for monitoring."""

from __future__ import annotations

from typing import Iterable

import config


class SymbolFilter:
    def __init__(
        self,
        min_24h_quote: float = config.MIN_24H_QUOTE_VOLUME,
        stable_bases: frozenset[str] = config.STABLE_BASES,
        leveraged_suffixes: tuple[str, ...] = config.LEVERAGED_SUFFIXES,
    ) -> None:
        self.min_24h_quote = min_24h_quote
        self.stable_bases = stable_bases
        self.leveraged_suffixes = leveraged_suffixes

    def is_leveraged(self, base: str) -> bool:
        upper = base.upper()
        for suf in self.leveraged_suffixes:
            if upper.endswith(suf) and len(upper) > len(suf):
                # e.g. BTCUP, ETHDOWN — avoid matching short tickers accidentally
                stem = upper[: -len(suf)]
                if stem and stem.isalnum():
                    return True
        return False

    def is_excluded_base(self, base: str) -> bool:
        return base.upper() in self.stable_bases or self.is_leveraged(base)

    def trading_usdt_symbols(self, exchange_info: dict) -> list[str]:
        out: list[str] = []
        for s in exchange_info.get("symbols", []):
            if s.get("status") != "TRADING":
                continue
            if s.get("quoteAsset") != "USDT":
                continue
            if not s.get("isSpotTradingAllowed", True):
                continue
            base = s.get("baseAsset", "")
            if self.is_excluded_base(base):
                continue
            symbol = s.get("symbol")
            if symbol:
                out.append(symbol)
        return out

    def apply_volume_filter(
        self,
        symbols: Iterable[str],
        tickers: list[dict],
    ) -> list[str]:
        wanted = set(symbols)
        volumes: dict[str, float] = {}
        for t in tickers:
            sym = t.get("symbol")
            if sym not in wanted:
                continue
            try:
                volumes[sym] = float(t.get("quoteVolume", 0))
            except (TypeError, ValueError):
                continue
        selected = [
            sym
            for sym in symbols
            if volumes.get(sym, 0.0) >= self.min_24h_quote
        ]
        selected.sort(key=lambda s: volumes.get(s, 0.0), reverse=True)
        return selected

    def select(self, exchange_info: dict, tickers: list[dict]) -> list[str]:
        candidates = self.trading_usdt_symbols(exchange_info)
        return self.apply_volume_filter(candidates, tickers)
