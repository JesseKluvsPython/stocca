"""The heap leaderboard must agree with a brute-force sort on every input."""

import random
from decimal import Decimal

from app.services.leaderboard import LeaderboardEngine, UserBook
from app.services.market_state import MarketState, PlayerMarketState


def build(n_users: int, n_players: int, seed: int) -> tuple[LeaderboardEngine, MarketState]:
    rng = random.Random(seed)
    market = MarketState()
    market._prices = {
        p: PlayerMarketState(p, f"P{p}", "T", "L", "MID", Decimal(str(round(rng.uniform(5, 200), 2))), Decimal(100), Decimal(50_000))
        for p in range(1, n_players + 1)
    }
    board = LeaderboardEngine(market, Decimal("10000"))
    for u in range(1, n_users + 1):
        holdings = {p: Decimal(str(round(rng.uniform(0.1, 30), 4))) for p in rng.sample(range(1, n_players + 1), rng.randint(0, 6))}
        board.upsert_user(UserBook(u, f"user{u}", Decimal(str(round(rng.uniform(0, 10_000), 2))), holdings))
    return board, market


def brute_force(board: LeaderboardEngine) -> list[int]:
    books = list(board._users.values())
    return [b.user_id for b in sorted(books, key=lambda b: (-board.net_worth_of(b), b.user_id))]


def test_full_ranking_matches_sorted_order():
    for seed in range(5):
        board, _ = build(200, 40, seed)
        assert [r.user_id for r in board.recompute()] == brute_force(board)


def test_top_k_matches_full_ranking():
    board, _ = build(500, 60, 42)
    full = [r.user_id for r in board.recompute()]
    for k in (1, 3, 10, 50, 600):
        assert [r.user_id for r in board.top_k(k)] == full[:k]


def test_net_worth_formula():
    market = MarketState()
    market._prices = {1: PlayerMarketState(1, "A", "T", "L", "FWD", Decimal(50), Decimal(50), Decimal(1000)),
                      2: PlayerMarketState(2, "B", "T", "L", "GK", Decimal(20), Decimal(20), Decimal(1000))}
    board = LeaderboardEngine(market, Decimal(10_000))
    board.upsert_user(UserBook(1, "me", Decimal(1000), {1: Decimal(10), 2: Decimal("2.5")}))
    row = board.recompute()[0]
    assert row.net_worth == Decimal("1550.00")  # 1000 + 10*50 + 2.5*20
    assert row.equity == Decimal("550.00")
    assert row.return_pct == -84.5


async def test_rank_changes_when_prices_move():
    market = MarketState()
    market._prices = {1: PlayerMarketState(1, "A", "T", "L", "FWD", Decimal(100), Decimal(100), Decimal(1000)),
                      2: PlayerMarketState(2, "B", "T", "L", "FWD", Decimal(100), Decimal(100), Decimal(1000))}
    board = LeaderboardEngine(market, Decimal(10_000))
    board.upsert_user(UserBook(1, "holds_A", Decimal(0), {1: Decimal(100)}))
    board.upsert_user(UserBook(2, "holds_B", Decimal(0), {2: Decimal(100)}))
    board.recompute()
    assert board.rank_of(1).rank == 1  # tie broken by user id

    await market.apply_price(2, Decimal(150))  # B's player scores a hat-trick
    board.recompute()
    assert board.rank_of(2).rank == 1
    assert board.rank_of(1).rank == 2


def test_update_user_after_trade():
    board, _ = build(10, 10, 1)
    board.recompute()
    board.update_user(1, "user1", Decimal(1_000_000), 1, Decimal(0))
    assert board.rankings()[0].user_id == 1  # cache was invalidated by the update


def test_ties_are_stable_by_user_id():
    market = MarketState()
    board = LeaderboardEngine(market, Decimal(10_000))
    for u in (3, 1, 2):
        board.upsert_user(UserBook(u, f"u{u}", Decimal(10_000)))
    assert [r.user_id for r in board.recompute()] == [1, 2, 3]
    assert [r.rank for r in board.recompute()] == [1, 2, 3]
