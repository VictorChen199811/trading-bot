"""Abstract exchange client interface."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Literal

Side = Literal["buy", "sell"]
OrderType = Literal["limit", "market"]
Market = Literal["spot", "futures"]


@dataclass
class OrderRequest:
    symbol: str
    side: Side
    type: OrderType
    quantity: float
    price: float = 0.0
    client_order_id: str | None = None
    reduce_only: bool = False  # futures only


@dataclass
class OrderResult:
    exchange_order_id: str
    status: str  # new | filled | partial | cancelled | rejected
    filled_qty: float
    avg_price: float
    fee: float = 0.0
    raw: dict | None = None


def placed_order_qty(result: OrderResult, fallback: float) -> float:
    """Base quantity accepted by the exchange (may differ after min-notional bump)."""
    r = result.raw or {}
    a = r.get("amount")
    if a is not None:
        try:
            v = float(a)
            if v > 0:
                return v
        except (TypeError, ValueError):
            pass
    return fallback


@dataclass
class Ticker:
    symbol: str
    price: float
    timestamp_ms: int


class ExchangeClient(ABC):
    """Unified async exchange interface used by strategy runners."""

    market: Market = "spot"

    @abstractmethod
    async def connect(self) -> None: ...

    @abstractmethod
    async def close(self) -> None: ...

    @abstractmethod
    async def get_ticker(self, symbol: str) -> Ticker: ...

    @abstractmethod
    async def get_balance(self, asset: str = "USDT") -> float: ...

    @abstractmethod
    async def place_order(self, req: OrderRequest) -> OrderResult: ...

    @abstractmethod
    async def cancel_order(self, symbol: str, exchange_order_id: str) -> bool: ...

    @abstractmethod
    async def cancel_all(self, symbol: str) -> int: ...

    @abstractmethod
    async def set_leverage(self, symbol: str, leverage: int) -> None: ...

    @abstractmethod
    async def on_price_tick(self, symbol: str, price: float) -> list[OrderResult]:
        """Called by engine on every new price tick.

        Live clients should be a no-op; paper clients use this to simulate
        limit order fills when price crosses them.
        """

    async def poll_fills(self, symbol: str, order_ids: list[str]) -> list[OrderResult]:
        """Periodic reconciliation for live mode.

        Default implementation returns empty list; live exchanges override
        this to query the exchange for closed orders.
        """
        return []
