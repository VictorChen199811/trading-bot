"""Min-notional helpers (no network)."""

from __future__ import annotations

from app.exchanges.binance_spot import _min_cost_from_market


def test_min_cost_from_ccxt_limits() -> None:
    m: dict = {"limits": {"cost": {"min": 5.0}}, "info": {}}
    assert _min_cost_from_market(m) == 5.0


def test_min_cost_from_binance_filter() -> None:
    m: dict = {
        "limits": {},
        "info": {"filters": [{"filterType": "MIN_NOTIONAL", "notional": "20"}]},
    }
    assert _min_cost_from_market(m) == 20.0
