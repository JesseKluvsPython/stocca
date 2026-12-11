"""Match Simulator: realistic random matchdays so the app works without an API key.

How a simulated matchday is built
---------------------------------
1. Group tracked players by club. Pair clubs from the same league against each
   other (Arsenal vs Liverpool); a club left without a partner plays a real
   opponent from `OPPONENTS` (Inter Miami vs LA Galaxy).
2. Draw each side's goals from a Poisson distribution (mean ~1.45, the
   long-run average in top leagues).
3. Hand each goal to a scorer: tracked forwards are most likely, then
   midfielders, then defenders, and a big "someone else in the squad" weight,
   because we only track a few players per club. Assists work the same way.
4. Minutes: most start and play 60-90, some come off the bench, a few do
   not play at all.
5. Match rating: normal around 6.7, plus a bump for goals, assists, clean
   sheets and wins, minus a bit for losses, clipped to 3.0-10.0.

The output is a list of `PerformanceInput`, the exact same shape the real
API-Football sync produces, so both feed the same `match_engine`.
"""

import math
import random
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime

from app.seed.players_data import OPPONENTS
from app.services.match_engine import PerformanceInput

SCORER_WEIGHT = {"FWD": 0.30, "MID": 0.12, "DEF": 0.04, "GK": 0.0}
ASSIST_WEIGHT = {"FWD": 0.14, "MID": 0.20, "DEF": 0.07, "GK": 0.005}
REST_OF_SQUAD_WEIGHT = 0.55


@dataclass(frozen=True, slots=True)
class SimPlayer:
    player_id: int
    team: str
    league: str
    position: str


def poisson(rng: random.Random, lam: float) -> int:
    """Knuth's method: count events until the running product drops below e^-lambda."""
    threshold, k, p = math.exp(-lam), 0, 1.0
    while True:
        p *= rng.random()
        if p <= threshold:
            return k
        k += 1


def _pick(rng: random.Random, players: list[SimPlayer], weights: dict[str, float], exclude: int | None = None) -> SimPlayer | None:
    """Weighted pick among on-pitch tracked players, or None for 'someone else'."""
    pool = [(p, weights[p.position]) for p in players if p.player_id != exclude and weights[p.position] > 0]
    total = sum(w for _, w in pool) + REST_OF_SQUAD_WEIGHT
    roll = rng.random() * total
    for p, w in pool:
        roll -= w
        if roll <= 0:
            return p
    return None


def _minutes(rng: random.Random) -> int:
    roll = rng.random()
    if roll < 0.06:
        return 0  # unused substitute / rested
    if roll < 0.16:
        return rng.randint(8, 35)  # came off the bench
    if roll < 0.40:
        return rng.randint(60, 85)  # subbed off
    return 90


def simulate_matchday(players: list[SimPlayer], when: datetime, rng: random.Random | None = None,
                      competition_suffix: str = "") -> list[PerformanceInput]:
    """Generate one round of fixtures for every tracked club."""
    rng = rng or random.Random()
    by_team: dict[str, list[SimPlayer]] = defaultdict(list)
    league_of: dict[str, str] = {}
    for p in players:
        by_team[p.team].append(p)
        league_of[p.team] = p.league

    teams_by_league: dict[str, list[str]] = defaultdict(list)
    for team, league in league_of.items():
        teams_by_league[league].append(team)

    fixtures: list[tuple[str, str | None, str]] = []  # (home, away_tracked_or_None, opponent_name)
    for league, teams in teams_by_league.items():
        rng.shuffle(teams)
        while len(teams) >= 2 and rng.random() < 0.75:
            home, away = teams.pop(), teams.pop()
            fixtures.append((home, away, away))
        pool = list(OPPONENTS.get(league, ["Opponent FC"]))
        rng.shuffle(pool)
        for i, team in enumerate(teams):  # each leftover club gets a different opponent
            fixtures.append((team, None, pool[i % len(pool)]))

    out: list[PerformanceInput] = []
    for home, away, opponent_name in fixtures:
        home_goals, away_goals = poisson(rng, 1.55), poisson(rng, 1.30)
        league = league_of[home]
        comp = league + competition_suffix
        sides = [(home, home_goals, away_goals, opponent_name)]
        if away is not None:
            sides.append((away, away_goals, home_goals, home))
        for team, scored, conceded, opp in sides:
            squad = by_team[team]
            minutes = {p.player_id: _minutes(rng) for p in squad}
            on_pitch = [p for p in squad if minutes[p.player_id] > 0]
            goals: dict[int, int] = defaultdict(int)
            assists: dict[int, int] = defaultdict(int)
            for _ in range(scored):
                scorer = _pick(rng, on_pitch, SCORER_WEIGHT)
                if scorer:
                    goals[scorer.player_id] += 1
                if rng.random() < 0.75:
                    helper = _pick(rng, on_pitch, ASSIST_WEIGHT, exclude=scorer.player_id if scorer else None)
                    if helper:
                        assists[helper.player_id] += 1
            outcome = "W" if scored > conceded else "L" if scored < conceded else "D"
            for p in squad:
                mins = minutes[p.player_id]
                clean = conceded == 0 and mins >= 60
                if mins == 0:
                    rating = 0.0
                else:
                    rating = rng.gauss(6.2, 0.6)
                    rating += 0.9 * goals[p.player_id] + 0.5 * assists[p.player_id]
                    rating += 0.35 if clean and p.position in ("DEF", "GK") else 0
                    rating += {"W": 0.25, "D": 0.0, "L": -0.35}[outcome]
                    rating -= 0.25 * max(0, conceded - 2) if p.position in ("DEF", "GK") else 0
                    if mins < 30:  # short cameos regress toward average
                        rating = 6.3 + (rating - 6.3) * 0.5
                    rating = round(min(10.0, max(3.0, rating)), 1)
                out.append(
                    PerformanceInput(
                        player_id=p.player_id,
                        match_date=when,
                        opponent=opp,
                        goals=goals[p.player_id],
                        assists=assists[p.player_id],
                        rating=rating,
                        minutes_played=mins,
                        clean_sheet=clean,
                        competition=comp,
                        result=f"{outcome} {scored}-{conceded}",
                    )
                )
    return out
