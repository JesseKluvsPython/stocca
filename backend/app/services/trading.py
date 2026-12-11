"""Order execution: the one place where cash and shares change hands.

Atomicity
---------
A trade touches five rows: the user's cash, the holding, the player's price,
a new `trades` ledger row and a new `player_price_history` row. They are all
written inside ONE transaction (`async with session.begin():`). If anything
fails half-way (bad input, not enough cash, a crash, a constraint violation)
the whole block rolls back and none of the five rows change. Balances and
share counts can never drift apart.

Concurrency
-----------
* `SELECT ... FOR UPDATE` row locks on the user and the player. Two requests
  from the same user (for example a double-click on Buy) are forced to run one
  after the other, so the second sees the cash the first one left. Rows are
  always locked in the same order (user, then player) to avoid deadlocks.
* A per-player asyncio lock around the transaction plus the in-memory update,
  so the price map receives price updates in the same order the database
  committed them.
* The database itself is the last line of defence: CHECK constraints reject a
  negative cash balance or negative quantity even if the code had a bug.
"""

import asyncio
from collections import defaultdict
from dataclasses import dataclass
from decimal import ROUND_DOWN, Decimal, InvalidOperation

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Holding, Player, PlayerPriceHistory, PriceTrigger, Trade, TradeType, User
from app.services import pricing_engine
from app.services.leaderboard import LeaderboardEngine, leaderboard as default_leaderboard
from app.services.market_state import MarketState, market as default_market

QTY_QUANT = Decimal("0.000001")
MIN_QUANTITY = Decimal("0.0001")
MAX_QUANTITY = Decimal("1000000")


class TradeError(Exception):
    """A business-rule violation. `status_code` maps to an HTTP status."""

    status_code = 400

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class InvalidQuantity(TradeError):
    status_code = 422


class PlayerNotFound(TradeError):
    status_code = 404


class InsufficientFunds(TradeError):
    status_code = 400


class InsufficientShares(TradeError):
    status_code = 400


@dataclass(frozen=True, slots=True)
class TradeResult:
    trade: Trade
    new_cash_balance: Decimal
    new_quantity: Decimal
    average_buy_price: Decimal | None
    new_market_price: Decimal


_player_locks: defaultdict[int, asyncio.Lock] = defaultdict(asyncio.Lock)


def normalize_quantity(raw: Decimal | float | str) -> Decimal:
    """Validate a share quantity and round it down to 6 decimal places."""
    try:
        qty = Decimal(str(raw)).quantize(QTY_QUANT, rounding=ROUND_DOWN)
    except (InvalidOperation, ValueError) as exc:
        raise InvalidQuantity("Quantity must be a number.") from exc
    if not qty.is_finite() or qty < MIN_QUANTITY:
        raise InvalidQuantity(f"Quantity must be at least {MIN_QUANTITY} shares.")
    if qty > MAX_QUANTITY:
        raise InvalidQuantity("Quantity is too large.")
    return qty


async def execute_trade(
    session: AsyncSession,
    user_id: int,
    player_id: int,
    trade_type: TradeType,
    quantity: Decimal | float | str,
    *,
    price_map: MarketState | None = None,
    board: LeaderboardEngine | None = None,
) -> TradeResult:
    """Execute a market order at the current price, atomically.

    Raises a `TradeError` subclass when the order breaks a rule; in that case
    nothing has been written.
    """
    price_map = price_map or default_market
    board = board or default_leaderboard
    qty = normalize_quantity(quantity)
    is_buy = trade_type == TradeType.BUY

    # O(1) pre-check against the in-memory map: reject unknown players without a DB trip.
    if player_id not in price_map:
        raise PlayerNotFound("Player not found or not tradable.")

    async with _player_locks[player_id]:
        if session.in_transaction():
            # The request handler may have auto-begun a transaction with an earlier
            # read. Close it so the trade gets a clean, explicit transaction.
            await session.commit()

        async with session.begin():
            user = (await session.execute(select(User).where(User.id == user_id).with_for_update())).scalar_one()
            player = (
                await session.execute(select(Player).where(Player.id == player_id, Player.is_active.is_(True)).with_for_update())
            ).scalar_one_or_none()
            if player is None:
                raise PlayerNotFound("Player not found or not tradable.")

            holding = (
                await session.execute(
                    select(Holding).where(Holding.user_id == user_id, Holding.player_id == player_id).with_for_update()
                )
            ).scalar_one_or_none()

            exec_price = Decimal(player.current_price)
            total = pricing_engine.quantize_cash(qty * exec_price)
            if total <= 0:
                raise InvalidQuantity("Order value rounds to $0.00. Increase the quantity.")

            if is_buy:
                if Decimal(user.cash_balance) < total:
                    raise InsufficientFunds(
                        f"Insufficient funds: order costs ${total:,.2f} but you have ${Decimal(user.cash_balance):,.2f}."
                    )
                user.cash_balance = Decimal(user.cash_balance) - total
                if holding is None:
                    holding = Holding(user_id=user_id, player_id=player_id, quantity=qty, average_buy_price=exec_price)
                    session.add(holding)
                else:
                    old_qty = Decimal(holding.quantity)
                    new_qty = old_qty + qty
                    # Weighted average cost: (old shares * old avg + new shares * price) / all shares
                    holding.average_buy_price = pricing_engine.quantize_price(
                        (old_qty * Decimal(holding.average_buy_price) + qty * exec_price) / new_qty
                    )
                    holding.quantity = new_qty
                new_qty_total = Decimal(holding.quantity)
                avg = Decimal(holding.average_buy_price)
            else:
                owned = Decimal(holding.quantity) if holding else Decimal(0)
                if holding is None or owned < qty:
                    raise InsufficientShares(
                        f"You can't sell {qty.normalize():f} shares: you own {owned.normalize():f}. Short selling is not allowed."
                    )
                user.cash_balance = Decimal(user.cash_balance) + total
                new_qty_total = owned - qty
                avg = Decimal(holding.average_buy_price)
                if new_qty_total == 0:
                    await session.delete(holding)
                    avg = None
                else:
                    holding.quantity = new_qty_total

            new_price = pricing_engine.price_after_trade(
                price=exec_price,
                previous_close=Decimal(player.previous_close_price),
                quantity=qty,
                liquidity=Decimal(player.total_shares_circulating),
                is_buy=is_buy,
            )
            player.current_price = new_price

            trade = Trade(
                user_id=user_id,
                player_id=player_id,
                trade_type=trade_type.value,
                quantity=qty,
                execution_price=exec_price,
                total_amount=total,
            )
            session.add(trade)
            session.add(PlayerPriceHistory(player_id=player_id, price=new_price, trigger_reason=PriceTrigger.MARKET_TRADE.value))
            await session.flush()
            cash_after = Decimal(user.cash_balance)
            username, is_demo = user.username, user.is_demo
        # ---- committed: now it is safe to update the in-memory structures ----

        await price_map.record_trade(player_id, qty, is_buy, new_price)
        board.update_user(user_id, username, cash_after, player_id, new_qty_total, is_demo)

    return TradeResult(trade, cash_after, new_qty_total, avg, new_price)
