"""Strategy & GridLevel ORM models."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from typing import TYPE_CHECKING

from sqlalchemy import JSON, DateTime, Float, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base

if TYPE_CHECKING:
    from app.models.fill import Fill
    from app.models.order import Order


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Strategy(Base):
    __tablename__ = "strategies"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(120))
    symbol: Mapped[str] = mapped_column(String(40), index=True)
    # spot | futures
    market: Mapped[str] = mapped_column(String(20))
    # live | paper
    mode: Mapped[str] = mapped_column(String(10), default="paper")
    # pending | running | paused | stopped | error
    status: Mapped[str] = mapped_column(String(20), default="pending", index=True)

    # Full parameter payload (grid bounds, step, quantity, stop-loss, etc.)
    params: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)

    # Running state
    virtual_balance: Mapped[float] = mapped_column(Float, default=0.0)
    base_balance: Mapped[float] = mapped_column(Float, default=0.0)
    realized_pnl: Mapped[float] = mapped_column(Float, default=0.0)
    unrealized_pnl: Mapped[float] = mapped_column(Float, default=0.0)
    last_price: Mapped[float] = mapped_column(Float, default=0.0)
    fills_count: Mapped[int] = mapped_column(Integer, default=0)
    last_error: Mapped[str | None] = mapped_column(String(500), nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    stopped_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    grid_levels: Mapped[list["GridLevel"]] = relationship(
        back_populates="strategy", cascade="all, delete-orphan"
    )
    orders: Mapped[list["Order"]] = relationship(
        "Order", back_populates="strategy", cascade="all, delete-orphan"
    )
    fills: Mapped[list["Fill"]] = relationship(
        "Fill", back_populates="strategy", cascade="all, delete-orphan"
    )

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "symbol": self.symbol,
            "market": self.market,
            "mode": self.mode,
            "status": self.status,
            "params": self.params,
            "virtual_balance": self.virtual_balance,
            "base_balance": self.base_balance,
            "realized_pnl": self.realized_pnl,
            "unrealized_pnl": self.unrealized_pnl,
            "last_price": self.last_price,
            "fills_count": self.fills_count,
            "last_error": self.last_error,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "stopped_at": self.stopped_at.isoformat() if self.stopped_at else None,
        }


class GridLevel(Base):
    __tablename__ = "grid_levels"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    strategy_id: Mapped[int] = mapped_column(
        ForeignKey("strategies.id", ondelete="CASCADE"), index=True
    )
    price: Mapped[float] = mapped_column(Float)
    side: Mapped[str] = mapped_column(String(10))  # buy | sell
    size: Mapped[float] = mapped_column(Float)
    # open | filled | cancelled
    state: Mapped[str] = mapped_column(String(20), default="open")
    exchange_order_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    filled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    strategy: Mapped["Strategy"] = relationship(back_populates="grid_levels")

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "strategy_id": self.strategy_id,
            "price": self.price,
            "side": self.side,
            "size": self.size,
            "state": self.state,
            "exchange_order_id": self.exchange_order_id,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "filled_at": self.filled_at.isoformat() if self.filled_at else None,
        }
