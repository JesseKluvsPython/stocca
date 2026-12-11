"""Background jobs, run by APScheduler inside the FastAPI process.

* `run_simulated_matchday`  - simulate a full round and reprice everyone (admin button).
* `run_api_sync`            - poll API-Football for finished matches (every N minutes).
* `daily_close`             - at 00:00 UTC, today's price becomes "previous close".
* `demo_bot_trade`          - a seeded demo account places one small trade, so the
                              market tape and leaderboard keep moving during a demo.
"""

import logging
import random
from datetime import UTC, datetime
from decimal import Decimal

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from sqlalchemy import select, update

from app.core.config import settings
from app.core.database import SessionLocal
from app.models import Holding, Player, TradeType, User
from app.services import trading
from app.services.football_api import FootballAPIError, sync_recent_matches
from app.services.match_engine import AppliedPerformance, apply_match_results
from app.services.market_state import market
from app.services.realtime import manager
from app.services.simulator import SimPlayer, simulate_matchday

log = logging.getLogger(__name__)


async def run_simulated_matchday(seed: int | None = None) -> list[AppliedPerformance]:
    """Simulate one matchday for every active player and apply it."""
    async with SessionLocal() as session:
        players = (await session.execute(select(Player).where(Player.is_active.is_(True)))).scalars().all()
        sim_players = [SimPlayer(p.id, p.team, p.league, p.position) for p in players]
        await session.commit()
        results = simulate_matchday(sim_players, datetime.now(UTC), random.Random(seed))
        return await apply_match_results(session, results)


async def run_api_sync(days_back: int = 1) -> list[AppliedPerformance]:
    async with SessionLocal() as session:
        return await sync_recent_matches(session, days_back=days_back)


async def _scheduled_api_sync() -> None:
    try:
        await run_api_sync()
    except FootballAPIError as exc:
        log.warning("Scheduled API sync skipped: %s", exc)


async def daily_close() -> None:
    """Roll the trading day: previous_close_price := current_price for every player."""
    async with SessionLocal() as session, session.begin():
        await session.execute(update(Player).values(previous_close_price=Player.current_price))
    await market.roll_daily_close()
    log.info("Daily close rolled for %d players", len(market))


async def demo_bot_trade(rng: random.Random | None = None) -> None:
    """One seeded demo account makes one small, plausible trade.

    Bots lean toward momentum (buying players that are up today) and take
    profits on holdings, which gives the tape a realistic rhythm.
    """
    rng = rng or random.Random()
    async with SessionLocal() as session:
        bots = (await session.execute(select(User).where(User.is_demo.is_(True), User.is_admin.is_(False)))).scalars().all()
        if not bots or not len(market):
            return
        bot = rng.choice(bots)
        holdings = (await session.execute(select(Holding).where(Holding.user_id == bot.id, Holding.quantity > 0))).scalars().all()
        cash = Decimal(bot.cash_balance)
        await session.commit()

        try:
            if holdings and (cash < 200 or rng.random() < 0.42):
                h = rng.choice(holdings)
                qty = (Decimal(h.quantity) * Decimal(str(rng.uniform(0.1, 0.6)))).quantize(Decimal("0.01"))
                if qty <= 0:
                    return
                result = await trading.execute_trade(session, bot.id, h.player_id, TradeType.SELL, qty)
            else:
                states = market.all()
                weights = [max(0.2, 1 + s.change_pct / 5) for s in states]
                target = rng.choices(states, weights=weights, k=1)[0]
                budget = min(cash * Decimal("0.15"), Decimal(str(rng.uniform(150, 900))))
                qty = (budget / target.price).quantize(Decimal("0.01"))
                if qty <= 0:
                    return
                result = await trading.execute_trade(session, bot.id, target.player_id, TradeType.BUY, qty)
        except trading.TradeError:
            return
        await manager.broadcast({"type": "trade", "data": {
            "username": bot.username, "player_id": result.trade.player_id, "side": result.trade.trade_type,
            "quantity": float(result.trade.quantity), "price": float(result.trade.execution_price),
            "at": datetime.now(UTC).isoformat(),
        }})


def build_scheduler() -> AsyncIOScheduler:
    scheduler = AsyncIOScheduler(timezone="UTC")
    scheduler.add_job(daily_close, "cron", hour=0, minute=0, id="daily_close", coalesce=True)
    if settings.data_provider == "api_football" and settings.api_football_key:
        scheduler.add_job(_scheduled_api_sync, "interval", minutes=settings.sync_interval_minutes, id="api_sync",
                          coalesce=True, max_instances=1)
    if settings.demo_bots_enabled:
        scheduler.add_job(demo_bot_trade, "interval", seconds=settings.demo_bot_interval_seconds, id="demo_bots",
                          coalesce=True, max_instances=1)
    return scheduler
