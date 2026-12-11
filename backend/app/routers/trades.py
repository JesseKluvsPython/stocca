"""Placing orders and reading the trade ledger."""

import math
from datetime import UTC, datetime
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import func, select

from app.core.deps import CurrentUser, SessionDep
from app.models import Player, Trade, TradeType
from app.schemas.common import Page
from app.schemas.trade import TradeExecution, TradeOut, TradeRequest
from app.services import trading
from app.services.realtime import manager

router = APIRouter(prefix="/api/trades", tags=["trades"])


def _trade_out(t: Trade, p: Player) -> TradeOut:
    return TradeOut(id=t.id, player_id=p.id, player_name=p.name, team=p.team, position=p.position, trade_type=t.trade_type,
                    quantity=float(t.quantity), execution_price=float(t.execution_price), total_amount=float(t.total_amount),
                    timestamp=t.timestamp)


@router.post("", response_model=TradeExecution, status_code=201)
async def place_trade(body: TradeRequest, user: CurrentUser, session: SessionDep) -> TradeExecution:
    """Execute a market BUY or SELL at the live price (atomic; see services/trading.py)."""
    user_id, username = user.id, user.username
    try:
        result = await trading.execute_trade(session, user_id, body.player_id, TradeType(body.side), body.quantity)
    except trading.TradeError as exc:
        raise HTTPException(exc.status_code, exc.message) from exc

    player = await session.get(Player, body.player_id)
    trade = result.trade
    await session.refresh(trade)
    await manager.broadcast({"type": "trade", "data": {
        "username": username, "player_id": trade.player_id, "side": trade.trade_type, "quantity": float(trade.quantity),
        "price": float(trade.execution_price), "at": datetime.now(UTC).isoformat(),
    }})
    return TradeExecution(
        trade=_trade_out(trade, player),
        cash_balance=result.new_cash_balance,
        holding_quantity=float(result.new_quantity),
        average_buy_price=float(result.average_buy_price) if result.average_buy_price is not None else None,
        new_market_price=float(result.new_market_price),
    )


@router.get("", response_model=Page[TradeOut])
async def list_trades(
    user: CurrentUser,
    session: SessionDep,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    side: Literal["BUY", "SELL"] | None = None,
    player_id: int | None = None,
    q: str | None = None,
) -> Page[TradeOut]:
    """The logged-in user's executions, newest first, with filters and pagination."""
    filters = [Trade.user_id == user.id]
    if side:
        filters.append(Trade.trade_type == side)
    if player_id:
        filters.append(Trade.player_id == player_id)
    if q:
        filters.append(Player.name.ilike(f"%{q.strip()}%"))
    base = select(Trade, Player).join(Player, Player.id == Trade.player_id).where(*filters)
    total = await session.scalar(select(func.count()).select_from(base.subquery())) or 0
    rows = await session.execute(base.order_by(Trade.timestamp.desc(), Trade.id.desc()).offset((page - 1) * page_size).limit(page_size))
    return Page[TradeOut](
        items=[_trade_out(t, p) for t, p in rows], total=total, page=page, page_size=page_size,
        pages=max(1, math.ceil(total / page_size)),
    )


@router.get("/stats")
async def trade_stats(user: CurrentUser, session: SessionDep) -> dict:
    """Totals for the ledger header: count, buy and sell volume."""
    rows = await session.execute(
        select(Trade.trade_type, func.count(), func.coalesce(func.sum(Trade.total_amount), 0))
        .where(Trade.user_id == user.id).group_by(Trade.trade_type)
    )
    out = {"BUY": {"count": 0, "amount": 0.0}, "SELL": {"count": 0, "amount": 0.0}}
    for side, count, amount in rows:
        out[side] = {"count": count, "amount": float(Decimal(amount))}
    return out
