"""FastAPI REST routes."""

from __future__ import annotations

import secrets
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, WebSocket, WebSocketDisconnect
from sqlalchemy import desc, func, select

from app.api.schemas import (
    CryptoPulseConfigIn,
    DashboardLoginIn,
    KillSwitchIn,
    StrategyAction,
    StrategyBacktestIn,
    StrategyCreate,
    StrategyOut,
    SystemStatusOut,
    TokenOut,
)
from app.auth import create_access_token, require_user, verify_access_token
from app.api.ws_hub import ws_hub
from app.config import settings
from app.cryptopulse.runner import is_task_running, start_cryptopulse, stop_cryptopulse
from app.cryptopulse.state import (
    get_last_polled_at,
    get_state,
    load_cryptopulse_state,
    update_cryptopulse_state,
)
from app.db.session import session_factory
from app.models import CryptoPulseLog, Fill, GridLevel, Order, PnLSnapshot, Strategy, StrategyLog
from app.risk import risk
from app.services.market_data import market_hub
from app.services.grid_backtest import run_strategy_backtest_bundle
from app.services.historical_ohlcv import fetch_ohlcv_closes, since_ms_days_ago
from app.strategies.base import GridParams
from app.strategies.grid_advanced import AdvancedGridStrategy
from app.strategies.manager import manager

public_router = APIRouter(prefix="/api")
protected_router = APIRouter(prefix="/api", dependencies=[Depends(require_user)])


# ---------- public (health, auth, websocket) ------------------------------


@public_router.get("/health")
async def health() -> dict:
    return {
        "ok": True,
        "time": datetime.now(timezone.utc).isoformat(),
        "auth_enabled": settings.auth_enabled,
    }


@public_router.post("/auth/login", response_model=TokenOut)
async def dashboard_login(body: DashboardLoginIn) -> TokenOut:
    if not settings.auth_enabled:
        raise HTTPException(400, "Dashboard login is not configured")
    u_ok = secrets.compare_digest(body.username, settings.dashboard_username)
    p_ok = secrets.compare_digest(body.password, settings.dashboard_password)
    if not (u_ok and p_ok):
        raise HTTPException(401, "Invalid username or password")
    token = create_access_token(subject=settings.dashboard_username)
    return TokenOut(
        access_token=token,
        expires_in_hours=settings.auth_token_expire_hours,
    )


# ---------- system -------------------------------------------------------


@protected_router.get("/system/status", response_model=SystemStatusOut)
async def system_status() -> SystemStatusOut:
    async with session_factory() as session:
        total = (await session.execute(select(func.count()).select_from(Strategy))).scalar() or 0
    return SystemStatusOut(
        kill_switch=risk.kill_switch,
        running_strategies=len(manager.running_ids()),
        total_strategies=total,
        live_credentials_configured=settings.is_live_credentials_configured,
        binance_env=settings.binance_env,
    )


@protected_router.post("/system/kill-switch")
async def kill_switch(body: KillSwitchIn) -> dict:
    await risk.set_kill_switch(body.on)
    return {"kill_switch": risk.kill_switch}


@protected_router.get("/system/settings")
async def system_settings() -> dict:
    def _mask(secret: str) -> str:
        if not secret:
            return ""
        return f"***{secret[-4:]}" if len(secret) > 4 else "***"

    return {
        "binance_env": settings.binance_env,
        "api_key_masked": _mask(settings.binance_api_key),
        "api_secret_masked": _mask(settings.binance_api_secret),
        "default_taker_fee": settings.default_taker_fee,
        "default_maker_fee": settings.default_maker_fee,
        "default_slippage": settings.default_slippage,
        "paper_initial_balance": settings.paper_initial_balance,
        "max_strategies": settings.max_strategies,
        "max_daily_loss_pct": settings.max_daily_loss_pct,
    }


# ---------- strategies ---------------------------------------------------


@protected_router.get("/strategies", response_model=list[StrategyOut])
async def list_strategies() -> list[StrategyOut]:
    async with session_factory() as session:
        q = select(Strategy).order_by(desc(Strategy.created_at))
        rows = (await session.execute(q)).scalars().all()
    return [StrategyOut(**r.to_dict()) for r in rows]


@protected_router.post("/strategies", response_model=StrategyOut, status_code=201)
async def create_strategy(payload: StrategyCreate) -> StrategyOut:
    if not await risk.enforce_max_strategies():
        raise HTTPException(status_code=400, detail="Max strategies reached")
    if payload.mode == "live" and not settings.is_live_credentials_configured:
        raise HTTPException(
            status_code=400,
            detail="Live mode requires BINANCE_API_KEY/SECRET in .env",
        )
    AdvancedGridStrategy.validate_bounds(
        payload.params.lower_price, payload.params.upper_price
    )
    params_dict = payload.params.model_dump()
    params_dict.update(
        {"symbol": payload.symbol, "market": payload.market, "mode": payload.mode}
    )
    async with session_factory() as session:
        strat = Strategy(
            name=payload.name,
            symbol=payload.symbol,
            market=payload.market,
            mode=payload.mode,
            status="pending",
            params=params_dict,
        )
        session.add(strat)
        await session.commit()
        await session.refresh(strat)
        out = strat.to_dict()
    await ws_hub.broadcast("strategy.update", {"id": out["id"]})
    return StrategyOut(**out)


