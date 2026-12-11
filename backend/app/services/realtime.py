"""WebSocket hub: pushes live price ticks, leaderboard updates and events.

Browsers connect once to `/ws/market` and then receive JSON messages:

    {"type": "ticks",       "data": [{"id": 7, "price": 151.2, "change_pct": 2.1, ...}]}
    {"type": "leaderboard", "data": [{"rank": 1, "username": "...", ...}], "at": "..."}
    {"type": "trade",       "data": {"username": "...", "player_id": 7, "side": "BUY", ...}}
    {"type": "matchday",    "data": {"matches": 28, "movers": [...]}}

Instead of broadcasting on every single trade (which could flood clients),
`broadcast_loop` batches: once per `tick_interval_seconds` it sends only the
players whose price changed (the "dirty set" kept by the price map).
"""

import asyncio
import contextlib
import json
import logging
from datetime import UTC, datetime

from fastapi import WebSocket

from app.core.config import settings
from app.services.leaderboard import leaderboard
from app.services.market_state import market

log = logging.getLogger(__name__)


class ConnectionManager:
    """Tracks open WebSocket connections and fans messages out to all of them."""

    def __init__(self) -> None:
        self._clients: set[WebSocket] = set()

    async def connect(self, ws: WebSocket) -> None:
        await ws.accept()
        self._clients.add(ws)

    def disconnect(self, ws: WebSocket) -> None:
        self._clients.discard(ws)

    @property
    def count(self) -> int:
        return len(self._clients)

    async def broadcast(self, message: dict) -> None:
        """Send one message to every client, dropping any that have gone away."""
        if not self._clients:
            return
        payload = json.dumps(message, default=str)
        dead: list[WebSocket] = []
        for ws in list(self._clients):
            try:
                await ws.send_text(payload)
            except Exception:  # noqa: BLE001 - any send failure means the socket is gone
                dead.append(ws)
        for ws in dead:
            self.disconnect(ws)


manager = ConnectionManager()


def leaderboard_message(limit: int = 100) -> dict:
    rows = leaderboard.rankings(max_age_seconds=0.5)[:limit]
    return {"type": "leaderboard", "data": [r.to_dict() for r in rows], "at": datetime.now(UTC).isoformat()}


async def broadcast_loop() -> None:
    """Background task: batch and push price ticks and leaderboard updates."""
    last_board = 0.0
    loop = asyncio.get_running_loop()
    while True:
        try:
            await asyncio.sleep(settings.tick_interval_seconds)
            dirty = market.pop_dirty()
            if dirty:
                await manager.broadcast({"type": "ticks", "data": [s.to_tick() for s in dirty]})
            now = loop.time()
            if now - last_board >= settings.leaderboard_interval_seconds:
                last_board = now
                leaderboard.recompute()
                await manager.broadcast(leaderboard_message())
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001 - keep the loop alive whatever happens
            log.exception("broadcast loop iteration failed")


def start_broadcast_loop() -> asyncio.Task:
    return asyncio.create_task(broadcast_loop(), name="stocca-broadcast")


async def stop_task(task: asyncio.Task | None) -> None:
    if task is None:
        return
    task.cancel()
    with contextlib.suppress(asyncio.CancelledError):
        await task
