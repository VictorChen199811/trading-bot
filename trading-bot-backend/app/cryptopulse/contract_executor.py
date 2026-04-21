"""M2: CryptoPulse 合約執行（Binance Futures，與網格分離）。"""

from __future__ import annotations

from dataclasses import dataclass

from loguru import logger

from app.exchanges.base import OrderRequest
from app.exchanges.binance_futures import BinanceFuturesExchange


@dataclass
class EntryOutcome:
    ok: bool
    message: str
    symbol: str
    entry_order_id: str | None = None
    avg_entry: float | None = None
    amount: float | None = None
    stop_order_id: str | None = None
    take_profit_order_id: str | None = None
    bumped_min_notional: bool = False


def _compute_amount_base(
    ex: BinanceFuturesExchange,
    symbol: str,
    price: float,
    quote_margin: float,
    leverage: int,
) -> tuple[float, bool]:
    """名義 = 保證金 * 槓桿；回傳合約數量（基礎幣）。"""
    notional = max(0.0, quote_margin) * float(leverage)
    raw = notional / price if price > 0 else 0.0
    amt = float(ex.c.amount_to_precision(symbol, raw))
    market = ex.c.market(symbol)
    limits = market.get("limits") or {}
    cost_min = limits.get("cost", {}).get("min")
    bumped = False
    if cost_min is not None and price > 0:
        min_cost = float(cost_min)
        actual_cost = amt * price
        if actual_cost + 1e-12 < min_cost:
            need = min_cost / price
            amt = float(ex.c.amount_to_precision(symbol, need))
            bumped = True
            logger.warning(
                "CryptoPulse: 訂單名義低於交易所最小 {}，已抬升數量至 {}",
                min_cost,
                amt,
            )
    return amt, bumped


async def try_open_long_with_brackets(
    ex: BinanceFuturesExchange,
    symbol: str,
    *,
    quote_margin_usdt: float = 10.0,
    leverage: int = 5,
    stop_price_pct: float = 0.02,
    take_profit_pct: float = 0.06,
) -> EntryOutcome:
    """做多：市價入場 + STOP 止損 + 限價止盈（只减仓）。單一方向：已有倉位則跳過。"""
    if not ex.market_exists(symbol):
        return EntryOutcome(False, f"market_not_found:{symbol}", symbol)

    pos = await ex.net_position_contracts(symbol)
    if abs(pos) > 1e-12:
        return EntryOutcome(False, "already_in_position", symbol)

    await ex.set_margin_mode_isolated(symbol)
    await ex.set_leverage(symbol, leverage)

    t = await ex.get_ticker(symbol)
    price = t.price
    if price <= 0:
        return EntryOutcome(False, "invalid_ticker_price", symbol)

    amount, bumped = _compute_amount_base(ex, symbol, price, quote_margin_usdt, leverage)
    if amount <= 0:
        return EntryOutcome(False, "amount_zero_after_precision", symbol)

    req = OrderRequest(
        symbol=symbol,
        side="buy",
        type="market",
        quantity=amount,
    )
    entry = await ex.place_order(req)
    avg = float(entry.avg_price or price)
    filled = float(entry.filled_qty or amount)
    if filled <= 0:
        return EntryOutcome(
            False,
            f"entry_not_filled status={entry.status}",
            symbol,
            entry_order_id=entry.exchange_order_id,
        )

    stop_px = avg * (1.0 - stop_price_pct)
    tp_px = avg * (1.0 + take_profit_pct)

    stop_r = await ex.place_stop_market(
        symbol,
        "sell",
        filled,
        stop_px,
        reduce_only=True,
    )
    tp_r = await ex.place_limit_reduce_only(symbol, "sell", filled, tp_px)

    return EntryOutcome(
        True,
        "ok",
        symbol,
        entry_order_id=entry.exchange_order_id,
        avg_entry=avg,
        amount=filled,
        stop_order_id=stop_r.exchange_order_id,
        take_profit_order_id=tp_r.exchange_order_id,
        bumped_min_notional=bumped,
    )
