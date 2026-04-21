"""CryptoPulse UI 可調狀態（資料庫表 cryptopulse_settings，單例 id=1）。"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import datetime, timezone

from loguru import logger

from app.config import Settings

_load_lock = asyncio.Lock()


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


@dataclass
class CryptoPulseUIState:
    enabled: bool = False
    dry_run: bool = True
    paused: bool = False
    updated_at: datetime | None = None
    symbol: str = "BTC/USDT:USDT"
    margin_usdt: float = 10.0
    leverage: int = 5
    stop_pct: float = 0.02
    take_pct: float = 0.06
    poll_sec: float = 20.0


_state: CryptoPulseUIState | None = None
_initialized: bool = False

_last_polled_at: datetime | None = None


def set_last_polled_at(dt: datetime) -> None:
    global _last_polled_at
    _last_polled_at = dt


def get_last_polled_at() -> datetime | None:
    return _last_polled_at


async def load_cryptopulse_state(settings: Settings) -> CryptoPulseUIState:
    """啟動時載入一次；無列則以 .env 為預設並寫入資料庫。"""
    global _state, _initialized
    if _initialized and _state is not None:
        return _state

    from app.db.session import get_session
    from app.models.cryptopulse_settings import CryptoPulseSettings

    async with _load_lock:
        if _initialized and _state is not None:
            return _state

        async with get_session() as session:
            row = await session.get(CryptoPulseSettings, 1)
            if row is None:
                row = CryptoPulseSettings(
                    id=1,
                    enabled=bool(settings.cryptopulse_enabled),
                    dry_run=bool(settings.cryptopulse_dry_run),
                    paused=False,
                    updated_at=_utcnow(),
                    symbol=settings.cryptopulse_symbol,
                    margin_usdt=settings.cryptopulse_margin_usdt,
                    leverage=settings.cryptopulse_leverage,
                    stop_pct=settings.cryptopulse_stop_pct,
                    take_pct=settings.cryptopulse_take_pct,
                    poll_sec=settings.cryptopulse_poll_sec,
                )
                session.add(row)
                await session.flush()

            st = CryptoPulseUIState(
                enabled=row.enabled,
                dry_run=row.dry_run,
                paused=row.paused,
                updated_at=row.updated_at,
                symbol=row.symbol if row.symbol is not None else settings.cryptopulse_symbol,
                margin_usdt=row.margin_usdt if row.margin_usdt is not None else settings.cryptopulse_margin_usdt,
                leverage=row.leverage if row.leverage is not None else settings.cryptopulse_leverage,
                stop_pct=row.stop_pct if row.stop_pct is not None else settings.cryptopulse_stop_pct,
                take_pct=row.take_pct if row.take_pct is not None else settings.cryptopulse_take_pct,
                poll_sec=row.poll_sec if row.poll_sec is not None else settings.cryptopulse_poll_sec,
            )

        _state = st
        _initialized = True
        return st


def get_state() -> CryptoPulseUIState:
    assert _state is not None, "load_cryptopulse_state() must run before get_state()"
    return _state


async def _persist_cryptopulse_state(settings: Settings, st: CryptoPulseUIState) -> None:
    from app.db.session import get_session
    from app.models.cryptopulse_settings import CryptoPulseSettings

    now = _utcnow()
    async with get_session() as session:
        row = await session.get(CryptoPulseSettings, 1)
        if row is None:
            row = CryptoPulseSettings(
                id=1,
                enabled=st.enabled,
                dry_run=st.dry_run,
                paused=st.paused,
                updated_at=now,
                symbol=st.symbol,
                margin_usdt=st.margin_usdt,
                leverage=st.leverage,
                stop_pct=st.stop_pct,
                take_pct=st.take_pct,
                poll_sec=st.poll_sec,
            )
            session.add(row)
        else:
            row.enabled = st.enabled
            row.dry_run = st.dry_run
            row.paused = st.paused
            row.updated_at = now
            row.symbol = st.symbol
            row.margin_usdt = st.margin_usdt
            row.leverage = st.leverage
            row.stop_pct = st.stop_pct
            row.take_pct = st.take_pct
            row.poll_sec = st.poll_sec
        await session.flush()
        st.updated_at = row.updated_at


async def save_cryptopulse_state(settings: Settings, st: CryptoPulseUIState) -> None:
    global _state
    try:
        await _persist_cryptopulse_state(settings, st)
    except Exception as exc:  # noqa: BLE001
        logger.exception("cryptopulse state persist failed: {}", exc)
        raise
    async with _load_lock:
        _state = st


async def update_cryptopulse_state(
    settings: Settings,
    *,
    enabled: bool | None = None,
    dry_run: bool | None = None,
    paused: bool | None = None,
    symbol: str | None = None,
    margin_usdt: float | None = None,
    leverage: int | None = None,
    stop_pct: float | None = None,
    take_pct: float | None = None,
    poll_sec: float | None = None,
) -> CryptoPulseUIState:
    """只更新非 None 欄位。"""
    st = get_state()
    new_st = CryptoPulseUIState(
        enabled=bool(enabled) if enabled is not None else st.enabled,
        dry_run=bool(dry_run) if dry_run is not None else st.dry_run,
        paused=bool(paused) if paused is not None else st.paused,
        updated_at=st.updated_at,
        symbol=symbol if symbol is not None else st.symbol,
        margin_usdt=margin_usdt if margin_usdt is not None else st.margin_usdt,
        leverage=leverage if leverage is not None else st.leverage,
        stop_pct=stop_pct if stop_pct is not None else st.stop_pct,
        take_pct=take_pct if take_pct is not None else st.take_pct,
        poll_sec=poll_sec if poll_sec is not None else st.poll_sec,
    )
    await save_cryptopulse_state(settings, new_st)
    return new_st
