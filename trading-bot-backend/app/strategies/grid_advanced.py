"""Advanced grid strategy – pure logic (no I/O).

Responsible for:

* Generating an initial set of grid levels (arithmetic / geometric / infinite).
* Deciding, given a fill, which counter order should be placed next.
* Emitting a "shift" signal when price breaks out and auto_shift is enabled.
* Emitting a "clear" signal when trailing stop / take profit is hit.

The runner layer wires this logic into an actual exchange.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Literal

from app.strategies.base import GridParams, StrategyBase


@dataclass
class GridLevelDef:
    price: float
    side: Literal["buy", "sell"]
    size: float


@dataclass
class GridAction:
    """A single action the runner should carry out."""

    kind: Literal["place", "cancel", "shift", "clear", "noop"]
    level: GridLevelDef | None = None
    cancel_id: str | None = None
    new_bounds: tuple[float, float] | None = None
    reason: str | None = None


@dataclass
class GridState:
    # active levels indexed by price (rounded) -> GridLevelDef
    levels: dict[float, GridLevelDef] = field(default_factory=dict)
    # actual grid price list (sorted low -> high)
    grid_prices: list[float] = field(default_factory=list)
    # position book-keeping: net base qty (futures) or long qty (spot)
    position: float = 0.0
    avg_entry: float = 0.0
    realized_pnl: float = 0.0
    fills: int = 0


class AdvancedGridStrategy(StrategyBase):
    """Grid strategy with arithmetic/geometric/infinite modes and dynamic bounds."""

    def __init__(self, params: GridParams) -> None:
        self.p = params
        self.state = GridState()

    # ------------------------------------------------------------ level generation

    def build_levels(self) -> list[GridLevelDef]:
        prices = self._grid_price_list()
        self.state.grid_prices = prices

        # Sizing per grid (in base units).  We use quote_per_grid / price.
        levels: list[GridLevelDef] = []
        if self.p.direction in ("long", "both"):
            # buy levels below last traded price (or mid)
            mid = (self.p.lower_price + self.p.upper_price) / 2
            for price in prices:
                if price < mid:
                    size = self.p.quote_per_grid / price
                    levels.append(GridLevelDef(price=price, side="buy", size=size))
        if self.p.direction in ("short", "both") and self.p.market == "futures":
            mid = (self.p.lower_price + self.p.upper_price) / 2
            for price in prices:
                if price > mid:
                    size = self.p.quote_per_grid / price
                    levels.append(GridLevelDef(price=price, side="sell", size=size))
        # For spot 'long' (default) we still want sell orders above mid to take profit
        # when the initial purchase(s) happen near mid.  These are seeded lazily
        # after the first buy fill, so nothing else to do here.
        self.state.levels = {round(lv.price, 10): lv for lv in levels}
        return levels

    def _grid_price_list(self) -> list[float]:
        count = max(2, int(self.p.grid_count))
        lo = float(self.p.lower_price)
        hi = float(self.p.upper_price) if not self.p.infinite else float(self.p.upper_price)
        if hi <= lo:
            raise ValueError("upper_price must be > lower_price")

        if self.p.grid_type == "geometric":
            ratio = (hi / lo) ** (1 / (count - 1))
            return [round(lo * (ratio ** i), 10) for i in range(count)]
        # arithmetic
        step = (hi - lo) / (count - 1)
        return [round(lo + i * step, 10) for i in range(count)]

    # ------------------------------------------------------------ reactions

    def on_fill(
        self,
        fill_price: float,
        fill_side: Literal["buy", "sell"],
        fill_qty: float,
    ) -> list[GridAction]:
        """After a fill, decide what counter order (if any) to place next."""
        actions: list[GridAction] = []
        self.state.fills += 1

        # Update position + realized pnl (netting).
        prev_pos = self.state.position
        signed = fill_qty if fill_side == "buy" else -fill_qty
        new_pos = prev_pos + signed

        if prev_pos == 0 or (prev_pos > 0 and signed > 0) or (prev_pos < 0 and signed < 0):
            # opening / adding
            self.state.avg_entry = (
                (self.state.avg_entry * abs(prev_pos) + fill_price * abs(signed)) / abs(new_pos)
                if new_pos != 0
                else 0.0
            )
        else:
            closed = min(abs(prev_pos), abs(signed))
            pnl = (
                (fill_price - self.state.avg_entry) * closed
                if prev_pos > 0
                else (self.state.avg_entry - fill_price) * closed
            )
            self.state.realized_pnl += pnl
            if abs(new_pos) < 1e-12:
                new_pos = 0.0
                self.state.avg_entry = 0.0
        self.state.position = new_pos

        # Remove the filled level from the active set.
        key = round(fill_price, 10)
        self.state.levels.pop(key, None)

        # Place the opposite-side counter order at the next grid price.
        counter_price = self._next_counter_price(fill_price, fill_side)
        if counter_price is not None:
            counter_side: Literal["buy", "sell"] = "sell" if fill_side == "buy" else "buy"
            level = GridLevelDef(
                price=counter_price,
                side=counter_side,
                size=fill_qty,
            )
            self.state.levels[round(counter_price, 10)] = level
            actions.append(GridAction(kind="place", level=level, reason="grid-counter"))

        # Infinite grid: when we fill the highest sell / lowest buy, extend.
        if self.p.infinite:
            if fill_side == "sell" and fill_price >= max(self.state.grid_prices):
                self._extend_up()
                actions.append(GridAction(kind="noop", reason="grid-extended-up"))
            elif fill_side == "buy" and fill_price <= min(self.state.grid_prices):
                self._extend_down()
                actions.append(GridAction(kind="noop", reason="grid-extended-down"))

        return actions

    def on_price(self, price: float) -> list[GridAction]:
        """React to a price tick (outside of fills) – bound checks & risk."""
        actions: list[GridAction] = []

        # Hard stop/take-profit prices
        if self.p.stop_loss_price is not None and price <= self.p.stop_loss_price:
            actions.append(GridAction(kind="clear", reason="stop-loss-price"))
        if self.p.take_profit_price is not None and price >= self.p.take_profit_price:
            actions.append(GridAction(kind="clear", reason="take-profit-price"))

        # Dynamic re-centre
        if self.p.auto_shift and self.state.grid_prices:
            lo = min(self.state.grid_prices)
            hi = max(self.state.grid_prices)
            band = hi - lo
            trig = band * self.p.shift_trigger_pct
            if price > hi + trig:
                new_lo = lo + band * self.p.shift_trigger_pct
                new_hi = hi + band * self.p.shift_trigger_pct
                actions.append(
                    GridAction(
                        kind="shift", new_bounds=(new_lo, new_hi), reason="price-above-band"
                    )
                )
            elif price < lo - trig:
                new_lo = lo - band * self.p.shift_trigger_pct
                new_hi = hi - band * self.p.shift_trigger_pct
                actions.append(
                    GridAction(
                        kind="shift", new_bounds=(new_lo, new_hi), reason="price-below-band"
                    )
                )

        return actions

    def check_trailing(self, equity_start: float, equity_now: float) -> GridAction | None:
        if equity_start <= 0:
            return None
        pct = (equity_now - equity_start) / equity_start
        if self.p.trailing_stop_pct is not None and pct <= -abs(self.p.trailing_stop_pct):
            return GridAction(kind="clear", reason="trailing-stop")
        if self.p.take_profit_pct is not None and pct >= abs(self.p.take_profit_pct):
            return GridAction(kind="clear", reason="take-profit")
        return None

    # ------------------------------------------------------------ helpers

    def _next_counter_price(self, fill_price: float, side: str) -> float | None:
        prices = self.state.grid_prices
        if not prices:
            return None
        if side == "buy":
            higher = [p for p in prices if p > fill_price + 1e-12]
            return min(higher) if higher else None
        lower = [p for p in prices if p < fill_price - 1e-12]
        return max(lower) if lower else None

    def _extend_up(self, extra: int = 5) -> None:
        prices = self.state.grid_prices
        if len(prices) < 2:
            return
        if self.p.grid_type == "geometric":
            ratio = prices[-1] / prices[-2]
            for _ in range(extra):
                prices.append(round(prices[-1] * ratio, 10))
        else:
            step = prices[-1] - prices[-2]
            for _ in range(extra):
                prices.append(round(prices[-1] + step, 10))

    def _extend_down(self, extra: int = 5) -> None:
        prices = self.state.grid_prices
        if len(prices) < 2:
            return
        if self.p.grid_type == "geometric":
            ratio = prices[1] / prices[0]
            for _ in range(extra):
                prices.insert(0, round(prices[0] / ratio, 10))
        else:
            step = prices[1] - prices[0]
            for _ in range(extra):
                prices.insert(0, round(prices[0] - step, 10))

    # ------------------------------------------------------------ utility

    def unrealized_pnl(self, price: float) -> float:
        if self.state.position == 0 or self.state.avg_entry == 0:
            return 0.0
        diff = price - self.state.avg_entry
        return diff * self.state.position if self.state.position > 0 else diff * self.state.position

    def equity(self, price: float, quote_balance: float) -> float:
        return quote_balance + self.unrealized_pnl(price) + self.state.position * (
            0 if self.p.market == "futures" else price
        ) * 0  # spot equity already reflected via quote/base balances elsewhere

    @staticmethod
    def validate_bounds(lower: float, upper: float) -> None:
        if lower <= 0 or upper <= 0:
            raise ValueError("prices must be > 0")
        if upper <= lower:
            raise ValueError("upper_price must exceed lower_price")
        if math.isinf(lower) or math.isinf(upper):
            raise ValueError("prices must be finite")
