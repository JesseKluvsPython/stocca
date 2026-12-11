"""WebSocket endpoint for live ticks."""

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.services.market_state import market
from app.services.realtime import leaderboard_message, manager

router = APIRouter(tags=["realtime"])


@router.websocket("/ws/market")
async def market_socket(ws: WebSocket) -> None:
    """Send a full snapshot on connect, then stream batched updates."""
    await manager.connect(ws)
    try:
        await ws.send_json({"type": "ticks", "data": [s.to_tick() for s in market.all()]})
        await ws.send_json(leaderboard_message())
        while True:
            # We don't expect client messages; this just notices disconnects.
            msg = await ws.receive_text()
            if msg == "ping":
                await ws.send_json({"type": "pong"})
    except WebSocketDisconnect:
        pass
    finally:
        manager.disconnect(ws)
