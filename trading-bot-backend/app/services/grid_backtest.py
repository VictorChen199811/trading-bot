"""Historical replay backtest for grid strategies (paper fills).

Supports:
* Full-sample replay on OHLCV close prices
* Walk-forward / out-of-sample split on the same timeline
* Monte Carlo: block bootstrap of log-returns to generate synthetic paths
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass
from typing import Literal, cast

from app.config import settings
from app.exchanges.base import OrderRequest
from app.exchanges.paper import PaperExchange
from app.strategies.base import GridParams
from app.strategies.grid_advanced import AdvancedGridStrategy


@dataclass
class BacktestRunMetrics:
    """Metrics for one replay on a close-price path."""

    bars: int
    fills: int
    initial_equity: float
    final_equity: float
    realized_pnl: float
    unrealized_pnl_end: float
    total_return_pct: float
    max_drawdown_pct: float
    stopped_reason: str | None


async def _equity_async(client: PaperExchange, strategy: AdvancedGridStrategy, price: float) -> float:
    bal = await client.get_balance()
    return bal + strategy.unrealized_pnl(price)


async def _liquidate(
    client: PaperExchange,
    strategy: AdvancedGridStrategy,
    symbol: str,
    market: Literal["spot", "futures"],
) -> None:
    await client.cancel_all(symbol)
    pos = strategy.state.position
    if abs(pos) <= 1e-12:
        return
    await client.place_order(
        OrderRequest(
            symbol=symbol,
            side="sell" if pos > 0 else "buy",
            type="market",
            quantity=abs(pos),
            reduce_only=(market == "futures"),
        )
    )


def _clone_params(params: GridParams) -> GridParams:
    return GridParams.from_dict(params.to_dict())


async def run_grid_backtest(
    *,
    symbol: str,
    market: Literal["spot", "futures"],
    params: GridParams,
    closes: list[float],
) -> BacktestRunMetrics:
    """Replay `closes` in order; each bar uses the close as the mark price."""
    work = _clone_params(params)
    if not closes:
        return BacktestRunMetrics(
            bars=0,
            fills=0,
            initial_equity=0.0,
            final_equity=0.0,
            realized_pnl=0.0,
            unrealized_pnl_end=0.0,
            total_return_pct=0.0,
            max_drawdown_pct=0.0,
            stopped_reason="no-data",
        )

    init_bal = work.initial_balance or settings.paper_initial_balance
    client = PaperExchange(market=market, initial_balance=init_bal)
    await client.connect()
    strategy = AdvancedGridStrategy(work)
    order_side: dict[str, str] = {}

    levels = strategy.build_levels()
    for lv in levels:
        req = OrderRequest(
            symbol=symbol,
            side=lv.side,
            type="limit",
            price=lv.price,
            quantity=lv.size,
        )
        res = await client.place_order(req)
        if res.status == "new":
            order_side[res.exchange_order_id] = lv.side

    initial_equity = await _equity_async(client, strategy, closes[0])
    peak = initial_equity
    max_dd = 0.0
    stopped: str | None = None

    for price in closes:
        results = await client.on_price_tick(symbol, price)
        for r in results:
            if r.status != "filled":
                continue
            side = cast(
                Literal["buy", "sell"],
                order_side.pop(r.exchange_order_id, "buy"),
            )
            for act in strategy.on_fill(r.avg_price, side, r.filled_qty):
                if act.kind == "place" and act.level is not None:
                    lv = act.level
                    res2 = await client.place_order(
                        OrderRequest(
                            symbol=symbol,
                            side=lv.side,
                            type="limit",
                            price=lv.price,
                            quantity=lv.size,
                        )
                    )
                    if res2.status == "new":
                        order_side[res2.exchange_order_id] = lv.side

        for act in strategy.on_price(price):
            if act.kind == "clear":
                stopped = act.reason or "clear"
                await _liquidate(client, strategy, symbol, market)
                break
            if act.kind == "shift" and act.new_bounds is not None:
                await client.cancel_all(symbol)
                work.lower_price, work.upper_price = act.new_bounds
                strategy = AdvancedGridStrategy(work)
                order_side.clear()
                for lv in strategy.build_levels():
                    res3 = await client.place_order(
                        OrderRequest(
                            symbol=symbol,
                            side=lv.side,
                            type="limit",
                            price=lv.price,
                            quantity=lv.size,
                        )
                    )
                    if res3.status == "new":
                        order_side[res3.exchange_order_id] = lv.side
        if stopped:
            break

        eq = await _equity_async(client, strategy, price)
        if eq > peak:
            peak = eq
        if peak > 0:
            dd = (peak - eq) / peak
            max_dd = max(max_dd, dd)

        trail = strategy.check_trailing(initial_equity, eq)
        if trail is not None:
            stopped = trail.reason or "trailing"
            await _liquidate(client, strategy, symbol, market)
            break

    end_price = closes[-1]
    final_eq = await _equity_async(client, strategy, end_price)
    ret_pct = ((final_eq - initial_equity) / initial_equity * 100) if initial_equity > 0 else 0.0

    await client.close()
    return BacktestRunMetrics(
        bars=len(closes),
        fills=strategy.state.fills,
        initial_equity=initial_equity,
        final_equity=final_eq,
        realized_pnl=strategy.state.realized_pnl,
        unrealized_pnl_end=strategy.unrealized_pnl(end_price),
        total_return_pct=ret_pct,
        max_drawdown_pct=max_dd * 100,
        stopped_reason=stopped,
    )


def log_returns_from_closes(closes: list[float]) -> list[float]:
    out: list[float] = []
    for i in range(1, len(closes)):
        a, b = closes[i - 1], closes[i]
        if a <= 0 or b <= 0:
            out.append(0.0)
        else:
            out.append(math.log(b / a))
    return out


def closes_from_log_returns(first_close: float, rets: list[float]) -> list[float]:
    p = first_close
    out = [p]
    for r in rets:
        p = p * math.exp(r)
        out.append(p)
    return out


def block_bootstrap_returns(
    returns: list[float],
    *,
    block_size: int,
    rng: random.Random,
) -> list[float]:
    """Resample `returns` to the same length using random contiguous blocks."""
    if not returns:
        return []
    m = len(returns)
    b = max(1, min(block_size, m))
    out: list[float] = []
    while len(out) < m:
        start = rng.randint(0, m - b)
        out.extend(returns[start : start + b])
    return out[:m]


def _metrics_to_dict(m: BacktestRunMetrics) -> dict:
    return {
        "bars": m.bars,
        "fills": m.fills,
        "initial_equity": round(m.initial_equity, 8),
        "final_equity": round(m.final_equity, 8),
        "realized_pnl": round(m.realized_pnl, 8),
        "unrealized_pnl_end": round(m.unrealized_pnl_end, 8),
        "total_return_pct": round(m.total_return_pct, 4),
        "max_drawdown_pct": round(m.max_drawdown_pct, 4),
        "stopped_reason": m.stopped_reason,
    }


def _percentile(sorted_vals: list[float], q: float) -> float:
    if not sorted_vals:
        return 0.0
    idx = min(len(sorted_vals) - 1, max(0, int(q * (len(sorted_vals) - 1))))
    return sorted_vals[idx]


async def run_strategy_backtest_bundle(
    *,
    symbol: str,
    market: Literal["spot", "futures"],
    params: GridParams,
    closes: list[float],
    train_ratio: float,
    monte_carlo_runs: int,
    monte_carlo_block: int,
    random_seed: int | None,
) -> dict:
    """Full sample + OOS split + optional Monte Carlo distribution."""
    base = _clone_params(params)
    full = await run_grid_backtest(symbol=symbol, market=market, params=base, closes=closes)

    oos_in: BacktestRunMetrics | None = None
    oos_out: BacktestRunMetrics | None = None
    split_idx = 0
    if len(closes) >= 4 and 0.05 <= train_ratio <= 0.95:
        split_idx = max(2, min(len(closes) - 2, int(len(closes) * train_ratio)))
        oos_in = await run_grid_backtest(
            symbol=symbol, market=market, params=_clone_params(base), closes=closes[:split_idx]
        )
        oos_out = await run_grid_backtest(
            symbol=symbol, market=market, params=_clone_params(base), closes=closes[split_idx:]
        )

    mc_summary: dict | None = None
    if monte_carlo_runs > 0 and len(closes) >= 10:
        rng = random.Random(random_seed)
        rets = log_returns_from_closes(closes)
        first = closes[0]
        returns_pct: list[float] = []
        for _ in range(monte_carlo_runs):
            synth_rets = block_bootstrap_returns(rets, block_size=monte_carlo_block, rng=rng)
            path = closes_from_log_returns(first, synth_rets)
            m = await run_grid_backtest(
                symbol=symbol, market=market, params=_clone_params(base), closes=path
            )
            returns_pct.append(m.total_return_pct)
        returns_pct.sort()
        mc_summary = {
            "runs": monte_carlo_runs,
            "block_size": monte_carlo_block,
            "total_return_pct_mean": round(sum(returns_pct) / len(returns_pct), 4),
            "total_return_pct_std": round(
                (sum((x - sum(returns_pct) / len(returns_pct)) ** 2 for x in returns_pct) / len(returns_pct))
                ** 0.5,
                4,
            )
            if returns_pct
            else 0.0,
            "total_return_pct_p5": round(_percentile(returns_pct, 0.05), 4),
            "total_return_pct_p50": round(_percentile(returns_pct, 0.5), 4),
            "total_return_pct_p95": round(_percentile(returns_pct, 0.95), 4),
        }

    out: dict = {
        "full_sample": _metrics_to_dict(full),
        "out_of_sample": None,
    }
    if oos_in is not None and oos_out is not None:
        out["out_of_sample"] = {
            "split_bar_index": split_idx,
            "train_bars": split_idx,
            "test_bars": len(closes) - split_idx,
            "in_sample": _metrics_to_dict(oos_in),
            "out_of_sample_run": _metrics_to_dict(oos_out),
        }
    if mc_summary is not None:
        out["monte_carlo"] = mc_summary
    return out