@protected_router.get("/strategies/{strategy_id}", response_model=StrategyOut)
async def get_strategy(strategy_id: int) -> StrategyOut:
    async with session_factory() as session:
        strat = await session.get(Strategy, strategy_id)
        if strat is None:
            raise HTTPException(404, "Strategy not found")
        return StrategyOut(**strat.to_dict())


@protected_router.post("/strategies/{strategy_id}/action")
async def strategy_action(strategy_id: int, body: StrategyAction) -> dict:
    async with session_factory() as session:
        strat = await session.get(Strategy, strategy_id)
        if strat is None:
            raise HTTPException(404, "Strategy not found")

    if body.action == "start":
        await manager.start(strategy_id)
    elif body.action == "pause":
        await manager.pause(strategy_id)
    elif body.action == "resume":
        await manager.resume(strategy_id)
    elif body.action == "stop":
        await manager.stop(strategy_id, liquidate=body.liquidate)
    else:
        raise HTTPException(400, "Unknown action")
    return {"ok": True}


@protected_router.delete("/strategies/{strategy_id}")
async def delete_strategy(strategy_id: int, liquidate: bool = False) -> dict:
    await manager.stop(strategy_id, liquidate=liquidate)
    async with session_factory() as session:
        strat = await session.get(Strategy, strategy_id)
        if strat is not None:
            await session.delete(strat)
            await session.commit()
    await ws_hub.broadcast("strategy.deleted", {"id": strategy_id})
    return {"ok": True}


# ---------- child resources ---------------------------------------------


@protected_router.get("/strategies/{strategy_id}/orders")
async def list_orders(strategy_id: int, limit: int = Query(200, le=1000)) -> list[dict]:
    async with session_factory() as session:
        q = (
            select(Order)
            .where(Order.strategy_id == strategy_id)
            .order_by(desc(Order.created_at))
            .limit(limit)
        )
        rows = (await session.execute(q)).scalars().all()
    return [r.to_dict() for r in rows]


@protected_router.get("/strategies/{strategy_id}/fills")
async def list_fills(strategy_id: int, limit: int = Query(200, le=1000)) -> list[dict]:
    async with session_factory() as session:
        q = (
            select(Fill)
            .where(Fill.strategy_id == strategy_id)
            .order_by(desc(Fill.created_at))
            .limit(limit)
        )
        rows = (await session.execute(q)).scalars().all()
    return [r.to_dict() for r in rows]


@protected_router.get("/strategies/{strategy_id}/grid-levels")
async def list_grid_levels(strategy_id: int) -> list[dict]:
    async with session_factory() as session:
        q = select(GridLevel).where(GridLevel.strategy_id == strategy_id)
        rows = (await session.execute(q)).scalars().all()
    return [r.to_dict() for r in rows]


@protected_router.get("/strategies/{strategy_id}/pnl")
async def list_pnl(strategy_id: int, limit: int = Query(500, le=5000)) -> list[dict]:
    async with session_factory() as session:
        q = (
            select(PnLSnapshot)
            .where(PnLSnapshot.strategy_id == strategy_id)
            .order_by(PnLSnapshot.created_at)
            .limit(limit)
        )
        rows = (await session.execute(q)).scalars().all()
    return [r.to_dict() for r in rows]


@protected_router.get("/strategies/{strategy_id}/logs")
async def list_logs(strategy_id: int, limit: int = Query(200, le=2000)) -> list[dict]:
    async with session_factory() as session:
        q = (
            select(StrategyLog)
            .where(StrategyLog.strategy_id == strategy_id)
            .order_by(desc(StrategyLog.created_at))
            .limit(limit)
        )
        rows = (await session.execute(q)).scalars().all()
    return [r.to_dict() for r in rows]


