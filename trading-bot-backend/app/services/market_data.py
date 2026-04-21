"""Market data hub – fan-out live ticker feed to any subscribed runner.

Keeps a single background poll per (market, symbol) pair and broadcasts
price ticks to all interested listeners via asyncio.Queues.  This keeps
the rate-limit footprint low even when many strategies trade the same
pair.
"""

from __future__ import annotations

import asyncio
from collections import defaultdict
from dataclasses import dataclass

import ccxt.async_support as ccxt
from loguru import logger


@dataclass
class PriceTick:
    market: str  # spot | futures
    symbol: str
    price: float
    timestamp_ms: int


class MarketDataHub:
    """Shared ticker poller – start once per process."""

    def __init__(self, poll_interval: float = 1.5) -> None:
        self.poll_interval = poll_interval
        self._listeners: dict[tuple[str, str], set[asyncio.Queue]] = defaultdict(set)
        self._tasks: dict[tuple[str, str], asyncio.Task] = {}
        self._last_price: dict[tuple[str, str], float] = {}
        self._spot: ccxt.binance | None = None
        self._futures: ccxt.binance | None = None
        self._lock = asyncio.Lock()

    async def _ensure_client(self, market: str) -> ccxt.binance:
        async with self._lock:
            if market == "spot":
                if self._spot is None:
                    self._spot = ccxt.binance(
                        {"enableRateLimit": True, "options": {"defaultType": "spot"}}
                    )
                return self._spot
            if self._futures is None:
                self._futures = ccxt.binance(
                    {"enableRateLimit": True, "options": {"defaultType": "future"}}
                )
            return self._futures

    def last_price(self, market: str, symbol: str) -> float:
        return self._last_price.get((market, symbol), 0.0)

    async def resolve_price(self, market: str, symbol: str) -> float:
        """回傳快取價；若尚無快取則向交易所拉一次 ticker（建立策略頁等場景）。"""
        key = (market, symbol)
        cached = self._last_price.get(key, 0.0)
        if cached > 0:
            return cached
        client = await self._ensure_client(market)
        candidates = [symbol]
        if market == "futures" and "/" in symbol and ":" not in symbol:
            candidates.append(f"{symbol}:USDT")
        last_exc: Exception | None = None
        for sym in candidates:
            try:
                tk = await client.fetch_ticker(sym)
                price = float(tk.get("last") or tk.get("close") or 0.0)
                if price > 0:
                    self._last_price[key] = price
                    return price
            except Exception as exc:  # noqa: BLE001
                last_exc = exc
                logger.debug("resolve_price try {} {}: {}", market, sym, exc)
        if last_exc is not None:
            logger.warning("resolve_price {} {}: {}", market, symbol, last_exc)
        return 0.0

    async def subscribe(self, market: str, symbol: str) -> asyncio.Queue[PriceTick]:
        queue: asyncio.Queue[PriceTick] = asyncio.Queue(maxsize=200)
        key = (market, symbol)
        self._listeners[key].add(queue)
        if key not in self._tasks:
            self._tasks[key] = asyncio.create_task(
                self._poll_loop(market, symbol), name=f"mdh-{market}-{symbol}"
            )
        return queue

    async def unsubscribe(self, market: str, symbol: str, queue: asyncio.Queue) -> None:
        key = (market, symbol)
        self._listeners[key].discard(queue)
        if not self._listeners[key]:
            task = self._tasks.pop(key, None)
            if task is not None:
                task.cancel()

    async def stop(self) -> None:
        for t in self._tasks.values():
            t.cancel()
        self._tasks.clear()
        self._listeners.clear()
        if self._spot is not None:
            await self._spot.close()
        if self._futures is not None:
            await self._futures.close()

    async def _poll_loop(self, market: str, symbol: str) -> None:
        client = await self._ensure_client(market)
        key = (market, symbol)
        logger.info("Start polling {} {}", market, symbol)
        while True:
            try:
                tk = await client.fetch_ticker(symbol)
                price = float(tk.get("last") or tk.get("close") or 0.0)
                ts = int(tk.get("timestamp") or 0)
                if price > 0:
                    self._last_price[key] = price
                    tick = PriceTick(market=market, symbol=symbol, price=price, timestamp_ms=ts)
                    for q in list(self._listeners[key]):
                        if q.full():
                            try:
                                q.get_nowait()
                            except asyncio.QueueEmpty:
                                pass
                        await q.put(tick)
            except asyncio.CancelledError:
                break
            except Exception as exc:  # noqa: BLE001
                logger.warning("market-data poll error {} {}: {}", market, symbol, exc)
            await asyncio.sleep(self.poll_interval)


market_hub = MarketDataHub()
