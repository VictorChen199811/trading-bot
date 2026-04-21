"""Route a one-off order to the right client based on (market, mode)."""

from __future__ import annotations

from app.exchanges import OrderRequest, OrderResult, build_client


async def execute(market: str, mode: str, req: OrderRequest) -> OrderResult:
    client = build_client(market=market, mode=mode)
    await client.connect()
    try:
        return await client.place_order(req)
    finally:
        await client.close()
