"""CryptoPulse structured event log (replaces flat file logging)."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import Boolean, DateTime, Float, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class CryptoPulseLog(Base):
    __tablename__ = "cryptopulse_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, index=True
    )

    # "info" | "signal" | "trade" | "error"
    event_type: Mapped[str] = mapped_column(String(20), nullable=False)
    symbol: Mapped[str | None] = mapped_column(String(40), nullable=True)
    dry_run: Mapped[bool | None] = mapped_column(Boolean, nullable=True)

    # Signal fields (populated for event_type == "signal")
    signal_detected: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    reason: Mapped[str | None] = mapped_column(String(60), nullable=True)
    close_price: Mapped[float | None] = mapped_column(Float, nullable=True)
    ema20: Mapped[float | None] = mapped_column(Float, nullable=True)
    ema50: Mapped[float | None] = mapped_column(Float, nullable=True)
    rsi14: Mapped[float | None] = mapped_column(Float, nullable=True)

    # Trade fields (populated for event_type == "trade")
    trade_ok: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    avg_entry: Mapped[float | None] = mapped_column(Float, nullable=True)
    amount: Mapped[float | None] = mapped_column(Float, nullable=True)
    bumped_min_notional: Mapped[bool | None] = mapped_column(Boolean, nullable=True)

    message: Mapped[str] = mapped_column(Text, nullable=False, default="")

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "event_type": self.event_type,
            "symbol": self.symbol,
            "dry_run": self.dry_run,
            "signal_detected": self.signal_detected,
            "reason": self.reason,
            "close_price": self.close_price,
            "ema20": self.ema20,
            "ema50": self.ema50,
            "rsi14": self.rsi14,
            "trade_ok": self.trade_ok,
            "avg_entry": self.avg_entry,
            "amount": self.amount,
            "bumped_min_notional": self.bumped_min_notional,
            "message": self.message,
        }
