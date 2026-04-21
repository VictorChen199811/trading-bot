"""Tests for the paper trading simulator."""

from __future__ import annotations

import pytest

from app.exchanges.base import OrderRequest
from app.exchanges.paper import PaperExchange


@pytest.mark.asyncio
async def test_limit_buy_fills_on_price_cross():
    ex = PaperExchange(market="spot", initial_balance=1000.0, taker_fee=0, maker_fee=0, slippage=0)
    await ex.on_price_tick("BTC/USDT", 105.0)  # seed last price
    req = OrderRequest(symbol="BTC/USDT", side="buy", type="limit", quantity=1.0, price=100.0)
    r = await ex.place_order(req)
    assert r.status == "new"

    # Price moves above -> no fill.
    fills = await ex.on_price_tick("BTC/USDT", 110.0)
    assert fills == []

    # Price crosses down -> fill.
    fills = await ex.on_price_tick("BTC/USDT", 99.0)
    assert len(fills) == 1
    assert fills[0].status == "filled"
    assert fills[0].avg_price == 100.0
    assert ex.base_balance == pytest.approx(1.0)
    assert ex.quote_balance == pytest.approx(900.0)


@pytest.mark.asyncio
async def test_spot_round_trip_books_pnl():
    ex = PaperExchange(market="spot", initial_balance=1000, taker_fee=0, maker_fee=0, slippage=0)
    await ex.on_price_tick("BTC/USDT", 100.0)
    # buy 1 @ 100
    await ex.place_order(OrderRequest("BTC/USDT", "buy", "limit", 1.0, 100.0))
    await ex.on_price_tick("BTC/USDT", 100.0)
    assert ex.base_balance == 1.0
    # sell 1 @ 120
    await ex.place_order(OrderRequest("BTC/USDT", "sell", "limit", 1.0, 120.0))
    await ex.on_price_tick("BTC/USDT", 120.0)
    assert ex.base_balance == 0
    # quote should be 1000 - 100 + 120 = 1020
    assert ex.quote_balance == pytest.approx(1020.0)


@pytest.mark.asyncio
async def test_futures_close_books_pnl():
    ex = PaperExchange(market="futures", initial_balance=1000, taker_fee=0, maker_fee=0, slippage=0)
    await ex.on_price_tick("BTC/USDT", 100.0)
    await ex.place_order(OrderRequest("BTC/USDT", "buy", "limit", 1.0, 100.0))
    await ex.on_price_tick("BTC/USDT", 100.0)
    await ex.place_order(OrderRequest("BTC/USDT", "sell", "limit", 1.0, 110.0))
    await ex.on_price_tick("BTC/USDT", 110.0)
    # pnl = (110 - 100) * 1 = 10
    assert ex.quote_balance == pytest.approx(1010.0)
    assert ex.base_balance == 0


@pytest.mark.asyncio
async def test_cancel_removes_pending_order():
    ex = PaperExchange()
    r = await ex.place_order(
        OrderRequest("BTC/USDT", "buy", "limit", 1.0, 100.0)
    )
    assert await ex.cancel_order("BTC/USDT", r.exchange_order_id) is True
    # subsequent cancel returns False
    assert await ex.cancel_order("BTC/USDT", r.exchange_order_id) is False
