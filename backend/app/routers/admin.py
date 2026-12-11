"""Admin / dev control panel: simulate matchdays, sync real data, run jobs."""

from fastapi import APIRouter, HTTPException, Query, Request

from app.core.config import settings
from app.core.deps import AdminUser
from app.schemas.admin import AdminStatus, MatchdayResult, MoverOut
from app.services import jobs
from app.services.football_api import FootballAPIError
from app.services.leaderboard import leaderboard
from app.services.market_state import market
from app.services.match_engine import AppliedPerformance
from app.services.realtime import manager

router = APIRouter(prefix="/api/admin", tags=["admin"])


def _leader() -> str | None:
    top = leaderboard.top_k(1)
    return top[0].username if top else None


def _result(source: str, applied: list[AppliedPerformance], before: str | None) -> MatchdayResult:
    ordered = sorted(applied, key=lambda a: a.impact_pct, reverse=True)
    return MatchdayResult(
        source=source,
        players_updated=len(applied),
        biggest_gainers=[MoverOut(**a.to_dict()) for a in ordered[:8]],
        biggest_losers=[MoverOut(**a.to_dict()) for a in reversed(ordered[-8:]) if a.impact_pct < 0],
        leader_before=before,
        leader_after=_leader(),
    )


@router.post("/simulate-matchday", response_model=MatchdayResult)
async def simulate_matchday(_: AdminUser, seed: int | None = Query(None, description="Optional RNG seed for repeatable demos")) -> MatchdayResult:
    """Simulate a full round of fixtures for every player and reprice the market."""
    before = _leader()
    applied = await jobs.run_simulated_matchday(seed)
    return _result("simulator", applied, before)


@router.post("/sync", response_model=MatchdayResult)
async def sync_api(_: AdminUser, days_back: int = Query(1, ge=0, le=7)) -> MatchdayResult:
    """Pull finished matches from API-Football right now."""
    before = _leader()
    try:
        applied = await jobs.run_api_sync(days_back)
    except FootballAPIError as exc:
        raise HTTPException(400, str(exc)) from exc
    return _result("api_football", applied, before)


@router.post("/daily-close")
async def run_daily_close(_: AdminUser) -> dict:
    await jobs.daily_close()
    return {"ok": True, "players": len(market)}


@router.post("/bots")
async def toggle_bots(_: AdminUser, request: Request, enabled: bool = Query(...)) -> dict:
    scheduler = request.app.state.scheduler
    job = scheduler.get_job("demo_bots") if scheduler else None
    if job is None:
        if not enabled:
            return {"running": False}
        if scheduler is None:
            raise HTTPException(400, "Scheduler is disabled")
        scheduler.add_job(jobs.demo_bot_trade, "interval", seconds=settings.demo_bot_interval_seconds, id="demo_bots",
                          coalesce=True, max_instances=1)
        return {"running": True}
    if enabled:
        job.resume()
    else:
        job.pause()
    return {"running": enabled}


@router.get("/status", response_model=AdminStatus)
async def status(_: AdminUser, request: Request) -> AdminStatus:
    scheduler = request.app.state.scheduler
    job_list = scheduler.get_jobs() if scheduler else []
    bots = next((j for j in job_list if j.id == "demo_bots"), None)
    return AdminStatus(
        data_provider=settings.data_provider,
        api_key_configured=bool(settings.api_football_key),
        demo_bots_enabled=settings.demo_bots_enabled,
        demo_bots_running=bool(bots and bots.next_run_time),
        websocket_clients=manager.count,
        players_in_price_map=len(market),
        users_in_leaderboard=len(leaderboard),
        scheduled_jobs=[j.id for j in job_list],
    )
