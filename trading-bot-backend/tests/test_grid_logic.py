"""Pure-logic tests for the advanced grid strategy.

These run without a DB or exchange – they verify price level generation,
counter-order routing and dynamic shift triggers.
"""

from __future__ import annotations

from app.strategies.base import GridParams
from app.strategies.grid_advanced import AdvancedGridStrategy


def _params(**overrides) -> GridParams:
    base = dict(
        symbol="BTC/USDT",
        market="spot",
        mode="paper",
        lower_price=100.0,
        upper_price=200.0,
        grid_count=11,
        grid_type="arithmetic",
        infinite=False,
        quote_per_grid=10.0,
        leverage=1,
        direction="long",
        trailing_stop_pct=None,
        take_profit_pct=None,
        stop_loss_price=None,
        take_profit_price=None,
        auto_shift=False,
        shift_trigger_pct=0.1,
        initial_balance=1000.0,
    )
    base.update(overrides)
    return GridParams(**base)


def test_arithmetic_levels_span_full_range():
    strat = AdvancedGridStrategy(_params(grid_count=11))
    strat.build_levels()
    prices = strat.state.grid_prices
    assert prices[0] == 100.0
    assert prices[-1] == 200.0
    assert len(prices) == 11


def test_geometric_levels_ratio_constant():
    strat = AdvancedGridStrategy(
        _params(grid_type="geometric", lower_price=100, upper_price=1000, grid_count=5)
    )
    strat.build_levels()
    prices = strat.state.grid_prices
    ratios = [prices[i + 1] / prices[i] for i in range(len(prices) - 1)]
    assert all(abs(r - ratios[0]) < 1e-6 for r in ratios)


def test_counter_order_placed_after_buy_fill():
    strat = AdvancedGridStrategy(_params())
    strat.build_levels()
    # simulate a buy fill at 140 → should place a sell at 150 (next arithmetic step)
    actions = strat.on_fill(140.0, "buy", 0.1)
    place = [a for a in actions if a.kind == "place"]
    assert place, "expected a counter place action"
    assert place[0].level is not None
    assert place[0].level.side == "sell"
    assert place[0].level.price > 140.0


def test_shift_signal_fires_on_breakout():
    strat = AdvancedGridStrategy(
        _params(auto_shift=True, shift_trigger_pct=0.1)
    )
    strat.build_levels()
    actions = strat.on_price(250.0)  # well above upper bound
    assert any(a.kind == "shift" for a in actions)


def test_trailing_stop_triggers_clear():
    strat = AdvancedGridStrategy(_params(trailing_stop_pct=0.05))
    strat.build_levels()
    clear = strat.check_trailing(equity_start=1000.0, equity_now=940.0)
    assert clear is not None
    assert clear.kind == "clear"
