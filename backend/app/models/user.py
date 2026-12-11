"""`users` table: accounts and their virtual cash wallet."""

from datetime import datetime
from decimal import Decimal

from sqlalchemy import Boolean, CheckConstraint, DateTime, Numeric, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class User(Base):
    __tablename__ = "users"
    __table_args__ = (CheckConstraint("cash_balance >= 0", name="ck_users_cash_non_negative"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    hashed_password: Mapped[str] = mapped_column(String(255))
    # Virtual money only. Numeric(16, 2) stores exact cents (no float rounding).
    cash_balance: Mapped[Decimal] = mapped_column(Numeric(16, 2), default=Decimal("10000.00"), server_default="10000.00")
    is_admin: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    holdings = relationship("Holding", back_populates="user", cascade="all, delete-orphan")
