"""The match simulator should be deterministic per seed and statistically sane."""

import random
from datetime import UTC, datetime
from statistics import mean

from app.services.simulator import SimPlayer, poisson, simulate_matchday

PLAYERS = [
    SimPlayer(1, "Alpha FC", "Premier League", "FWD"), SimPlayer(2, "Alpha FC", "Premier League", "GK"),
    SimPlayer(3, "Beta FC", "Premier League", "MID"), SimPlayer(4, "Beta FC", "Premier League", "DEF"),
    SimPlayer(5, "Gamma", "MLS", "FWD"),
]
WHEN = datetime(2026, 12, 1, 19, tzinfo=UTC)


def test_same_seed_same_matchday():
    a = simulate_matchday(PLAYERS, WHEN, random.Random(7))
    b = simulate_matchday(PLAYERS, WHEN, random.Random(7))
    assert a == b


def test_every_player_gets_exactly_one_line():
    out = simulate_matchday(PLAYERS, WHEN, random.Random(1))
    assert sorted(r.player_id for r in out) == [1, 2, 3, 4, 5]


def test_stats_are_in_valid_ranges():
    rng = random.Random(3)
    for _ in range(300):
        for r in simulate_matchday(PLAYERS, WHEN, rng):
            assert 0 <= r.minutes_played <= 90
            assert 0.0 <= r.rating <= 10.0
            assert r.goals >= 0 and r.assists >= 0
            if r.minutes_played == 0:
                assert r.goals == 0 and r.assists == 0 and r.rating == 0.0
            if r.clean_sheet:
                assert r.result.endswith("-0")


def test_goalkeepers_do_not_score_and_forwards_score_most():
    rng = random.Random(11)
    goals = {1: 0, 2: 0}
    for _ in range(500):
        for r in simulate_matchday(PLAYERS, WHEN, rng):
            if r.player_id in goals:
                goals[r.player_id] += r.goals
    assert goals[2] == 0 and goals[1] > 50


def test_poisson_mean():
    rng = random.Random(5)
    assert abs(mean(poisson(rng, 1.5) for _ in range(20_000)) - 1.5) < 0.05
