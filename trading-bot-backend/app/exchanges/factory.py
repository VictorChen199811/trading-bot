"""Factory for instantiating the appropriate exchange client."""

from __future__ import annotations

from app.exchanges.base import ExchangeClient
from app.exchanges.binance_futures import BinanceFuturesExchange
from app.exchanges.binance_spot import BinanceSpotExchange
from app.exchanges.paper import PaperExchange


def build_client(market: str, mode: str, initial_balance: float | None = None) -> ExchangeClient:
    """Return an exchange client for the given market/mode combination.

    * mode == "paper" -> PaperExchange wrapping the market semantics
    * mode == "live" + market in {spot, futures} -> real Binance clients
    """
    market = market.lower()
    mode = mode.lower()
    if mode == "paper":
        return PaperExchange(market=market, initial_balance=initial_balance)  # type: ignore[arg-type]
    if mode == "live":
        if market == "spot":
            return BinanceSpotExchange()
        if market == "futures":
            return BinanceFuturesExchange()
    raise ValueError(f"Unsupported market={market}/mode={mode}")
