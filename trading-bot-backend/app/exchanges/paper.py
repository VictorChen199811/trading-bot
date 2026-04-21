"""Paper trading simulator.

Uses the live market price feed, but fills orders internally against a
virtual balance sheet so users can validate strategies without real risk.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from time import time

from app.config import settings
from app.exchanges.base import (
    ExchangeClient,
    Market,
    OrderRequest,
    OrderResult,
    Ticker,
)


@dataclass
class _PendingOrder:
    exchange_order_id: str
    req: OrderRequest
    remaining: float
    created_at: float = field(default_factory=time)


class PaperExchange(ExchangeClient):
    """Simulated exchange backed by live price ticks.

    * Limit orders rest in a book; they fill when the observed price
      crosses their limit (buy: price <= limit, sell: price >= limit).
    * Market orders fill immediately at `last_price * (1 +/- slippage)`.
    """

    def __init__(
        self,
        market: Market = "spot",
        initial_balance: float | None = None,
        taker_fee: float | None = None,
        maker_fee: float | None = None,
        slippage: float | None = None,
    ) -> None:
        self.market = market
        self.quote_balance: float = initial_balance or settings.paper_initial_balance
        self.base_balance: float = 0.0
        # weighted average entry price of current position (for PnL)
        self.avg_entry: float = 0.0
        self.taker_fee = taker_fee if taker_fee is not None else settings.default_taker_fee
        self.maker_fee = maker_fee if maker_fee is not None else settings.default_maker_fee
        self.slippage = slippage if slippage is not None else settings.default_slippage
        self._orders: dict[str, _PendingOrder] = {}
        self._last_price: dict[str, float] = {}

    async def connect(self) -> None:  # no-op for paper
        return None

    async def close(self) -> None:
        self._orders.clear()

    async def get_ticker(self, symbol: str) -> Ticker:
        price = self._last_price.get(symbol, 0.0)
        return Ticker(symbol=symbol, price=price, timestamp_ms=int(time() * 1000))

    async def get_balance(self, asset: str = "USDT") -> float:
        return self.quote_balance

    async def set_leverage(self, symbol: str, leverage: int) -> None:
        return None

    async def place_order(self, req: OrderRequest) -> OrderResult:
        order_id = req.client_order_id or f"paper-{uuid.uuid4().hex[:12]}"

        if req.type == "market":
            price = self._last_price.get(req.symbol, 0.0)
            if price <= 0:
                return OrderResult(
                    exchange_order_id=order_id,
                    status="rejected",
                    filled_qty=0.0,
                    avg_price=0.0,
                )
            fill_price = price * (1 + self.slippage) if req.side == "buy" else price * (1 - self.slippage)
            return self._settle_fill(order_id, req, req.quantity, fill_price, self.taker_fee)

        # limit order -> rest in book
        self._orders[order_id] = _PendingOrder(
            exchange_order_id=order_id, req=req, remaining=req.quantity
        )
        return OrderResult(
            exchange_order_id=order_id,
            status="new",
            filled_qty=0.0,
            avg_price=0.0,
        )

    def restore_pending_order(
        self, exchange_order_id: str, req: OrderRequest, remaining: float
    ) -> None:
        """Re-insert a limit order into the internal book (e.g. after server restart from DB)."""
        if req.type != "limit" or remaining <= 0:
            return
        self._orders[exchange_order_id] = _PendingOrder(
            exchange_order_id=exchange_order_id,
            req=req,
            remaining=remaining,
        )

    async def cancel_order(self, symbol: str, exchange_order_id: str) -> bool:
        return self._orders.pop(exchange_order_id, None) is not None

    async def cancel_all(self, symbol: str) -> int:
        ids = [oid for oid, p in self._orders.items() if p.req.symbol == symbol]
        for oid in ids:
            self._orders.pop(oid, None)
        return len(ids)

    async def on_price_tick(self, symbol: str, price: float) -> list[OrderResult]:
        self._last_price[symbol] = price
        filled: list[OrderResult] = []
        to_remove: list[str] = []
        for oid, pending in list(self._orders.items()):
            if pending.req.symbol != symbol:
                continue
            limit_price = pending.req.price
            crossed = (pending.req.side == "buy" and price <= limit_price) or (
                pending.req.side == "sell" and price >= limit_price
            )
            if not crossed:
                continue
            result = self._settle_fill(
                oid, pending.req, pending.remaining, limit_price, self.maker_fee
            )
            filled.append(result)
            to_remove.append(oid)
        for oid in to_remove:
            self._orders.pop(oid, None)
        return filled

    # ------------------------------------------------------------------ helpers

    def _settle_fill(
        self,
        order_id: str,
        req: OrderRequest,
        qty: float,
        price: float,
        fee_rate: float,
    ) -> OrderResult:
        notional = qty * price
        fee = notional * fee_rate

        if self.market == "spot":
            if req.side == "buy":
                cost = notional + fee
                self.quote_balance -= cost
                prev_qty = self.base_balance
                new_qty = prev_qty + qty
                self.avg_entry = (
                    (self.avg_entry * prev_qty + price * qty) / new_qty if new_qty > 0 else 0.0
                )
                self.base_balance = new_qty
            else:  # sell
                self.quote_balance += notional - fee
                self.base_balance -= qty
                if self.base_balance <= 1e-12:
                    self.base_balance = 0.0
                    self.avg_entry = 0.0
        else:  # futures – we treat it as netting position
            signed_qty = qty if req.side == "buy" else -qty
            prev = self.base_balance
            new = prev + signed_qty
            if prev == 0 or (prev > 0 and signed_qty > 0) or (prev < 0 and signed_qty < 0):
                # opening / adding
                self.avg_entry = (
                    (self.avg_entry * abs(prev) + price * abs(signed_qty)) / abs(new)
                    if new != 0
                    else 0.0
                )
            else:
                # closing (partial or full)
                closed = min(abs(prev), abs(signed_qty))
                pnl = (
                    (price - self.avg_entry) * closed
                    if prev > 0
                    else (self.avg_entry - price) * closed
                )
                self.quote_balance += pnl
                if abs(new) < 1e-12:
                    new = 0.0
                    self.avg_entry = 0.0
            self.quote_balance -= fee
            self.base_balance = new

        return OrderResult(
            exchange_order_id=order_id,
            status="filled",
            filled_qty=qty,
            avg_price=price,
            fee=fee,
            raw={"paper": True},
        )
