"""Global strategy manager – owns the table of active StrategyRunners."""

from __future__ import annotations

import asyncio

from loguru import logger
from sqlalchemy import select

from app.db.session import session_factory
from app.models import Strategy
from app.strategies.runner import StrategyRunner


class StrategyManager:
    def __init__(self) -> None:
        self._runners: dict[int, StrategyRunner] = {}
        self._lock = asyncio.Lock()

    async def start(self, strategy_id: int) -> bool:
        async with self._lock:
            runner = self._runners.get(strategy_id)
            if runner is None:
                runner = StrategyRunner(strategy_id)
                self._runners[strategy_id] = runner
            await runner.start()
            return True

    async def pause(self, strategy_id: int) -> bool:
        runner = self._runners.get(strategy_id)
        if runner is None:
            return False
        await runner.pause()
        async with session_factory() as session:
            strat = await session.get(Strategy, strategy_id)
            if strat is not None:
                strat.status = "paused"
                await session.commit()
        return True

    async def resume(self, strategy_id: int) -> bool:
        runner = self._runners.get(strategy_id)
        if runner is None:
            return False
        await runner.resume()
        async with session_factory() as session:
            strat = await session.get(Strategy, strategy_id)
            if strat is not None:
                strat.status = "running"
                await session.commit()
        return True

    async def stop(
        self, strategy_id: int, liquidate: bool = False, *, shutdown: bool = False
    ) -> bool:
        async with self._lock:
            runner = self._runners.pop(strategy_id, None)
        if runner is None:
            if not shutdown:
                async with session_factory() as session:
                    strat = await session.get(Strategy, strategy_id)
                    if strat is not None:
                        strat.status = "stopped"
                        await session.commit()
            return False
        await runner.stop(liquidate=liquidate, shutdown=shutdown)
        return True

    def running_ids(self) -> list[int]:
        return list(self._runners.keys())

    async def stop_all(self, liquidate: bool = False, *, shutdown: bool = False) -> int:
        ids = list(self._runners.keys())
        for sid in ids:
            try:
                await self.stop(sid, liquidate=liquidate, shutdown=shutdown)
            except Exception as exc:  # noqa: BLE001
                logger.warning("stop({}) failed: {}", sid, exc)
        return len(ids)

    async def restore_running(self) -> None:
        """On startup, restart runners for strategies marked running in DB."""
        async with session_factory() as session:
            q = select(Strategy).where(Strategy.status.in_(["running", "paused"]))
            rows = (await session.execute(q)).scalars().all()
        for strat in rows:
            logger.info("Restoring strategy {} ({})", strat.id, strat.status)
            await self.start(strat.id)
            if strat.status == "paused":
                await self.pause(strat.id)


manager = StrategyManager()
