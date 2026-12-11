"""`trades` table: the immutable ledger of every executed order."""

import enum
from datetime import datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Numeric, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class TradeType(enum.StrEnum):
    BUY = "BUY"
    SELL = "SELL"


class Trade(Base):
    __tablename__ = "trades"
    __table_args__ = (
        CheckConstraint("trade_type IN ('BUY','SELL')", name="ck_trades_type"),
        CheckConstraint("quantity > 0", name="ck_trades_quantity_positive"),
        Index("ix_trades_user_time", "user_id", "timestamp"),
        Index("ix_trades_player_time", "player_id", "timestamp"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    player_id: Mapped[int] = mapped_column(ForeignKey("players.id", ondelete="CASCADE"))
    trade_type: Mapped[str] = mapped_column(String(4))
    quantity: Mapped[Decimal] = mapped_column(Numeric(18, 6))
    execution_price: Mapped[Decimal] = mapped_column(Numeric(14, 4))
    total_amount: Mapped[Decimal] = mapped_column(Numeric(16, 2))
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    player = relationship("Player")
