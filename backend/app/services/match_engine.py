"""Turns match results into price moves (shared by the simulator and the real API sync).

Flow for a batch of results:
1. One transaction: lock the affected player rows (sorted by id, to avoid
   deadlocks), compute each new price with `pricing_engine.apply_performance`,
   insert the `match_performances` row and a `MATCH_UPDATE` price-history row.
2. After commit: push the new prices into the in-memory price map, recompute
   the leaderboard and broadcast a "matchday" event to every browser.

Re-processing the same result is a no-op (unique constraint on
player + match date + opponent), so an API poll that sees a fixture twice
never double-counts it.
"""

import contextlib
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import MatchPerformance, Player, PlayerPriceHistory, PriceTrigger
from app.services import pricing_engine
from app.services.leaderboard import leaderboard
from app.services.market_state import market
from app.services.realtime import manager
from app.services.trading import _player_locks


@dataclass(frozen=True, slots=True)
class PerformanceInput:
    """One player's line from one finished match."""

    player_id: int
    match_date: datetime
    opponent: str
    goals: int
    assists: int
    rating: float
    minutes_played: int
    clean_sheet: bool = False
    competition: str | None = None
    result: str | None = None


@dataclass(frozen=True, slots=True)
class AppliedPerformance:
    player_id: int
    name: str
    team: str
    old_price: Decimal
    new_price: Decimal
    impact_pct: float
    goals: int
    assists: int
    rating: float
    opponent: str
    result: str | None

    def to_dict(self) -> dict:
        return {
            "player_id": self.player_id,
            "name": self.name,
            "team": self.team,
            "old_price": float(self.old_price),
            "new_price": float(self.new_price),
            "impact_pct": round(self.impact_pct, 3),
            "goals": self.goals,
            "assists": self.assists,
            "rating": self.rating,
            "opponent": self.opponent,
            "result": self.result,
        }


async def apply_match_results(session: AsyncSession, results: list[PerformanceInput], *, broadcast: bool = True) -> list[AppliedPerformance]:
    """Apply a batch of match results atomically and return what changed."""
    if not results:
        return []
    player_ids = sorted({r.player_id for r in results})
    applied: list[AppliedPerformance] = []

    async with contextlib.AsyncExitStack() as stack:
        for pid in player_ids:  # same order as trades use -> no lock-order inversion
            await stack.enter_async_context(_player_locks[pid])

        if session.in_transaction():
            await session.commit()
        async with session.begin():
            players = {
                p.id: p
                for p in (
                    await session.execute(select(Player).where(Player.id.in_(player_ids)).order_by(Player.id).with_for_update())
                ).scalars()
            }
            existing = set(
                (
                    await session.execute(
                        select(MatchPerformance.player_id, MatchPerformance.match_date, MatchPerformance.opponent).where(
                            MatchPerformance.player_id.in_(player_ids)
                        )
                    )
                ).all()
            )
            for r in results:
                player = players.get(r.player_id)
                if player is None or (r.player_id, r.match_date, r.opponent) in existing:
                    continue
                stats = pricing_engine.MatchStats(
                    position=player.position,
                    rating=r.rating,
                    goals=r.goals,
                    assists=r.assists,
                    minutes_played=r.minutes_played,
                    clean_sheet=r.clean_sheet,
                )
                old_price = Decimal(player.current_price)
                new_price, delta = pricing_engine.apply_performance(old_price, stats)
                player.current_price = new_price
                session.add(
                    MatchPerformance(
                        player_id=r.player_id,
                        match_date=r.match_date,
                        opponent=r.opponent,
                        competition=r.competition,
                        result=r.result,
                        goals=r.goals,
                        assists=r.assists,
                        clean_sheet=r.clean_sheet,
                        match_rating=Decimal(str(round(r.rating, 1))),
                        minutes_played=r.minutes_played,
                        price_impact_pct=Decimal(str(round(delta * 100, 4))),
                    )
                )
                session.add(
                    PlayerPriceHistory(
                        player_id=r.player_id, price=new_price, trigger_reason=PriceTrigger.MATCH_UPDATE.value, recorded_at=r.match_date
                    )
                )
                existing.add((r.player_id, r.match_date, r.opponent))
                applied.append(
                    AppliedPerformance(r.player_id, player.name, player.team, old_price, new_price, delta * 100,
                                       r.goals, r.assists, r.rating, r.opponent, r.result)
                )

        for a in applied:
            await market.apply_price(a.player_id, a.new_price)

    leaderboard.recompute()
    if broadcast and applied:
        movers = sorted(applied, key=lambda a: abs(a.impact_pct), reverse=True)[:10]
        await manager.broadcast({"type": "matchday", "data": {"players": len(applied), "movers": [m.to_dict() for m in movers]}})
    return applied
