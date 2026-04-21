"""Historical OHLCV from Binance public API (mainnet for depth of history)."""

from __future__ import annotations

import time
from typing import Literal

import ccxt.async_support as ccxt

_ALLOWED_TF = frozenset(
    {"1m", "3m", "5m", "15m", "30m", "1h", "2h", "4h", "6h", "12h", "1d", "3d", "1w"}
)


async def fetch_ohlcv_closes(
    symbol: str,
    market: Literal["spot", "futures"],
    timeframe: str,
    *,
    since_ms: int | None,
    limit: int,
) -> tuple[list[int], list[float]]:
    """Return parallel lists (close_time_ms, close) oldest first.

    Uses Binance **mainnet** public `fetchOHLCV` regardless of `binance_env`,
    so backtests always have sufficient history (testnet candles are sparse).
    """
    tf = timeframe if timeframe in _ALLOWED_TF else "1h"
    lim = max(10, min(int(limit), 2000))
    opts = {"defaultType": "future" if market == "futures" else "spot"}
    ex = ccxt.binance({"enableRateLimit": True, "options": opts})
    try:
        raw = await ex.fetch_ohlcv(symbol, timeframe=tf, since=since_ms, limit=lim)
    finally:
        await ex.close()
    times: list[int] = []
    closes: list[float] = []
    for row in raw:
        if len(row) < 5:
            continue
        ts = int(row[0])
        close = float(row[4])
        if close > 0:
            times.append(ts)
            closes.append(close)
    return times, closes


def since_ms_days_ago(days: int) -> int:
    sec = max(1, int(days)) * 86400
    return int((time.time() - sec) * 1000)
