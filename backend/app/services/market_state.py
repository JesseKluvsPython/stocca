"""In-memory market state: the O(1) price hash map.

Why this exists
---------------
Almost every screen needs live prices: the market table, the ticker strips,
order validation and, above all, portfolio and leaderboard valuation, which
multiply *every* holding of *every* user by its current price. Asking
PostgreSQL for each price would mean thousands of queries per second.

Instead the backend keeps one Python dict:

    prices: dict[int, PlayerMarketState]     # player_id -> live state

A dict is a hash table, so `get(player_id)` is O(1) on average no matter how
many players exist.

Consistency rules (how it stays in sync with PostgreSQL)
--------------------------------------------------------
* PostgreSQL is the source of truth. On startup the map is loaded from the
  `players` table (`load`).
* Every price change is written to PostgreSQL *first*, inside a transaction.
  Only after the transaction commits do we call `apply_price` here
  (write-through cache). If the transaction fails, the map never changes, so
  the map can never show a price the database does not have.
* All mutations happen through `async with market.lock`, an asyncio.Lock, so
  two coroutines can never interleave a read-modify-write of the same entry.
  Plain reads need no lock: in asyncio only one coroutine runs at a time and a
  dict lookup never yields control mid-way.

This design assumes one backend process (one uvicorn worker), which is what
docker-compose runs. To scale out to many processes you would move this map to
Redis and publish ticks over Redis pub/sub; the interface would stay the same.
"""

import asyncio
import heapq
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Player, Trade
from app.services.pricing_engine import change_pct


@dataclass(slots=True)
class PlayerMarketState:
    """Everything the UI needs about one player, without touching the DB."""

    player_id: int
    name: str
    team: str
    league: str
    position: str
    price: Decimal
    previous_close: Decimal
    liquidity: Decimal
    net_volume_24h: Decimal = Decimal(0)   # shares bought minus shares sold
    trade_count_24h: int = 0
    gross_volume_24h: Decimal = Decimal(0)  # shares bought plus shares sold
    updated_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    @property
    def change_pct(self) -> float:
        return change_pct(self.price, self.previous_close)

    def to_tick(self) -> dict:
        """Compact JSON form pushed to browsers over the WebSocket."""
        return {
            "id": self.player_id,
            "price": float(self.price),
            "change_pct": round(self.change_pct, 3),
            "volume_24h": float(self.gross_volume_24h),
            "trades_24h": self.trade_count_24h,
        }


class MarketState:
    """The live price map plus the helpers that read and update it."""

    def __init__(self) -> None:
        self._prices: dict[int, PlayerMarketState] = {}
        self.lock = asyncio.Lock()
        # Player ids whose price changed since the last WebSocket broadcast.
        self._dirty: set[int] = set()

    # ---- loading ------------------------------------------------------------
    async def load(self, session: AsyncSession) -> None:
        """(Re)build the map from PostgreSQL. Called on startup and after seeding."""
        players = (await session.execute(select(Player).where(Player.is_active.is_(True)))).scalars().all()

        since = datetime.now(UTC) - timedelta(hours=24)
        volume_rows = await session.execute(
            select(Trade.player_id, Trade.trade_type, func.count(), func.coalesce(func.sum(Trade.quantity), 0))
            .where(Trade.timestamp >= since)
            .group_by(Trade.player_id, Trade.trade_type)
        )
        fresh: dict[int, PlayerMarketState] = {
            p.id: PlayerMarketState(
                player_id=p.id,
                name=p.name,
                team=p.team,
                league=p.league,
                position=p.position,
                price=Decimal(p.current_price),
                previous_close=Decimal(p.previous_close_price),
                liquidity=Decimal(p.total_shares_circulating),
            )
            for p in players
        }
        for player_id, trade_type, count, qty in volume_rows:
            state = fresh.get(player_id)
            if state is None:
                continue
            qty = Decimal(qty)
            state.trade_count_24h += count
            state.gross_volume_24h += qty
            state.net_volume_24h += qty if trade_type == "BUY" else -qty

        async with self.lock:
            self._prices = fresh
            self._dirty = set(fresh)

    # ---- O(1) reads -----------------------------------------------------------
    def get(self, player_id: int) -> PlayerMarketState | None:
        """O(1) lookup of one player's live state."""
        return self._prices.get(player_id)

    def price(self, player_id: int) -> Decimal | None:
        """O(1) lookup of one player's live price."""
        state = self._prices.get(player_id)
        return state.price if state else None

    def all(self) -> list[PlayerMarketState]:
        return list(self._prices.values())

    def __len__(self) -> int:
        return len(self._prices)

    def __contains__(self, player_id: int) -> bool:
        return player_id in self._prices

    # ---- writes (call only after the DB transaction committed) ----------------
    async def apply_price(self, player_id: int, new_price: Decimal) -> None:
        async with self.lock:
            state = self._prices.get(player_id)
            if state is None:
                return
            state.price = new_price
            state.updated_at = datetime.now(UTC)
            self._dirty.add(player_id)

    async def record_trade(self, player_id: int, quantity: Decimal, is_buy: bool, new_price: Decimal) -> None:
        """Update price and 24h order-flow counters after a committed trade."""
        async with self.lock:
            state = self._prices.get(player_id)
            if state is None:
                return
            state.price = new_price
            state.trade_count_24h += 1
            state.gross_volume_24h += quantity
            state.net_volume_24h += quantity if is_buy else -quantity
            state.updated_at = datetime.now(UTC)
            self._dirty.add(player_id)

    async def roll_daily_close(self) -> None:
        """Start a new trading day: today's price becomes the previous close."""
        async with self.lock:
            for state in self._prices.values():
                state.previous_close = state.price
                state.net_volume_24h = Decimal(0)
                state.gross_volume_24h = Decimal(0)
                state.trade_count_24h = 0
            self._dirty = set(self._prices)

    def pop_dirty(self) -> list[PlayerMarketState]:
        """Return and clear the players that changed since the last broadcast."""
        dirty, self._dirty = self._dirty, set()
        return [self._prices[i] for i in dirty if i in self._prices]

    # ---- ticker strips (heap-based top-K) --------------------------------------
    def top_gainers(self, k: int = 10) -> list[PlayerMarketState]:
        """K biggest % gainers. heapq.nlargest is O(N log K)."""
        return heapq.nlargest(k, self._prices.values(), key=lambda s: s.change_pct)

    def top_losers(self, k: int = 10) -> list[PlayerMarketState]:
        return heapq.nsmallest(k, self._prices.values(), key=lambda s: s.change_pct)

    def most_traded(self, k: int = 10) -> list[PlayerMarketState]:
        return heapq.nlargest(k, self._prices.values(), key=lambda s: (s.trade_count_24h, s.gross_volume_24h))


# The single process-wide instance used by routers and services.
market = MarketState()
