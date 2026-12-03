"""BinPulse Phase1 defaults — aligned with 文档/phase1.md."""

from __future__ import annotations

import os

# --- Endpoints (swap to vision hosts if needed) ---
REST_BASE = os.getenv("BINPULSE_REST_BASE", "https://api.binance.com")
WS_BASE = os.getenv("BINPULSE_WS_BASE", "wss://stream.binance.com:9443/stream")
# Backup (public market-data only):
# REST_BASE = "https://data-api.binance.vision"
# WS_BASE = "wss://data-stream.binance.vision/stream"

# Proxy: honor env (HTTP_PROXY / HTTPS_PROXY / ALL_PROXY). Fallback for local VPN.
PROXY = (
    os.getenv("HTTPS_PROXY")
    or os.getenv("HTTP_PROXY")
    or os.getenv("ALL_PROXY")
    or os.getenv("https_proxy")
    or os.getenv("http_proxy")
    or os.getenv("all_proxy")
    or "http://127.0.0.1:7897"
)

# --- Symbol pool ---
MIN_24H_QUOTE_VOLUME = 1_000_000.0  # USDT
STABLE_BASES = frozenset(
    {
        "USDT",
        "USDC",
        "BUSD",
        "FDUSD",
        "TUSD",
        "DAI",
        "USDE",
        "USDP",
        "TUSD",
        "EUR",
        "AEUR",
        "USD1",
        "BFUSD",
    }
)
LEVERAGED_SUFFIXES = ("UP", "DOWN", "BULL", "BEAR")

# --- Alert thresholds ---
THR_1M = 0.02  # +2.0% vs current-minute open
THR_3M = 0.035  # +3.5% sliding 3m
VOL_5M_ABS = 50_000.0  # > 50k USDT in last 5 closed minutes
VOL_RATIO = 2.0  # last 5 closed / previous 5 closed
MONITOR_DIRECTION = "UP_ONLY"  # UP_ONLY | BOTH

# --- Dedup / breakout state machine ---
COOLDOWN_SECONDS = 300
BREAKOUT_PCT = 0.03
MIN_INTERVAL_SECONDS = 30

# --- Market window / ranking ---
KLINE_WINDOW = 15
RANK_EVERY_SECONDS = 15
RANK_TOP_N = 5

# --- Networking ---
WS_STREAMS_PER_CONN = 200
PREFILL_CONCURRENCY = 8
REST_TIMEOUT = 20
WS_OPEN_TIMEOUT = 20
WS_RECONNECT_BASE = 1.0
WS_RECONNECT_MAX = 60.0
