"""Tests for historical grid replay (no network)."""

from __future__ import annotations

import pytest

from app.services.grid_backtest import (
    block_bootstrap_returns,
    closes_from_log_returns,
    log_returns_from_closes,
    run_grid_backtest,
    run_strategy_backtest_bundle,
)
from app.strategies.base import GridParams


def _sawtooth_crosses_grid() -> list[float]:
    """Explicit path crossing buy limits below mid=100 (95,97,99 for 95–105 / 6 grids)."""
    down = [102.0, 101.0, 100.0, 99.0, 98.0, 97.0, 96.0, 95.5, 95.2]
    up = [95.5, 96.0, 97.0, 98.0, 99.0, 100.0, 101.0, 102.0]
    return (down + up) * 6


@pytest.mark.asyncio
async def test_run_grid_backtest_generates_fills() -> None:
    params = GridParams(
        symbol="BTC/USDT",
        market="futures",
        mode="paper",
        lower_price=95.0,
        upper_price=105.0,
        grid_count=6,
        grid_type="arithmetic",
        infinite=False,
        quote_per_grid=80.0,
        leverage=1,
        direction="long",
        trailing_stop_pct=None,
        take_profit_pct=None,
        stop_loss_price=None,
        take_profit_price=None,
        auto_shift=False,
        shift_trigger_pct=0.1,
        initial_balance=10_000.0,
    )
    closes = _sawtooth_crosses_grid()
    m = await run_grid_backtest(
        symbol="BTC/USDT",
        market="futures",
        params=params,
        closes=closes,
    )
    assert m.bars == len(closes)
    assert m.fills >= 2
    assert m.initial_equity > 0


def test_log_returns_round_trip_length() -> None:
    closes = [100.0, 101.0, 99.5, 102.0]
    r = log_returns_from_closes(closes)
    assert len(r) == 3
    back = closes_from_log_returns(closes[0], r)
    assert len(back) == len(closes)
    assert back[-1] == pytest.approx(closes[-1], rel=1e-9)


def test_block_bootstrap_same_length() -> None:
    import random

    rng = random.Random(1)
    rets = [0.01, -0.005, 0.002, -0.001, 0.008, -0.003]
    b = block_bootstrap_returns(rets, block_size=2, rng=rng)
    assert len(b) == len(rets)


@pytest.mark.asyncio
async def test_bundle_monte_carlo_deterministic_seed() -> None:
    params = GridParams(
        symbol="BTC/USDT",
        market="futures",
        mode="paper",
        lower_price=98.0,
        upper_price=102.0,
        grid_count=5,
        quote_per_grid=100.0,
        leverage=1,
        direction="long",
        initial_balance=50_000.0,
    )
    closes = _sawtooth_crosses_grid()[:40]
    a = await run_strategy_backtest_bundle(
        symbol="BTC/USDT",
        market="futures",
        params=params,
        closes=closes,
        train_ratio=0.6,
        monte_carlo_runs=8,
        monte_carlo_block=4,
        random_seed=42,
    )
    b = await run_strategy_backtest_bundle(
        symbol="BTC/USDT",
        market="futures",
        params=params,
        closes=closes,
        train_ratio=0.6,
        monte_carlo_runs=8,
        monte_carlo_block=4,
        random_seed=42,
    )
    assert a["monte_carlo"] == b["monte_carlo"]
    assert a["out_of_sample"] is not None
