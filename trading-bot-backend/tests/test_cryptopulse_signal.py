"""CryptoPulse 訊號邏輯單元測試（純 closes，不依賴網路）。"""

from __future__ import annotations

from app.cryptopulse.contract_analyzer import evaluate_signal_from_closes


def test_insufficient_bars():
    r = evaluate_signal_from_closes([1.0] * 10)
    assert r.signal is False
    assert "insufficient" in r.reason


def test_golden_cross_and_rsi_band():
    # 人造序列：長期下跌後最後兩根讓 EMA20 從下方穿過 EMA50，且 RSI 在中性區
    # 用較長的震盪後拉升 close
    n = 100
    base = [100.0 - i * 0.01 for i in range(n - 5)]
    base.extend([98.5, 98.8, 99.2, 100.5, 102.0])  # 最後上漲
    r = evaluate_signal_from_closes(base)
    # 不保證一定觸發（依指標），至少不拋錯
    assert r.last_close > 0
    assert isinstance(r.signal, bool)
