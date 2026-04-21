"""Risk manager – enforces global kill switch and per-strategy caps.

Runs as a lightweight periodic task; tightly coupled with StrategyManager.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone

from loguru import logger
from sqlalchemy import func, select

from app.config import settings
from app.db.session import session_factory
from app.models import Fill, Strategy


class RiskManager:
    def __init__(self) -> None:
        self._task: asyncio.Task | None = None
        self._kill_switch: bool = settings.global_kill_switch
        self._daily_loss_triggered: bool = False

    @property
    def kill_switch(self) -> bool:
        return self._kill_switch

    async def set_kill_switch(self, on: bool) -> None:
        self._kill_switch = on
        settings.global_kill_switch = on
        if on:
            logger.warning("Global KILL SWITCH engaged – pausing all strategies")
            from app.strategies.manager import manager  # local import to avoid cycles

            for sid in manager.running_ids():
                await manager.pause(sid)

    async def enforce_max_strategies(self) -> bool:
        async with session_factory() as session:
            q = select(func.count()).select_from(Strategy).where(
                Strategy.status.in_(["running", "paused"])
            )
            count = (await session.execute(q)).scalar() or 0
        return count < settings.max_strategies

    async def check_daily_loss(self) -> None:
        """If total realized PnL today exceeds `max_daily_loss_pct` of
        starting equity, trigger the global kill switch."""
        today = datetime.now(timezone.utc).date()
        async with session_factory() as session:
            q = select(func.sum(Fill.realized_pnl)).where(func.date(Fill.created_at) == today)
            pnl = (await session.execute(q)).scalar() or 0.0
        # For simplicity use paper initial balance as equity baseline
        baseline = settings.paper_initial_balance
        if baseline <= 0:
            return
        loss_pct = min(0.0, pnl) / baseline
        if loss_pct <= -settings.max_daily_loss_pct and not self._daily_loss_triggered:
            self._daily_loss_triggered = True
            logger.error("Daily loss breached: {:.2%} – engaging kill switch", loss_pct)
            await self.set_kill_switch(True)

    async def start(self) -> None:
        if self._task is not None:
            return
        self._task = asyncio.create_task(self._loop(), name="risk-manager")

    async def stop(self) -> None:
        if self._task is not None:
            self._task.cancel()
            self._task = None

    async def _loop(self) -> None:
        while True:
            try:
                await asyncio.sleep(30)
                await self.check_daily_loss()
            except asyncio.CancelledError:
                break
            except Exception as exc:  # noqa: BLE001
                logger.warning("risk loop error: {}", exc)


risk = RiskManager()
