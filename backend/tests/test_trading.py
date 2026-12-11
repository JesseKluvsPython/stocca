"""Trade atomicity and concurrency, against a real PostgreSQL database."""

import asyncio
from decimal import Decimal

import pytest
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError

from app.core.database import SessionLocal
from app.models import Holding, Player, PlayerPriceHistory, Trade, TradeType, User
from app.services import pricing_engine, trading
from app.services.leaderboard import LeaderboardEngine
from app.services.market_state import MarketState
from tests.conftest import make_player, make_user


async def fresh_engines() -> tuple[MarketState, LeaderboardEngine]:
    market = MarketState()
    async with SessionLocal() as s:
        await market.load(s)
    board = LeaderboardEngine(market, Decimal(10_000))
    async with SessionLocal() as s:
        await board.load(s)
    return market, board


async def snapshot(user_id: int, player_id: int) -> dict:
    async with SessionLocal() as s:
        return {
            "cash": await s.scalar(select(User.cash_balance).where(User.id == user_id)),
            "qty": await s.scalar(select(Holding.quantity).where(Holding.user_id == user_id, Holding.player_id == player_id)),
            "price": await s.scalar(select(Player.current_price).where(Player.id == player_id)),
            "trades": await s.scalar(select(func.count()).select_from(Trade)),
            "history": await s.scalar(select(func.count()).select_from(PlayerPriceHistory)),
        }


async def trade(user_id, player_id, side, qty, market, board):
    async with SessionLocal() as s:
        return await trading.execute_trade(s, user_id, player_id, side, qty, price_map=market, board=board)


async def test_buy_writes_all_rows_together(db):
    user, player = await make_user(), await make_player(price="100.00", liquidity="50000")
    market, board = await fresh_engines()

    result = await trade(user.id, player.id, TradeType.BUY, "10", market, board)

    after = await snapshot(user.id, player.id)
    assert result.trade.execution_price == Decimal("100.0000")
    assert after["cash"] == Decimal("9000.00")
    assert after["qty"] == Decimal("10")
    assert after["trades"] == 1 and after["history"] == 1
    assert after["price"] == Decimal("100.1000")  # 5.0 * 10 / 50,000 = +0.1%
    # In-memory structures were updated only after commit and agree with the DB.
    assert market.price(player.id) == after["price"]
    assert board.rankings(0)[0].cash == Decimal("9000.00")


async def test_fractional_shares(db):
    user, player = await make_user(), await make_player(price="80.00")
    market, board = await fresh_engines()
    await trade(user.id, player.id, TradeType.BUY, "0.25", market, board)
    after = await snapshot(user.id, player.id)
    assert after["qty"] == Decimal("0.25") and after["cash"] == Decimal("9980.00")


async def test_weighted_average_buy_price(db):
    user, player = await make_user(), await make_player(price="100.00", liquidity="10000000")
    market, board = await fresh_engines()
    await trade(user.id, player.id, TradeType.BUY, "10", market, board)
    async with SessionLocal() as s, s.begin():
        await s.execute(update(Player).where(Player.id == player.id).values(current_price=Decimal("130.00")))
    result = await trade(user.id, player.id, TradeType.BUY, "5", market, board)
    # (10 * 100.0005 + 5 * 130) / 15 ~= 110.0003
    assert abs(result.average_buy_price - Decimal("110.0003")) < Decimal("0.001")


async def test_insufficient_funds_changes_nothing(db):
    user, player = await make_user(cash="500.00"), await make_player(price="100.00")
    market, board = await fresh_engines()
    before = await snapshot(user.id, player.id)
    with pytest.raises(trading.InsufficientFunds):
        await trade(user.id, player.id, TradeType.BUY, "6", market, board)
    assert await snapshot(user.id, player.id) == before
    assert market.price(player.id) == Decimal("100.00")


async def test_short_selling_is_rejected(db):
    user, player = await make_user(), await make_player()
    market, board = await fresh_engines()
    before = await snapshot(user.id, player.id)
    with pytest.raises(trading.InsufficientShares):
        await trade(user.id, player.id, TradeType.SELL, "1", market, board)
    await trade(user.id, player.id, TradeType.BUY, "2", market, board)
    with pytest.raises(trading.InsufficientShares):
        await trade(user.id, player.id, TradeType.SELL, "2.000001", market, board)
    assert before["trades"] == 0


