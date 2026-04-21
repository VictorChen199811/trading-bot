"""Binance Spot client (ccxt async).

Thin wrapper around ccxt's unified API. Intentionally keeps things simple –
the strategy layer treats every client through :class:`ExchangeClient`.
"""

from __future__ import annotations

from time import time
from typing import Any

import ccxt.async_support as ccxt
from loguru import logger

from app.config import settings
from app.exchanges.base import ExchangeClient, OrderRequest, OrderResult, Ticker


def _min_cost_from_market(market: dict[str, Any]) -> float | None:
    """Binance NOTIONAL / ccxt limits.cost.min (quote, usually USDT)."""
    lim = market.get("limits") or {}
    cost = lim.get("cost") or {}
    m = cost.get("min")
    if m is not None and float(m) > 0:
        return float(m)
    for f in (market.get("info") or {}).get("filters", []) or []:
        if f.get("filterType") == "MIN_NOTIONAL":
            raw = f.get("notional") or f.get("minNotional")
            if raw is not None and float(raw) > 0:
                return float(raw)
    return None


def bump_amount_for_min_notional(
    c: ccxt.binance,
    symbol: str,
    price: float,
    amount: float,
) -> float:
    """Raise base `amount` so that price*amount meets exchange min notional (if any)."""
    if price <= 0 or amount <= 0:
        return amount
    market = c.market(symbol)
    min_cost = _min_cost_from_market(market)
    if min_cost is None or min_cost <= 0:
        return amount
    if amount * price >= min_cost * 0.999:
        return amount
    target = min_cost * 1.02
    q = target / price
    for i in range(16):
        q = float(c.amount_to_precision(symbol, q))
        if q > 0 and q * price >= min_cost * 0.999:
            return max(amount, q)
        q = (target / price) * (1 + 0.04 * (i + 1))
    q = float(c.amount_to_precision(symbol, max(amount, target / price)))
    if q * price < min_cost * 0.999:
        raise ValueError(
            f"Cannot satisfy min notional {min_cost} {market.get('quote')} for {symbol} @ {price}; "
            f"amount after precision {q} -> notional {q * price}"
        )
    return max(amount, q)


class BinanceSpotExchange(ExchangeClient):
    market = "spot"

    def __init__(
        self,
        api_key: str | None = None,
        api_secret: str | None = None,
        env: str | None = None,
    ) -> None:
        self._api_key = api_key or settings.binance_api_key
        self._api_secret = api_secret or settings.binance_api_secret
        self._env = env or settings.binance_env
        self._client: ccxt.binance | None = None

    async def connect(self) -> None:
        options: dict[str, Any] = {
            "apiKey": self._api_key,
            "secret": self._api_secret,
            "enableRateLimit": True,
            "options": {"defaultType": "spot"},
        }
        self._client = ccxt.binance(options)
        if self._env == "testnet":
            self._client.set_sandbox_mode(True)
        await self._client.load_markets()
        logger.info("Binance Spot client connected ({})", self._env)

    async def close(self) -> None:
        if self._client is not None:
            await self._client.close()
            self._client = None

    @property
    def c(self) -> ccxt.binance:
        if self._client is None:
            raise RuntimeError("Binance client not connected")
        return self._client

    async def get_ticker(self, symbol: str) -> Ticker:
        data = await self.c.fetch_ticker(symbol)
        price = float(data.get("last") or data.get("close") or 0.0)
        return Ticker(symbol=symbol, price=price, timestamp_ms=int(time() * 1000))

    async def get_balance(self, asset: str = "USDT") -> float:
        bal = await self.c.fetch_balance()
        return float(bal.get(asset, {}).get("free", 0.0))

    async def set_leverage(self, symbol: str, leverage: int) -> None:
        return None  # not applicable for spot

    async def place_order(self, req: OrderRequest) -> OrderResult:
        params: dict[str, Any] = {}
        if req.client_order_id:
            params["clientOrderId"] = req.client_order_id
        if req.type == "limit":
            params.setdefault("timeInForce", "GTC")

        amount = float(self.c.amount_to_precision(req.symbol, req.quantity))
        if amount <= 0:
            raise ValueError(f"Invalid spot amount after precision: {req.quantity} -> {amount}")
        limit_price: float | None = None
        if req.type == "limit":
            limit_price = float(self.c.price_to_precision(req.symbol, req.price))
            amount = bump_amount_for_min_notional(self.c, req.symbol, limit_price, amount)
            amount = float(self.c.amount_to_precision(req.symbol, amount))

        order = await self.c.create_order(
            symbol=req.symbol,
            type=req.type,
            side=req.side,
            amount=amount,
            price=limit_price,
            params=params,
        )
        return _normalise_order(order)

    async def cancel_order(self, symbol: str, exchange_order_id: str) -> bool:
        try:
            await self.c.cancel_order(exchange_order_id, symbol)
            return True
        except Exception as exc:  # noqa: BLE001
            logger.warning("Cancel order failed: {}", exc)
            return False

    async def cancel_all(self, symbol: str) -> int:
        try:
            orders = await self.c.fetch_open_orders(symbol)
        except Exception:  # noqa: BLE001
            return 0
        count = 0
        for o in orders:
            if await self.cancel_order(symbol, str(o["id"])):
                count += 1
        return count

    async def on_price_tick(self, symbol: str, price: float) -> list[OrderResult]:
        return []  # live exchange does its own matching

    async def poll_fills(self, symbol: str, order_ids: list[str]) -> list[OrderResult]:
        out: list[OrderResult] = []
        for oid in order_ids:
            try:
                o = await self.c.fetch_order(oid, symbol)
            except Exception:  # noqa: BLE001
                continue
            r = _normalise_order(o)
            if r.status in ("filled", "cancelled", "rejected"):
                out.append(r)
        return out


def _normalise_order(data: dict[str, Any]) -> OrderResult:
    status_raw = (data.get("status") or "").lower()
    status_map = {
        "open": "new",
        "closed": "filled",
        "canceled": "cancelled",
        "rejected": "rejected",
    }
    return OrderResult(
        exchange_order_id=str(data.get("id")),
        status=status_map.get(status_raw, status_raw or "new"),
        filled_qty=float(data.get("filled") or 0.0),
        avg_price=float(data.get("average") or data.get("price") or 0.0),
        fee=float((data.get("fee") or {}).get("cost") or 0.0),
        raw=data,
    )
