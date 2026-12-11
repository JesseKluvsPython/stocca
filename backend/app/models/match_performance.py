"""`match_performances` table: one row per player per match."""

from datetime import datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Integer, Numeric, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class MatchPerformance(Base):
    __tablename__ = "match_performances"
    __table_args__ = (
        CheckConstraint("match_rating >= 0 AND match_rating <= 10", name="ck_perf_rating_range"),
        CheckConstraint("minutes_played >= 0 AND minutes_played <= 130", name="ck_perf_minutes_range"),
        CheckConstraint("goals >= 0 AND assists >= 0", name="ck_perf_counts_non_negative"),
        # The same player cannot be scored twice for one fixture (makes API sync idempotent).
        UniqueConstraint("player_id", "match_date", "opponent", name="uq_perf_player_match"),
        Index("ix_perf_player_date", "player_id", "match_date"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    player_id: Mapped[int] = mapped_column(ForeignKey("players.id", ondelete="CASCADE"))
    match_date: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    opponent: Mapped[str] = mapped_column(String(100))
    competition: Mapped[str | None] = mapped_column(String(100), nullable=True)
    result: Mapped[str | None] = mapped_column(String(16), nullable=True)  # e.g. "W 2-1"
    goals: Mapped[int] = mapped_column(Integer, default=0)
    assists: Mapped[int] = mapped_column(Integer, default=0)
    clean_sheet: Mapped[bool] = mapped_column(default=False)
    match_rating: Mapped[Decimal] = mapped_column(Numeric(3, 1))
    minutes_played: Mapped[int] = mapped_column(Integer, default=0)
    price_impact_pct: Mapped[Decimal] = mapped_column(Numeric(8, 4))  # stored as percent, e.g. 4.25
