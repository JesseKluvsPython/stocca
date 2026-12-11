"""Leaderboard backed by the in-memory heap engine."""

from fastapi import APIRouter, Query

from app.core.deps import OptionalUser
from app.schemas.leaderboard import LeaderboardOut, LeaderboardRow
from app.services.leaderboard import leaderboard

router = APIRouter(prefix="/api/leaderboard", tags=["leaderboard"])


@router.get("", response_model=LeaderboardOut)
async def get_leaderboard(user: OptionalUser, limit: int = Query(100, ge=1, le=1000)) -> LeaderboardOut:
    rows = leaderboard.rankings(max_age_seconds=1.0)
    me = leaderboard.rank_of(user.id) if user else None
    return LeaderboardOut(
        rows=[LeaderboardRow(**r.to_dict()) for r in rows[:limit]],
        me=LeaderboardRow(**me.to_dict()) if me else None,
        total_users=len(rows),
        computed_at=leaderboard.snapshot_at,
        algorithm="max-heap via heapq: heapify O(N) + N pops O(N log N); top-K via heapq.nlargest O(N log K)",
    )


@router.get("/top", response_model=list[LeaderboardRow])
async def top_k(k: int = Query(10, ge=1, le=100)) -> list[LeaderboardRow]:
    """Top K only, using a size-K min-heap (O(N log K)) instead of a full sort."""
    return [LeaderboardRow(**r.to_dict()) for r in leaderboard.top_k(k)]
