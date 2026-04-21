"""trim_incomplete_last_bar 行為。"""

from __future__ import annotations

import time

from app.cryptopulse.contract_analyzer import BAR_MS, trim_incomplete_last_bar


def test_trim_drops_forming_candle():
    now_ms = int(time.time() * 1000)
    # 最後一根「尚未收盤」
    open_last = now_ms - 60_000
    assert now_ms < open_last + BAR_MS
    times = [open_last - BAR_MS, open_last]
    closes = [1.0, 2.0]
    tt, cc = trim_incomplete_last_bar(times, closes)
    assert len(tt) == 1
    assert cc == [1.0]


def test_trim_keeps_when_closed():
    now_ms = int(time.time() * 1000)
    open_last = now_ms - BAR_MS - 10_000
    assert now_ms >= open_last + BAR_MS
    times = [open_last - BAR_MS, open_last]
    closes = [1.0, 2.0]
    tt, cc = trim_incomplete_last_bar(times, closes)
    assert len(tt) == 2
    assert cc == [1.0, 2.0]