async def test_selling_everything_removes_holding_and_credits_cash(db):
    user, player = await make_user(), await make_player(price="100.00", liquidity="10000000")
    market, board = await fresh_engines()
    await trade(user.id, player.id, TradeType.BUY, "3", market, board)
    result = await trade(user.id, player.id, TradeType.SELL, "3", market, board)
    after = await snapshot(user.id, player.id)
    assert after["qty"] is None and result.new_quantity == 0
    assert after["trades"] == 2
    assert abs(after["cash"] - Decimal("10000.00")) < Decimal("0.01")


async def test_crash_mid_transaction_rolls_everything_back(db, monkeypatch):
    """If anything fails after cash was debited, the debit must be undone too."""
    user, player = await make_user(), await make_player()
    market, board = await fresh_engines()
    before = await snapshot(user.id, player.id)

    def boom(*args, **kwargs):
        raise RuntimeError("simulated crash after the cash debit")

    monkeypatch.setattr(pricing_engine, "price_after_trade", boom)
    with pytest.raises(RuntimeError):
        await trade(user.id, player.id, TradeType.BUY, "10", market, board)

    assert await snapshot(user.id, player.id) == before
    assert market.price(player.id) == before["price"]
    assert board.rankings(0)[0].cash == before["cash"]


async def test_concurrent_orders_never_overdraw(db):
    """20 orders of $150 fired at once from a $1,000 account: exactly 6 may fill."""
    user = await make_user(cash="1000.00")
    players = [await make_player(name=f"P{i}", price="150.00", liquidity="100000000") for i in range(5)]
    market, board = await fresh_engines()

    async def attempt(i: int):
        try:
            return await trade(user.id, players[i % 5].id, TradeType.BUY, "1", market, board)
        except trading.InsufficientFunds:
            return None

    results = await asyncio.gather(*(attempt(i) for i in range(20)))
    filled = [r for r in results if r is not None]
    async with SessionLocal() as s:
        cash = await s.scalar(select(User.cash_balance).where(User.id == user.id))
        n_trades = await s.scalar(select(func.count()).select_from(Trade))
        shares = await s.scalar(select(func.sum(Holding.quantity)).where(Holding.user_id == user.id))
    assert len(filled) == 6 == n_trades
    assert shares == Decimal(6)
    assert Decimal("0") <= cash < Decimal("150")
    # Money is conserved: starting cash = remaining cash + money spent on fills.
    assert cash + sum(r.trade.total_amount for r in filled) == Decimal("1000.00")


async def test_concurrent_sells_cannot_oversell(db):
    user, player = await make_user(), await make_player(liquidity="100000000")
    market, board = await fresh_engines()
    await trade(user.id, player.id, TradeType.BUY, "5", market, board)

    async def attempt():
        try:
            return await trade(user.id, player.id, TradeType.SELL, "1", market, board)
        except trading.InsufficientShares:
            return None

    results = await asyncio.gather(*(attempt() for _ in range(12)))
    assert sum(r is not None for r in results) == 5
    assert (await snapshot(user.id, player.id))["qty"] is None


async def test_database_constraint_is_the_last_line_of_defence(db):
    user = await make_user()
    with pytest.raises(IntegrityError):
        async with SessionLocal() as s, s.begin():
            await s.execute(update(User).where(User.id == user.id).values(cash_balance=Decimal("-1")))


@pytest.mark.parametrize("bad", ["0", "-1", "0.00001", "abc", "2000000"])
async def test_invalid_quantities_are_rejected(db, bad):
    user, player = await make_user(), await make_player()
    market, board = await fresh_engines()
    with pytest.raises(trading.InvalidQuantity):
        await trade(user.id, player.id, TradeType.BUY, bad, market, board)


async def test_unknown_player(db):
    user = await make_user()
    market, board = await fresh_engines()
    with pytest.raises(trading.PlayerNotFound):
        await trade(user.id, 12345, TradeType.BUY, "1", market, board)
