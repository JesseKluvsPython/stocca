"""Shared fixtures.

Unit tests (pricing engine, price map, heap leaderboard, simulator) need no
database. Tests marked with the `db` fixture run against a real PostgreSQL
test database (TEST_DATABASE_URL, default: the local `stocca_test` DB), because
row locks and CHECK constraints are exactly what we want to verify.
"""

import os

TEST_DB = os.environ.get("TEST_DATABASE_URL", "postgresql+asyncpg://stocca:stocca@localhost:5432/stocca_test")
# Must be set before the app is imported, so the global engine points at the test DB.
os.environ["DATABASE_URL"] = TEST_DB
os.environ["SCHEDULER_ENABLED"] = "false"
os.environ["DEMO_BOTS_ENABLED"] = "false"

from decimal import Decimal  # noqa: E402

import pytest  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.core.database import Base, SessionLocal, engine  # noqa: E402
from app.core.security import hash_password  # noqa: E402
from app.models import Player, User  # noqa: E402


@pytest.fixture(scope="session")
async def schema():
    """Create all tables once per test run (and drop them at the end)."""
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.drop_all)
            await conn.run_sync(Base.metadata.create_all)
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"PostgreSQL test database not reachable ({exc.__class__.__name__}); set TEST_DATABASE_URL")
    yield
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await engine.dispose()


@pytest.fixture
async def db(schema):
    """Empty every table before each DB test."""
    async with engine.begin() as conn:
        await conn.execute(text(
            "TRUNCATE trades, holdings, player_price_history, match_performances, players, users RESTART IDENTITY CASCADE"))
    yield


async def make_user(username: str = "alice", cash: str = "10000.00", is_admin: bool = False) -> User:
    async with SessionLocal() as s, s.begin():
        user = User(username=username, email=f"{username}@example.com", hashed_password=hash_password("password123"),
                    cash_balance=Decimal(cash), is_admin=is_admin)
        s.add(user)
    return user


async def make_player(name: str = "Test Striker", price: str = "100.00", position: str = "FWD",
                      liquidity: str = "50000", team: str = "Test FC") -> Player:
    async with SessionLocal() as s, s.begin():
        player = Player(name=name, team=team, league="Test League", position=position, current_price=Decimal(price),
                        previous_close_price=Decimal(price), base_valuation=Decimal(price),
                        total_shares_circulating=Decimal(liquidity))
        s.add(player)
    return player
