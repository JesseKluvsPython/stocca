"""Real-time leaderboard engine built on Python's `heapq`.

The question it answers
-----------------------
"Rank every user by net worth, right now, with live prices."

    net_worth(user) = cash_balance + sum(quantity * price_map[player_id])

Data held in memory
-------------------
`_users: dict[int, UserBook]` with each user's cash and holdings
(`player_id -> quantity`). It is loaded from PostgreSQL on startup and patched
after every committed trade (`update_user`), exactly like the price map.

Algorithms
----------
`heapq` is a binary *min*-heap. Two ways we use it:

1. `top_k(k)`: the K richest users. `heapq.nlargest(k, ...)` keeps a min-heap
   of size K while scanning all N users. Each user is compared to the smallest
   of the current top K (the heap root, O(1)) and, if bigger, replaces it
   (O(log K)). Total: O(N log K). For a top-10 board that is ~N * 3.3 steps.

2. `rankings()`: the full ordered table. We build a list of
   `(-net_worth, user_id)` tuples. Negating turns Python's min-heap into a
   max-heap. `heapify` is O(N); popping all N entries is O(N log N). We also
   store `rank_by_user` so "what is my rank?" is an O(1) dict lookup.

Computing net worth itself costs O(H), H = total number of holdings, because
each holding needs one O(1) price lookup in the price map.
"""

import heapq
from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models import Holding, User
from app.services.market_state import MarketState, market as default_market


@dataclass(slots=True)
class UserBook:
    """One user's balance sheet, kept in memory."""

    user_id: int
    username: str
    cash: Decimal
    holdings: dict[int, Decimal] = field(default_factory=dict)  # player_id -> quantity
    is_demo: bool = False


@dataclass(slots=True, frozen=True)
class RankedUser:
    rank: int
    user_id: int
    username: str
    net_worth: Decimal
    cash: Decimal
    equity: Decimal
    return_pct: float
    is_demo: bool

    def to_dict(self) -> dict:
        return {
            "rank": self.rank,
            "user_id": self.user_id,
            "username": self.username,
            "net_worth": float(self.net_worth),
            "cash": float(self.cash),
            "equity": float(self.equity),
            "return_pct": round(self.return_pct, 3),
            "is_demo": self.is_demo,
        }


class LeaderboardEngine:
    """Keeps every user's book in memory and ranks them on demand."""

    def __init__(self, price_map: MarketState | None = None, starting_cash: Decimal | None = None) -> None:
        self._market = price_map or default_market
        self._starting_cash = starting_cash or settings.starting_cash
        self._users: dict[int, UserBook] = {}
        self._snapshot: list[RankedUser] = []
        self.rank_by_user: dict[int, int] = {}
        self.snapshot_at: datetime | None = None

    # ---- maintenance -----------------------------------------------------------
    async def load(self, session: AsyncSession) -> None:
        """Rebuild every book from PostgreSQL (startup / after seeding)."""
        users = (await session.execute(select(User))).scalars().all()
        books = {u.id: UserBook(u.id, u.username, Decimal(u.cash_balance), is_demo=u.is_demo) for u in users}
        rows = await session.execute(select(Holding.user_id, Holding.player_id, Holding.quantity).where(Holding.quantity > 0))
        for user_id, player_id, qty in rows:
            if user_id in books:
                books[user_id].holdings[player_id] = Decimal(qty)
        self._users = books
        self.recompute()

    def upsert_user(self, book: UserBook) -> None:
        """Insert or replace one user's book (signup, or after a trade)."""
        self._users[book.user_id] = book

    def update_user(self, user_id: int, username: str, cash: Decimal, player_id: int, quantity: Decimal, is_demo: bool = False) -> None:
        """Patch one user's cash and one holding after a committed trade."""
        book = self._users.get(user_id)
        if book is None:
            book = UserBook(user_id, username, cash, is_demo=is_demo)
            self._users[user_id] = book
        book.cash = cash
        self.snapshot_at = None  # force the next read to re-rank with the new balances
        if quantity > 0:
            book.holdings[player_id] = quantity
        else:
            book.holdings.pop(player_id, None)

    def remove_user(self, user_id: int) -> None:
        self._users.pop(user_id, None)

    def __len__(self) -> int:
        return len(self._users)

    # ---- valuation ---------------------------------------------------------------
    def equity_of(self, book: UserBook) -> Decimal:
        """Market value of a user's shares, using O(1) price-map lookups."""
        total = Decimal(0)
        for player_id, qty in book.holdings.items():
            price = self._market.price(player_id)
            if price is not None:
                total += qty * price
        return total

    def net_worth_of(self, book: UserBook) -> Decimal:
        return book.cash + self.equity_of(book)

    def _rank_row(self, rank: int, book: UserBook, equity: Decimal) -> RankedUser:
        net = book.cash + equity
        ret = float((net - self._starting_cash) / self._starting_cash * 100) if self._starting_cash else 0.0
        return RankedUser(rank, book.user_id, book.username, net.quantize(Decimal("0.01")),
                          book.cash, equity.quantize(Decimal("0.01")), ret, book.is_demo)

    # ---- heap algorithms ----------------------------------------------------------
    def top_k(self, k: int) -> list[RankedUser]:
        """Top K users by net worth in O(N log K) using a size-K min-heap."""
        scored = ((self.net_worth_of(b), -b.user_id, b) for b in self._users.values())
        best = heapq.nlargest(k, scored, key=lambda t: (t[0], t[1]))
        return [self._rank_row(i + 1, b, nw - b.cash) for i, (nw, _, b) in enumerate(best)]

    def recompute(self) -> list[RankedUser]:
        """Full ranking with a max-heap: heapify O(N), then N pops O(N log N)."""
        heap: list[tuple[Decimal, int, Decimal]] = []
        for book in self._users.values():
            equity = self.equity_of(book)
            # Negate net worth: Python's heap is a min-heap, we want the max first.
            # user_id breaks ties so the order is stable.
            heap.append((-(book.cash + equity), book.user_id, equity))
        heapq.heapify(heap)

        ranked: list[RankedUser] = []
        rank_by_user: dict[int, int] = {}
        while heap:
            _neg_worth, user_id, equity = heapq.heappop(heap)
            rank = len(ranked) + 1
            ranked.append(self._rank_row(rank, self._users[user_id], equity))
            rank_by_user[user_id] = rank

        self._snapshot = ranked
        self.rank_by_user = rank_by_user
        self.snapshot_at = datetime.now(UTC)
        return ranked

    def rankings(self, max_age_seconds: float = 1.0) -> list[RankedUser]:
        """Return the cached ranking, recomputing it if older than `max_age_seconds`."""
        now = datetime.now(UTC)
        if self.snapshot_at is None or (now - self.snapshot_at).total_seconds() > max_age_seconds:
            return self.recompute()
        return self._snapshot

    def rank_of(self, user_id: int) -> RankedUser | None:
        """O(1) lookup of one user's row in the latest snapshot."""
        rank = self.rank_by_user.get(user_id)
        if rank is None:
            return None
        return self._snapshot[rank - 1]


leaderboard = LeaderboardEngine()
