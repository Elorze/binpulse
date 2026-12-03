"""aiohttp REST client for public Binance spot market data."""

from __future__ import annotations

from typing import Any, Optional

import aiohttp

import config


class BinanceREST:
    def __init__(
        self,
        base_url: str = config.REST_BASE,
        proxy: Optional[str] = config.PROXY,
        timeout: float = config.REST_TIMEOUT,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.proxy = proxy
        self._timeout = aiohttp.ClientTimeout(total=timeout)
        self._session: Optional[aiohttp.ClientSession] = None

    async def __aenter__(self) -> "BinanceREST":
        await self.open()
        return self

    async def __aexit__(self, *exc: Any) -> None:
        await self.close()

    async def open(self) -> None:
        if self._session is None or self._session.closed:
            self._session = aiohttp.ClientSession(timeout=self._timeout)

    async def close(self) -> None:
        if self._session and not self._session.closed:
            await self._session.close()
        self._session = None

    async def _get(self, path: str, params: Optional[dict[str, Any]] = None) -> Any:
        if self._session is None or self._session.closed:
            await self.open()
        assert self._session is not None
        url = f"{self.base_url}{path}"
        async with self._session.get(url, params=params, proxy=self.proxy) as resp:
            resp.raise_for_status()
            return await resp.json(content_type=None)

    async def ping(self) -> dict:
        return await self._get("/api/v3/ping")

    async def exchange_info(self) -> dict:
        return await self._get("/api/v3/exchangeInfo")

    async def ticker_24hr(self) -> list[dict]:
        data = await self._get("/api/v3/ticker/24hr")
        if not isinstance(data, list):
            raise TypeError("ticker/24hr expected a list")
        return data

    async def klines(self, symbol: str, interval: str = "1m", limit: int = 15) -> list[list]:
        data = await self._get(
            "/api/v3/klines",
            params={"symbol": symbol, "interval": interval, "limit": limit},
        )
        if not isinstance(data, list):
            raise TypeError("klines expected a list")
        return data
