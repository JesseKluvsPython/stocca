"""The pricing engine is pure math, so we can pin down every rule exactly."""

from decimal import Decimal

import pytest

from app.core.config import settings
from app.services.pricing_engine import (
    MatchStats, apply_performance, change_pct, performance_delta, price_after_trade, trade_impact,
)


def test_baseline_rating_is_neutral():
    assert performance_delta(MatchStats("MID", rating=6.5)) == pytest.approx(0.0)


def test_rating_scales_linearly_between_thresholds():
    # 7.5 is one point above baseline -> +2.5%
    assert performance_delta(MatchStats("MID", rating=7.5)) == pytest.approx(0.025)
    # 6.0 is half a point below -> -1.25%
    assert performance_delta(MatchStats("MID", rating=6.0)) == pytest.approx(-0.0125)


def test_strong_rating_gets_surge_bonus():
    # (8.5 - 6.5) * 2.5% = 5%, plus 2% surge
    assert performance_delta(MatchStats("MID", rating=8.5)) == pytest.approx(0.07)


def test_weak_rating_gets_extra_dip():
    # (5.0 - 6.5) * 2.5% = -3.75%, minus 1.5% penalty
    assert performance_delta(MatchStats("MID", rating=5.0)) == pytest.approx(-0.0525)


@pytest.mark.parametrize(("position", "per_goal"), [("FWD", 0.03), ("MID", 0.04), ("DEF", 0.05), ("GK", 0.06)])
def test_goal_bonus_by_position_is_3_to_6_percent(position, per_goal):
    assert performance_delta(MatchStats(position, rating=6.5, goals=1)) == pytest.approx(per_goal)


@pytest.mark.parametrize(("position", "per_assist"), [("FWD", 0.02), ("MID", 0.025), ("DEF", 0.03), ("GK", 0.04)])
def test_assist_bonus_by_position_is_2_to_4_percent(position, per_assist):
    assert performance_delta(MatchStats(position, rating=6.5, assists=1)) == pytest.approx(per_assist)


def test_clean_sheet_only_for_defenders_and_keepers_with_60_minutes():
    assert performance_delta(MatchStats("GK", 6.5, clean_sheet=True)) == pytest.approx(0.03)
    assert performance_delta(MatchStats("DEF", 6.5, clean_sheet=True)) == pytest.approx(0.02)
    assert performance_delta(MatchStats("FWD", 6.5, clean_sheet=True)) == pytest.approx(0.0)
    assert performance_delta(MatchStats("DEF", 6.5, minutes_played=45, clean_sheet=True)) == pytest.approx(0.0)


def test_minutes_scale_the_rating_component():
    full = performance_delta(MatchStats("MID", 7.5, minutes_played=90))
    half = performance_delta(MatchStats("MID", 7.5, minutes_played=45))
    assert half == pytest.approx(full / 2)


def test_did_not_play_drifts_down_slightly():
    assert performance_delta(MatchStats("FWD", 0.0, minutes_played=0)) == pytest.approx(-settings.did_not_play_penalty)


def test_match_circuit_breaker_caps_huge_games():
    hat_trick = MatchStats("DEF", rating=10.0, goals=3, assists=2, clean_sheet=True)
    assert performance_delta(hat_trick) == pytest.approx(settings.match_circuit_breaker)
    disaster = MatchStats("GK", rating=1.0)
    assert performance_delta(disaster) >= -settings.match_circuit_breaker


def test_apply_performance_returns_rounded_price():
    new_price, delta = apply_performance(Decimal("100.00"), MatchStats("FWD", rating=8.7, goals=1))
    # (8.7-6.5)*2.5% = 5.5% + 2% surge + 3% goal = 10.5%
    assert delta == pytest.approx(0.105)
    assert new_price == Decimal("110.5000")


def test_price_never_goes_below_floor():
    new_price, _ = apply_performance(Decimal("1.01"), MatchStats("FWD", rating=2.0))
    assert new_price >= settings.price_floor


def test_trade_impact_is_proportional_to_size_vs_liquidity():
    small = trade_impact(Decimal(10), Decimal(50_000))
    big = trade_impact(Decimal(100), Decimal(50_000))
    assert big == pytest.approx(small * 10)
    assert small == pytest.approx(5.0 * 10 / 50_000)


def test_trade_impact_is_capped():
    assert trade_impact(Decimal(1_000_000), Decimal(50_000)) == settings.max_trade_impact


def test_buy_pushes_up_and_sell_pushes_down_symmetrically():
    up = price_after_trade(Decimal(100), Decimal(100), Decimal(100), Decimal(50_000), is_buy=True)
    down = price_after_trade(Decimal(100), Decimal(100), Decimal(100), Decimal(50_000), is_buy=False)
    assert up == Decimal("101.0000")
    assert down == Decimal("99.0000")


def test_daily_circuit_breaker_bounds_trading_moves():
    # Already at +24.9% vs previous close: one more big buy can only reach +25%.
    p = price_after_trade(Decimal("124.90"), Decimal(100), Decimal(10_000), Decimal(50_000), is_buy=True)
    assert p == Decimal("125.0000")
    p = price_after_trade(Decimal("75.10"), Decimal(100), Decimal(10_000), Decimal(50_000), is_buy=False)
    assert p == Decimal("75.0000")


def test_trades_never_yank_price_back_to_band_after_a_match_surge():
    # A match pushed the price to +40%. A buy must not drag it down to +25%.
    p = price_after_trade(Decimal(140), Decimal(100), Decimal(100), Decimal(50_000), is_buy=True)
    assert p == Decimal("140.0000")
    # A sell is free to move it down from there.
    p = price_after_trade(Decimal(140), Decimal(100), Decimal(100), Decimal(50_000), is_buy=False)
    assert p < Decimal(140)


def test_change_pct():
    assert change_pct(Decimal(110), Decimal(100)) == pytest.approx(10.0)
    assert change_pct(Decimal(90), Decimal(0)) == 0.0
