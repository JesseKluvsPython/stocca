"""`player_price_history` table: every price change and why it happened."""

import enum
from datetime import datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Numeric, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class PriceTrigger(enum.StrEnum):
    INITIAL = "INITIAL"
    MATCH_UPDATE = "MATCH_UPDATE"
    MARKET_TRADE = "MARKET_TRADE"


class PlayerPriceHistory(Base):
    __tablename__ = "player_price_history"
    __table_args__ = (
        CheckConstraint("trigger_reason IN ('INITIAL','MATCH_UPDATE','MARKET_TRADE')", name="ck_history_trigger"),
        # Charts always ask "prices for player X since time T", so index exactly that.
        Index("ix_history_player_time", "player_id", "recorded_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    player_id: Mapped[int] = mapped_column(ForeignKey("players.id", ondelete="CASCADE"))
    price: Mapped[Decimal] = mapped_column(Numeric(14, 4))
    trigger_reason: Mapped[str] = mapped_column(String(16))
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
