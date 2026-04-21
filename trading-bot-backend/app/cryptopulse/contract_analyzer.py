"""M1: 15m K 線 + EMA / RSI 訊號（與網格邏輯分離）。"""

from __future__ import annotations

from dataclasses import dataclass
import time

import pandas as pd

from app.cryptopulse.indicators import ema, rsi_wilder
from app.services.historical_ohlcv import fetch_ohlcv_closes, since_ms_days_ago

# EMA50 + RSI14 暖機需足夠根數
MIN_CLOSES = 80
TIMEFRAME = "15m"
BAR_MS = 15 * 60 * 1000


@dataclass
class CryptoPulseSignal:
    signal: bool
    reason: str
    last_close: float
    ema20_prev: float | None
    ema20_curr: float | None
    ema50_prev: float | None
    ema50_curr: float | None
    rsi14: float | None


def evaluate_signal_from_closes(closes: list[float]) -> CryptoPulseSignal:
    """在已收盤 K 的收盤價序列上判斷：
    - 金叉：前一根 EMA20 <= EMA50，當根 EMA20 > EMA50
    - RSI(14) 當根介於 40–60
    """
    if len(closes) < MIN_CLOSES:
        return CryptoPulseSignal(
            False,
            f"insufficient_bars need>={MIN_CLOSES} got={len(closes)}",
            closes[-1] if closes else 0.0,
            None,
            None,
            None,
            None,
            None,
        )

    s = pd.Series(closes, dtype="float64")
    ema20 = ema(s, 20)
    ema50 = ema(s, 50)
    rsi14 = rsi_wilder(s, 14)

    i = len(closes) - 1
    i_prev = i - 1

    e20p = ema20.iloc[i_prev]
    e20c = ema20.iloc[i]
    e50p = ema50.iloc[i_prev]
    e50c = ema50.iloc[i]
    rsi = rsi14.iloc[i]

    last = float(closes[-1])

    if pd.isna(e20p) or pd.isna(e20c) or pd.isna(e50p) or pd.isna(e50c) or pd.isna(rsi):
        return CryptoPulseSignal(
            False,
            "indicator_nan",
            last,
            float(e20p) if not pd.isna(e20p) else None,
            float(e20c) if not pd.isna(e20c) else None,
            float(e50p) if not pd.isna(e50p) else None,
            float(e50c) if not pd.isna(e50c) else None,
            float(rsi) if not pd.isna(rsi) else None,
        )

    e20p, e20c = float(e20p), float(e20c)
    e50p, e50c = float(e50p), float(e50c)
    rsi_f = float(rsi)

    golden = e20p <= e50p and e20c > e50c
    rsi_ok = 40.0 < rsi_f < 60.0

    if golden and rsi_ok:
        return CryptoPulseSignal(True, "golden_cross_rsi_ok", last, e20p, e20c, e50p, e50c, rsi_f)
    if not golden:
        return CryptoPulseSignal(False, "no_golden_cross", last, e20p, e20c, e50p, e50c, rsi_f)
    return CryptoPulseSignal(False, "rsi_out_of_band", last, e20p, e20c, e50p, e50c, rsi_f)


def trim_incomplete_last_bar(times: list[int], closes: list[float]) -> tuple[list[int], list[float]]:
    """若最後一根 K 尚未收盤，則捨去（指標只算已收盤）。"""
    if not times or len(times) != len(closes):
        return times, closes
    now_ms = int(time.time() * 1000)
    if now_ms < int(times[-1]) + BAR_MS:
        return times[:-1], closes[:-1]
    return times, closes


async def fetch_closes_with_fallback(
    candidates: list[str],
    *,
    timeframe: str = TIMEFRAME,
    limit: int = 200,
    days_back: int = 14,
) -> tuple[str, list[int], list[float]]:
    """依序嘗試交易對字串，直到取得足夠 closes。回傳 (symbol, times, closes)。"""
    since_ms = since_ms_days_ago(days_back)
    last_t: list[int] = []
    last_closes: list[float] = []
    for sym in candidates:
        ts, closes = await fetch_ohlcv_closes(
            sym,
            "futures",
            timeframe,
            since_ms=since_ms,
            limit=limit,
        )
        last_t, last_closes = ts, closes
        if len(closes) >= MIN_CLOSES:
            return sym, ts, closes
    return (candidates[0] if candidates else "BTC/USDT:USDT", last_t, last_closes)


async def analyze_with_symbol_fallback(candidates: list[str]) -> tuple[str, CryptoPulseSignal]:
    sym, times, closes = await fetch_closes_with_fallback(candidates)
    times, closes = trim_incomplete_last_bar(times, closes)
    return sym, evaluate_signal_from_closes(closes)


def futures_symbol_candidates(base: str = "BTC", quote: str = "USDT") -> list[str]:
    """ccxt Binance U 本位常見寫法，由外而內嘗試。"""
    return [f"{base}/{quote}:{quote}", f"{base}/{quote}"]
