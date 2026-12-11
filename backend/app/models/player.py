"""`players` table: one tradable "stock" per real-world footballer."""

from decimal import Decimal

from sqlalchemy import Boolean, CheckConstraint, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class Player(Base):
    __tablename__ = "players"
    __table_args__ = (
        CheckConstraint("position IN ('FWD','MID','DEF','GK')", name="ck_players_position"),
        CheckConstraint("current_price > 0", name="ck_players_price_positive"),
        CheckConstraint("total_shares_circulating > 0", name="ck_players_liquidity_positive"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    external_api_id: Mapped[str | None] = mapped_column(String(64), unique=True, nullable=True)
    name: Mapped[str] = mapped_column(String(100), index=True)
    team: Mapped[str] = mapped_column(String(100), index=True)
    league: Mapped[str] = mapped_column(String(100), index=True)
    position: Mapped[str] = mapped_column(String(3), index=True)
    nationality: Mapped[str | None] = mapped_column(String(64), nullable=True)
    avatar_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    current_price: Mapped[Decimal] = mapped_column(Numeric(14, 4))
    previous_close_price: Mapped[Decimal] = mapped_column(Numeric(14, 4))
    # Market depth: how many virtual shares exist. Bigger float = smaller price
    # impact per order (see services/pricing_engine.py).
    total_shares_circulating: Mapped[Decimal] = mapped_column(Numeric(18, 4))
    base_valuation: Mapped[Decimal] = mapped_column(Numeric(14, 4))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true", index=True)