@protected_router.post("/strategies/{strategy_id}/backtest")
async def strategy_backtest(strategy_id: int, body: StrategyBacktestIn) -> dict:
    """Replay grid logic on historical closes (paper fills); optional OOS + Monte Carlo."""
    async with session_factory() as session:
        strat = await session.get(Strategy, strategy_id)
        if strat is None:
            raise HTTPException(404, "Strategy not found")
        symbol = strat.symbol
        market = strat.market
        params_dict = dict(strat.params or {})
        params_dict.setdefault("symbol", symbol)
        params_dict.setdefault("market", market)
        params_dict.setdefault("mode", "paper")
        params = GridParams.from_dict(params_dict)

    AdvancedGridStrategy.validate_bounds(params.lower_price, params.upper_price)

    since_ms = since_ms_days_ago(body.since_days)
    _ts, closes = await fetch_ohlcv_closes(
        symbol,
        market,  # type: ignore[arg-type]
        body.timeframe,
        since_ms=since_ms,
        limit=2000,
    )
    if len(closes) < 5:
        raise HTTPException(
            400,
            "Insufficient OHLCV data for this symbol/timeframe — try more since_days or 1h/4h.",
        )

    bundle = await run_strategy_backtest_bundle(
        symbol=symbol,
        market=market,  # type: ignore[arg-type]
        params=params,
        closes=closes,
        train_ratio=body.train_ratio,
        monte_carlo_runs=body.monte_carlo_runs,
        monte_carlo_block=body.monte_carlo_block,
        random_seed=body.random_seed,
    )
    bundle["meta"] = {
        "strategy_id": strategy_id,
        "symbol": symbol,
        "market": market,
        "timeframe": body.timeframe,
        "since_days": body.since_days,
        "bars_used": len(closes),
        "train_ratio": body.train_ratio,
        "monte_carlo_runs": body.monte_carlo_runs,
        "monte_carlo_block": body.monte_carlo_block,
    }
    return bundle


@protected_router.get("/market/price")
async def market_price(market: str, symbol: str) -> dict:
    price = await market_hub.resolve_price(market, symbol)
    return {"market": market, "symbol": symbol, "price": price}


async def _cryptopulse_status_payload() -> dict:
    await load_cryptopulse_state(settings)
    st = get_state()
    lpa = get_last_polled_at()
    return {
        "enabled": st.enabled,
        "dry_run": st.dry_run,
        "paused": st.paused,
        "state_updated_at": st.updated_at.isoformat() if st.updated_at else None,
        "state_table": "cryptopulse_settings",
        "task_running": is_task_running(),
        "symbol": st.symbol,
        "margin_usdt": st.margin_usdt,
        "leverage": st.leverage,
        "stop_pct": st.stop_pct,
        "take_pct": st.take_pct,
        "poll_sec": st.poll_sec,
        "last_polled_at": lpa.isoformat() if lpa else None,
        "pnl_log_path": settings.cryptopulse_pnl_log_path,
        "telegram_configured": bool(
            (settings.telegram_bot_token or "").strip()
            and (settings.telegram_chat_id or "").strip()
        ),
        "binance_env": settings.binance_env,
        "live_credentials_configured": settings.is_live_credentials_configured,
    }


@protected_router.get("/cryptopulse/status")
async def cryptopulse_status() -> dict:
    """CryptoPulse Agent 狀態與 .env 參數快照（不含密鑰）。"""
    return await _cryptopulse_status_payload()


@protected_router.post("/cryptopulse/config")
async def cryptopulse_config(body: CryptoPulseConfigIn) -> dict:
    """更新執行開關／乾跑／暫停，並持久化至資料庫。"""
    await load_cryptopulse_state(settings)
    await update_cryptopulse_state(
        settings,
        enabled=body.enabled,
        dry_run=body.dry_run,
        paused=body.paused,
        symbol=body.symbol,
        margin_usdt=body.margin_usdt,
        leverage=body.leverage,
        stop_pct=body.stop_pct,
        take_pct=body.take_pct,
        poll_sec=body.poll_sec,
    )
    st = get_state()
    if st.enabled:
        await start_cryptopulse()
    else:
        await stop_cryptopulse()
    return await _cryptopulse_status_payload()


@protected_router.get("/cryptopulse/logs")
async def cryptopulse_logs(limit: int = Query(100, ge=1, le=500)) -> list[dict]:
    """回傳最新 N 筆結構化事件紀錄（由新到舊）。"""
    async with session_factory() as session:
        q = (
            select(CryptoPulseLog)
            .order_by(desc(CryptoPulseLog.created_at))
            .limit(limit)
        )
        rows = (await session.execute(q)).scalars().all()
    return [r.to_dict() for r in rows]


# ---------- websocket ----------------------------------------------------


@public_router.websocket("/ws")
async def websocket_endpoint(ws: WebSocket, token: str | None = Query(None)) -> None:
    if settings.auth_enabled:
        if not token:
            await ws.close(code=1008)
            return
        try:
            verify_access_token(token)
        except ValueError:
            await ws.close(code=1008)
            return
    await ws_hub.register(ws)
    try:
        while True:
            # we ignore messages from the client for now – this channel is
            # server -> client push.  Receiving keeps the socket alive.
            await ws.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        await ws_hub.unregister(ws)
