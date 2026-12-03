"""BinPulse Phase1 — live Binance USDT spot momentum monitor."""

from __future__ import annotations

import asyncio
import logging
import time
from typing import List

import config
from binpulse.alert_engine import AlertEngine
from binpulse.binance_rest import BinanceREST
from binpulse.binance_ws import BinanceWS
from binpulse.market_window import MarketWindow
from binpulse.notifier import ConsoleNotifier
from binpulse.symbol_filter import SymbolFilter

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("binpulse")


async def prefill_windows(rest: BinanceREST, market: MarketWindow, symbols: List[str]) -> None:
    sem = asyncio.Semaphore(config.PREFILL_CONCURRENCY)
    done = 0
    total = len(symbols)

    async def one(sym: str) -> None:
        nonlocal done
        async with sem:
            for attempt in range(3):
                try:
                    rows = await rest.klines(sym, interval="1m", limit=config.KLINE_WINDOW)
                    market.prefill(sym, rows)
                    break
                except Exception as exc:
                    if attempt == 2:
                        logger.warning("prefill %s failed: %s", sym, exc)
                    else:
                        await asyncio.sleep(0.5 * (attempt + 1))
            done += 1
            if done % 50 == 0 or done == total:
                logger.info("prefill %d/%d", done, total)

    await asyncio.gather(*(one(s) for s in symbols))


async def ranking_loop(market: MarketWindow, notifier: ConsoleNotifier, stop: asyncio.Event) -> None:
    while not stop.is_set():
        try:
            await asyncio.wait_for(stop.wait(), timeout=config.RANK_EVERY_SECONDS)
            break
        except asyncio.TimeoutError:
            metrics = market.all_metrics()
            top_1m = notifier.rank(metrics, "change_1m", config.RANK_TOP_N)
            top_5m = notifier.rank(metrics, "change_5m", config.RANK_TOP_N)
            notifier.on_ranking(top_1m, top_5m)


async def run() -> None:
    filter_ = SymbolFilter()
    market = MarketWindow()
    engine = AlertEngine()
    notifier = ConsoleNotifier()
    stop = asyncio.Event()

    async with BinanceREST() as rest:
        logger.info("ping exchange…")
        await rest.ping()
        info = await rest.exchange_info()
        tickers = await rest.ticker_24hr()
        symbols = filter_.select(info, tickers)
        logger.info("selected %d USDT symbols (min 24h quote %.0f)", len(symbols), config.MIN_24H_QUOTE_VOLUME)
        if not symbols:
            raise RuntimeError("no symbols selected")

        logger.info("prefilling %d x %d 1m klines…", len(symbols), config.KLINE_WINDOW)
        await prefill_windows(rest, market, symbols)

    def on_kline(symbol: str, k: dict) -> None:
        m = market.on_ws_kline(symbol, k)
        if m is None:
            return
        event = engine.evaluate(m, time.time())
        if event is not None:
            notifier.on_alert(event)

    ws = BinanceWS(symbols, on_kline=on_kline)
    await ws.start()
    logger.info(
        "monitoring %d symbols on WS (%d streams/conn); ranking every %ss",
        len(symbols),
        config.WS_STREAMS_PER_CONN,
        config.RANK_EVERY_SECONDS,
    )
    rank_task = asyncio.create_task(ranking_loop(market, notifier, stop))
    try:
        await stop.wait()  # run forever until cancelled
    except asyncio.CancelledError:
        pass
    finally:
        stop.set()
        rank_task.cancel()
        await ws.stop()
        try:
            await rank_task
        except asyncio.CancelledError:
            pass


def main() -> None:
    try:
        asyncio.run(run())
    except KeyboardInterrupt:
        print("\nstopped.", flush=True)


if __name__ == "__main__":
    main()
