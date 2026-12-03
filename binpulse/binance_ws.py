"""Native Binance combined kline stream with reconnect."""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Awaitable, Callable, List, Optional, Sequence, Union

from websockets.asyncio.client import connect

import config

logger = logging.getLogger(__name__)

KlineHandler = Callable[[str, dict], Union[Awaitable[None], None]]


def chunk_streams(symbols: Sequence[str], size: int = config.WS_STREAMS_PER_CONN) -> List[List[str]]:
    streams = [f"{s.lower()}@kline_1m" for s in symbols]
    return [streams[i : i + size] for i in range(0, len(streams), size)]


def combined_url(base: str, streams: Sequence[str]) -> str:
    # base like wss://stream.binance.com:9443/stream
    joined = "/".join(streams)
    sep = "&" if "?" in base else "?"
    # Official combined: /stream?streams=a/b/c
    if base.rstrip("/").endswith("/stream"):
        return f"{base.rstrip('/')}?streams={joined}"
    return f"{base.rstrip('/')}/stream?streams={joined}"


class BinanceWS:
    def __init__(
        self,
        symbols: Sequence[str],
        on_kline: KlineHandler,
        ws_base: str = config.WS_BASE,
        proxy: Optional[str] = config.PROXY,
        streams_per_conn: int = config.WS_STREAMS_PER_CONN,
    ) -> None:
        self.symbols = list(symbols)
        self.on_kline = on_kline
        self.ws_base = ws_base
        self.proxy = proxy
        self.streams_per_conn = streams_per_conn
        self._tasks: List[asyncio.Task] = []
        self._stop = asyncio.Event()
        self.messages_received = 0

    async def start(self) -> None:
        self._stop.clear()
        groups = chunk_streams(self.symbols, self.streams_per_conn)
        for i, group in enumerate(groups):
            self._tasks.append(asyncio.create_task(self._run_group(i, group), name=f"ws-{i}"))

    async def stop(self) -> None:
        self._stop.set()
        for t in self._tasks:
            t.cancel()
        if self._tasks:
            await asyncio.gather(*self._tasks, return_exceptions=True)
        self._tasks.clear()

    async def _run_group(self, idx: int, streams: Sequence[str]) -> None:
        delay = config.WS_RECONNECT_BASE
        url = combined_url(self.ws_base, streams)
        while not self._stop.is_set():
            try:
                logger.info("WS[%s] connecting (%d streams)", idx, len(streams))
                async with connect(
                    url,
                    proxy=self.proxy,
                    open_timeout=config.WS_OPEN_TIMEOUT,
                    ping_interval=20,
                    ping_timeout=20,
                    max_queue=1024,
                ) as ws:
                    delay = config.WS_RECONNECT_BASE
                    logger.info("WS[%s] connected", idx)
                    async for raw in ws:
                        if self._stop.is_set():
                            break
                        await self._handle_message(raw)
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                if self._stop.is_set():
                    break
                logger.warning("WS[%s] disconnected: %s; retry in %.1fs", idx, exc, delay)
                try:
                    await asyncio.wait_for(self._stop.wait(), timeout=delay)
                    break
                except asyncio.TimeoutError:
                    delay = min(delay * 2, config.WS_RECONNECT_MAX)

    async def _handle_message(self, raw: str | bytes) -> None:
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            return
        payload = data.get("data", data)
        if payload.get("e") != "kline":
            return
        symbol = payload.get("s") or ""
        k = payload.get("k")
        if not symbol or not k:
            return
        self.messages_received += 1
        result = self.on_kline(symbol, k)
        if asyncio.iscoroutine(result):
            await result
