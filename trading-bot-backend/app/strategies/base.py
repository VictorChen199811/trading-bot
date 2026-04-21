"""Strategy base + parameter schema."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Literal


@dataclass
class GridParams:
    symbol: str
    market: Literal["spot", "futures"]
    mode: Literal["live", "paper"]

    # Grid geometry
    lower_price: float
    upper_price: float
    grid_count: int = 20
    grid_type: Literal["arithmetic", "geometric"] = "arithmetic"
    # 'infinite' -> no upper bound, strategy keeps adding sell levels above
    infinite: bool = False

    # Sizing
    quote_per_grid: float = 50.0  # how much quote currency to deploy on each grid
    leverage: int = 1  # futures only

    # Direction (futures only: long | short | both; spot is always 'long')
    direction: Literal["long", "short", "both"] = "long"

    # Risk controls
    trailing_stop_pct: float | None = None  # e.g. 0.05 -> close all at -5% equity
    take_profit_pct: float | None = None  # e.g. 0.2 -> close all at +20% equity
    stop_loss_price: float | None = None
    take_profit_price: float | None = None

    # Dynamic re-centering: when price breaks the band by >= shift_trigger_pct
    # of the band width, shift bounds so current price sits back in range.
    auto_shift: bool = False
    shift_trigger_pct: float = 0.1

    # Extra knobs
    initial_balance: float | None = None  # paper only
    extra: dict = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: dict) -> GridParams:
        return cls(**{k: v for k, v in data.items() if k in cls.__dataclass_fields__})

    def to_dict(self) -> dict:
        return {k: getattr(self, k) for k in self.__dataclass_fields__}


class StrategyBase(ABC):
    """Marker base class – kept light so plug-in strategies can subclass later."""

    @abstractmethod
    def build_levels(self) -> list: ...
