"""Binance USDT-M futures client (ccxt async)."""

from __future__ import annotations

from time import time
from typing import Any

import ccxt.async_support as ccxt
from loguru import logger

from app.config import settings
from app.exchanges.base import ExchangeClient, OrderRequest, OrderResult, Ticker
from app.exchanges.binance_spot import _normalise_order, bump_amount_for_min_notional


class BinanceFuturesExchange(ExchangeClient):
    market = "futures"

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
            "options": {"defaultType": "future"},
        }
        self._client = ccxt.binance(options)
        if self._env == "testnet":
            self._client.set_sandbox_mode(True)
        await self._client.load_markets()
        logger.info("Binance Futures client connected ({})", self._env)

    async def close(self) -> None:
        if self._client is not None:
            await self._client.close()
            self._client = None

    @property
    def c(self) -> ccxt.binance:
        if self._client is None:
            raise RuntimeError("Binance futures client not connected")
        return self._client

    async def get_ticker(self, symbol: str) -> Ticker:
        data = await self.c.fetch_ticker(symbol)
        price = float(data.get("last") or data.get("close") or 0.0)
        return Ticker(symbol=symbol, price=price, timestamp_ms=int(time() * 1000))

    async def get_balance(self, asset: str = "USDT") -> float:
        bal = await self.c.fetch_balance()
        return float(bal.get(asset, {}).get("free", 0.0))

    async def set_leverage(self, symbol: str, leverage: int) -> None:
        try:
            await self.c.set_leverage(leverage, symbol)
        except Exception as exc:  # noqa: BLE001
            logger.warning("Set leverage failed: {}", exc)

    async def place_order(self, req: OrderRequest) -> OrderResult:
        params: dict[str, Any] = {}
        if req.client_order_id:
            params["clientOrderId"] = req.client_order_id
        if req.reduce_only:
            params["reduceOnly"] = True
        # U 本位限價單需 timeInForce，否則交易所常直接拒單（下單成功但 DB 無紀錄）
        if req.type == "limit":
            params.setdefault("timeInForce", "GTC")

        amount = float(self.c.amount_to_precision(req.symbol, req.quantity))
        if amount <= 0:
            raise ValueError(f"Invalid futures amount after precision: {req.quantity} -> {amount}")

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
            logger.warning("Cancel futures order failed: {}", exc)
            return False

    async def cancel_all(self, symbol: str) -> int:
        try:
            await self.c.cancel_all_orders(symbol)
            return 1
        except Exception:  # noqa: BLE001
            return 0

    async def on_price_tick(self, symbol: str, price: float) -> list[OrderResult]:
        return []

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

    async def set_margin_mode_isolated(self, symbol: str) -> None:
        """逐倉；已為逐倉時交易所可能回錯，忽略。"""
        try:
            await self.c.set_margin_mode("isolated", symbol)
        except Exception as exc:  # noqa: BLE001
            logger.debug("set_margin_mode isolated {}: {}", symbol, exc)

    async def net_position_contracts(self, symbol: str) -> float:
        """U 本位合約持倉數量（基礎資產）；多正空負。"""
        try:
            positions = await self.c.fetch_positions([symbol])
        except Exception as exc:  # noqa: BLE001
            logger.warning("fetch_positions {}: {}", symbol, exc)
            return 0.0
        for p in positions:
            if str(p.get("symbol") or "") != symbol:
                continue
            c = p.get("contracts")
            if c is None:
                continue
            try:
                v = float(c)
            except (TypeError, ValueError):
                continue
            if abs(v) > 1e-12:
                return v
        return 0.0

    async def place_stop_market(
        self,
        symbol: str,
        side: str,
        amount: float,
        stop_price: float,
        *,
        reduce_only: bool = True,
    ) -> OrderResult:
        """止損 / 止盈觸發市價單（Binance U 本位 STOP_MARKET）。"""
        amt = float(self.c.amount_to_precision(symbol, amount))
        sp = float(self.c.price_to_precision(symbol, stop_price))
        params: dict[str, Any] = {"stopPrice": sp, "reduceOnly": reduce_only}
        # ccxt unified type 為 stop_market（Binance U 本位）
        order = await self.c.create_order(
            symbol,
            "stop_market",
            side,
            amt,
            None,
            params,
        )
        return _normalise_order(order)

    async def place_limit_reduce_only(
        self,
        symbol: str,
        side: str,
        amount: float,
        price: float,
    ) -> OrderResult:
        """限價只减仓（止盈常用）。"""
        amt = float(self.c.amount_to_precision(symbol, amount))
        px = float(self.c.price_to_precision(symbol, price))
        amt = bump_amount_for_min_notional(self.c, symbol, px, amt)
        amt = float(self.c.amount_to_precision(symbol, amt))
        params: dict[str, Any] = {"reduceOnly": True, "timeInForce": "GTC"}
        order = await self.c.create_order(
            symbol,
            "limit",
            side,
            amt,
            px,
            params,
        )
        return _normalise_order(order)

    def market_exists(self, symbol: str) -> bool:
        return symbol in self.c.markets and bool(self.c.markets[symbol].get("active", True))
