"""Execution layer – thin façade around exchange clients.

The per-strategy runner talks to the exchange directly through the
unified ``ExchangeClient`` interface, so this module mostly exposes a
``route()`` helper for one-off utilities (manual close, admin scripts,
backfills) that do not need the full runner pipeline.
"""

from .router import execute

__all__ = ["execute"]
