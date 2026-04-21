"""Pydantic DTO schemas for the REST API."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator


class GridParamsIn(BaseModel):
    lower_price: float = Field(gt=0)
    upper_price: float = Field(gt=0)
    grid_count: int = Field(default=20, ge=2, le=500)
    grid_type: Literal["arithmetic", "geometric"] = "arithmetic"
    infinite: bool = False
    quote_per_grid: float = Field(default=50, gt=0)
    leverage: int = Field(default=1, ge=1, le=125)
    direction: Literal["long", "short", "both"] = "long"
    trailing_stop_pct: float | None = Field(default=None, ge=0, le=1)
    take_profit_pct: float | None = Field(default=None, ge=0, le=10)
    stop_loss_price: float | None = Field(default=None, gt=0)
    take_profit_price: float | None = Field(default=None, gt=0)
    auto_shift: bool = False
    shift_trigger_pct: float = Field(default=0.1, gt=0, le=1)
    initial_balance: float | None = Field(default=None, gt=0)

    @field_validator("upper_price")
    @classmethod
    def _upper_gt_lower(cls, v, info):  # noqa: ANN001
        low = info.data.get("lower_price")
        if low is not None and v <= low:
            raise ValueError("upper_price must be > lower_price")
        return v


class StrategyCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    symbol: str = Field(min_length=1, max_length=40)
    market: Literal["spot", "futures"]
    mode: Literal["paper", "live"] = "paper"
    params: GridParamsIn


class StrategyAction(BaseModel):
    action: Literal["start", "pause", "resume", "stop"]
    liquidate: bool = False


class StrategyOut(BaseModel):
    id: int
    name: str
    symbol: str
    market: str
    mode: str
    status: str
    params: dict
    virtual_balance: float
    base_balance: float
    realized_pnl: float
    unrealized_pnl: float
    last_price: float
    fills_count: int
    last_error: str | None
    created_at: str | None
    started_at: str | None
    stopped_at: str | None


class DashboardLoginIn(BaseModel):
    username: str = Field(min_length=1, max_length=128)
    password: str = Field(min_length=1, max_length=256)


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in_hours: int


class KillSwitchIn(BaseModel):
    on: bool


class SystemStatusOut(BaseModel):
    kill_switch: bool
    running_strategies: int
    total_strategies: int
    live_credentials_configured: bool
    binance_env: str


class CryptoPulseConfigIn(BaseModel):
    """更新 CryptoPulse 執行狀態（未送欄位表示不變）。"""

    enabled: bool | None = None
    dry_run: bool | None = None
    paused: bool | None = None
    symbol: str | None = None
    margin_usdt: float | None = Field(default=None, gt=0)
    leverage: int | None = Field(default=None, ge=1, le=125)
    stop_pct: float | None = Field(default=None, gt=0, lt=1)
    take_pct: float | None = Field(default=None, gt=0, lt=10)
    poll_sec: float | None = Field(default=None, ge=5, le=3600)


class StrategyBacktestIn(BaseModel):
    """Historical replay + optional walk-forward & Monte Carlo (block bootstrap)."""

    timeframe: str = Field(default="1h", min_length=1, max_length=8)
    since_days: int = Field(default=60, ge=1, le=730)
    # 含端點：0.05 / 0.95 可選（先前 gt/lt 會拒絕剛好 0.95）
    train_ratio: float = Field(default=0.7, ge=0.05, le=0.95)
    monte_carlo_runs: int = Field(default=0, ge=0, le=400)
    monte_carlo_block: int = Field(default=24, ge=1, le=500)
    random_seed: int | None = Field(default=None)
