"""CryptoPulse 執行狀態（單例列 id=1）。"""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Float, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class CryptoPulseSettings(Base):
    __tablename__ = "cryptopulse_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    dry_run: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    paused: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )
    symbol: Mapped[str | None] = mapped_column(String(40), nullable=True)
    margin_usdt: Mapped[float | None] = mapped_column(Float, nullable=True)
    leverage: Mapped[int | None] = mapped_column(Integer, nullable=True)
    stop_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    take_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    poll_sec: Mapped[float | None] = mapped_column(Float, nullable=True)
