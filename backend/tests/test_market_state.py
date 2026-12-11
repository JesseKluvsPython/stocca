"""The O(1) price hash map."""

import time
from decimal import Decimal

import pytest

from app.services.market_state import MarketState, PlayerMarketState


def make_market(n: int) -> MarketState:
    m = MarketState()
    m._prices = {
        i: PlayerMarketState(i, f"P{i}", "T", "L", "FWD", Decimal(100 + i), Decimal(100), Decimal(50_000)) for i in range(1, n + 1)
    }
    return m


def test_lookup_returns_live_price():
    m = make_market(5)
    assert m.price(3) == Decimal(103)
    assert m.get(3).change_pct == pytest.approx(3.0)
    assert m.price(999) is None
    assert 3 in m and 999 not in m


def test_lookup_time_does_not_grow_with_market_size():
    """Hash-map lookups stay O(1): 100x more players should not mean 100x slower lookups."""

    def time_lookups(m: MarketState, ids: list[int]) -> float:
        start = time.perf_counter()
        for _ in range(20):
            for i in ids:
                m.price(i)
        return time.perf_counter() - start

    small, large = make_market(1_000), make_market(100_000)
    ids = list(range(1, 1_001))
    t_small, t_large = time_lookups(small, ids), time_lookups(large, ids)
    assert t_large < t_small * 5  # generous margin for noisy CI machines


async def test_record_trade_updates_price_and_order_flow():
    m = make_market(2)
    await m.record_trade(1, Decimal(10), True, Decimal("101.5"))
    await m.record_trade(1, Decimal(4), False, Decimal("101.2"))
    s = m.get(1)
    assert s.price == Decimal("101.2")
    assert s.trade_count_24h == 2
    assert s.net_volume_24h == Decimal(6)
    assert s.gross_volume_24h == Decimal(14)


async def test_dirty_set_batches_broadcasts():
    m = make_market(3)
    await m.apply_price(1, Decimal(1))
    await m.apply_price(1, Decimal(2))
    await m.apply_price(2, Decimal(3))
    dirty = m.pop_dirty()
    assert sorted(s.player_id for s in dirty) == [1, 2]
    assert m.pop_dirty() == []


async def test_roll_daily_close_resets_change():
    m = make_market(3)
    await m.roll_daily_close()
    assert all(s.change_pct == 0 for s in m.all())


def test_ticker_strips_use_top_k():
    m = make_market(10)
    assert [s.player_id for s in m.top_gainers(3)] == [10, 9, 8]
    assert [s.player_id for s in m.top_losers(2)] == [1, 2]
