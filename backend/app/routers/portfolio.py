"""Portfolio valuation for the logged-in user."""

from decimal import Decimal

from fastapi import APIRouter
from sqlalchemy import select

from app.core.config import settings
from app.core.deps import CurrentUser, SessionDep
from app.models import Holding, Player
from app.schemas.portfolio import HoldingOut, Portfolio, PortfolioSummary
from app.services.leaderboard import leaderboard
from app.services.market_state import market

router = APIRouter(prefix="/api/portfolio", tags=["portfolio"])


@router.get("", response_model=Portfolio)
async def get_portfolio(user: CurrentUser, session: SessionDep) -> Portfolio:
    """Value every holding with O(1) price-map lookups (no price queries)."""
    rows = (await session.execute(
        select(Holding, Player).join(Player, Player.id == Holding.player_id)
        .where(Holding.user_id == user.id, Holding.quantity > 0)
    )).all()

    cash = Decimal(user.cash_balance)
    holdings: list[dict] = []
    equity = invested = day_change = Decimal(0)
    for h, p in rows:
        state = market.get(p.id)
        price = state.price if state else Decimal(p.current_price)
        prev = state.previous_close if state else Decimal(p.previous_close_price)
        qty, avg = Decimal(h.quantity), Decimal(h.average_buy_price)
        value, cost = qty * price, qty * avg
        equity += value
        invested += cost
        day_change += qty * (price - prev)
        holdings.append({"h": h, "p": p, "price": price, "value": value, "cost": cost,
                         "change": state.change_pct if state else 0.0})

    net = cash + equity
    out_rows = [
        HoldingOut(
            player_id=r["p"].id, name=r["p"].name, team=r["p"].team, position=r["p"].position,
            quantity=float(r["h"].quantity), average_buy_price=float(r["h"].average_buy_price), current_price=float(r["price"]),
            change_pct=round(r["change"], 3), market_value=round(float(r["value"]), 2), cost_basis=round(float(r["cost"]), 2),
            unrealized_pnl=round(float(r["value"] - r["cost"]), 2),
            unrealized_pnl_pct=round(float((r["value"] - r["cost"]) / r["cost"] * 100), 3) if r["cost"] else 0.0,
            allocation_pct=round(float(r["value"] / equity * 100), 3) if equity else 0.0,
        )
        for r in holdings
    ]
    out_rows.sort(key=lambda r: r.market_value, reverse=True)

    start = Decimal(settings.starting_cash)
    ranked = leaderboard.rank_of(user.id)
    return Portfolio(
        summary=PortfolioSummary(
            net_worth=round(float(net), 2), cash=float(cash), equity_value=round(float(equity), 2),
            total_invested=round(float(invested), 2), unrealized_pnl=round(float(equity - invested), 2),
            all_time_return=round(float(net - start), 2), all_time_return_pct=round(float((net - start) / start * 100), 3),
            day_change=round(float(day_change), 2), starting_cash=float(start),
            rank=ranked.rank if ranked else None, total_users=len(leaderboard),
        ),
        holdings=out_rows,
    )
