"""FastAPI application entry point.

Startup sequence (see `lifespan`):
1. Load every active player into the in-memory price map (O(1) lookups).
2. Load every user's cash and holdings into the leaderboard engine.
3. Start the WebSocket broadcast loop and the APScheduler jobs.
"""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import settings
from app.core.database import SessionLocal
from app.routers import admin, auth, leaderboard, players, portfolio, trades, ws
from app.services.jobs import build_scheduler
from app.services.leaderboard import leaderboard as board
from app.services.market_state import market
from app.services.realtime import start_broadcast_loop, stop_task

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("stocca")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    async with SessionLocal() as session:
        await market.load(session)
        await board.load(session)
    log.info("Price map loaded with %d players; leaderboard has %d users", len(market), len(board))

    app.state.broadcast_task = start_broadcast_loop()
    app.state.scheduler = None
    if settings.scheduler_enabled:
        app.state.scheduler = build_scheduler()
        app.state.scheduler.start()
    try:
        yield
    finally:
        if app.state.scheduler:
            app.state.scheduler.shutdown(wait=False)
        await stop_task(app.state.broadcast_task)


app = FastAPI(
    title="Stocca API",
    description="A virtual soccer stock market. Virtual money only.",
    version="1.0.0",
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware, allow_origins=settings.cors_origins, allow_credentials=True, allow_methods=["*"], allow_headers=["*"]
)

for r in (auth.router, players.router, trades.router, portfolio.router, leaderboard.router, admin.router, ws.router):
    app.include_router(r)


@app.get("/api/health", tags=["meta"])
async def health() -> dict:
    return {"status": "ok", "players": len(market), "users": len(board)}
