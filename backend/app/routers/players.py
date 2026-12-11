"""Market data: player list, detail, price history, match log and ticker strips."""

import time
from collections import defaultdict
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import func, select

from app.core.deps import OptionalUser, SessionDep
from app.models import Holding, MatchPerformance, Player, PlayerPriceHistory
from app.schemas.player import (
    Candle, MarketSummary, MatchOut, PlayerDetail, PlayerOut, PriceHistory, PricePoint, SeasonStats, TickerItem,
)
from app.services.market_state import PlayerMarketState, market

router = APIRouter(prefix="/api", tags=["market"])

RANGES: dict[str, timedelta | None] = {"1D": timedelta(days=1), "1W": timedelta(days=7), "1M": timedelta(days=30), "ALL": None}
CANDLE_BUCKET: dict[str, timedelta] = {"1D": timedelta(minutes=30), "1W": timedelta(hours=4), "1M": timedelta(hours=12), "ALL": timedelta(days=1)}
MAX_POINTS = 500

# Sparklines change slowly, so cache them for a minute instead of querying per request.
_SPARK_TTL = 60.0
_spark_cache: tuple[float, dict[int, list[float]]] = (0.0, {})


async def _sparklines(session: SessionDep) -> dict[int, list[float]]:
    """Last 7 days of prices per player, ~28 points each (one per 6 hours)."""
    global _spark_cache
    cached_at, data = _spark_cache
    if time.monotonic() - cached_at < _SPARK_TTL and data:
        return data
    since = datetime.now(UTC) - timedelta(days=7)
    bucket = func.date_bin(timedelta(hours=6), PlayerPriceHistory.recorded_at, datetime(2000, 1, 1, tzinfo=UTC))
    rows = await session.execute(
        select(PlayerPriceHistory.player_id, bucket.label("b"), func.avg(PlayerPriceHistory.price))
        .where(PlayerPriceHistory.recorded_at >= since)
        .group_by(PlayerPriceHistory.player_id, "b")
        .order_by(PlayerPriceHistory.player_id, "b")
    )
    out: dict[int, list[float]] = defaultdict(list)
    for pid, _b, price in rows:
        out[pid].append(round(float(price), 2))
    _spark_cache = (time.monotonic(), out)
    return out


def _to_out(p: Player, s: PlayerMarketState | None, spark: list[float] | None = None) -> dict:
    price = s.price if s else Decimal(p.current_price)
    prev = s.previous_close if s else Decimal(p.previous_close_price)
    return {
        "id": p.id, "name": p.name, "team": p.team, "league": p.league, "position": p.position,
        "nationality": p.nationality, "avatar_url": p.avatar_url,
        "current_price": price, "previous_close_price": prev,
        "change_pct": round(s.change_pct, 3) if s else 0.0,
        "volume_24h": float(s.gross_volume_24h) if s else 0.0,
        "trades_24h": s.trade_count_24h if s else 0,
        "market_cap": float(price * Decimal(p.total_shares_circulating)),
        "sparkline": (spark or []) + [round(float(price), 2)],
    }


@router.get("/players", response_model=list[PlayerOut])
async def list_players(
    session: SessionDep,
    q: str | None = Query(None, description="Search name or team"),
    position: Literal["FWD", "MID", "DEF", "GK"] | None = None,
    league: str | None = None,
    sort: Literal["name", "price", "change", "volume", "market_cap"] = "market_cap",
    order: Literal["asc", "desc"] = "desc",
) -> list[dict]:
    """All active players with live prices from the O(1) price map."""
    stmt = select(Player).where(Player.is_active.is_(True))
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(Player.name.ilike(like) | Player.team.ilike(like))
    if position:
        stmt = stmt.where(Player.position == position)
    if league:
        stmt = stmt.where(Player.league == league)
    players = (await session.execute(stmt)).scalars().all()
    sparks = await _sparklines(session)
    rows = [_to_out(p, market.get(p.id), sparks.get(p.id)) for p in players]
    key = {"name": lambda r: r["name"], "price": lambda r: r["current_price"], "change": lambda r: r["change_pct"],
           "volume": lambda r: r["volume_24h"], "market_cap": lambda r: r["market_cap"]}[sort]
    rows.sort(key=key, reverse=order == "desc")
    return rows


@router.get("/leagues", response_model=list[str])
async def leagues(session: SessionDep) -> list[str]:
    return list((await session.execute(select(Player.league).distinct().order_by(Player.league))).scalars())


def _ticker(s: PlayerMarketState) -> TickerItem:
    return TickerItem(id=s.player_id, name=s.name, team=s.team, position=s.position, price=float(s.price),
                      change_pct=round(s.change_pct, 3), trades_24h=s.trade_count_24h, volume_24h=float(s.gross_volume_24h))


@router.get("/market/summary", response_model=MarketSummary)
async def market_summary(limit: int = Query(8, ge=1, le=30)) -> MarketSummary:
    """Ticker strips, computed from the price map with heap-based top-K (O(N log K))."""
    states = market.all()
    return MarketSummary(
        gainers=[_ticker(s) for s in market.top_gainers(limit)],
        losers=[_ticker(s) for s in market.top_losers(limit)],
        most_traded=[_ticker(s) for s in market.most_traded(limit)],
        players=len(states),
        advancing=sum(1 for s in states if s.change_pct > 0),
        declining=sum(1 for s in states if s.change_pct < 0),
    )


async def _get_player(session: SessionDep, player_id: int) -> Player:
    player = await session.get(Player, player_id)
    if player is None:
        raise HTTPException(404, "Player not found")
    return player


@router.get("/players/{player_id}", response_model=PlayerDetail)
async def player_detail(player_id: int, session: SessionDep, user: OptionalUser) -> dict:
    player = await _get_player(session, player_id)
    state = market.get(player_id)
    base = _to_out(player, state, (await _sparklines(session)).get(player_id))

    since = datetime.now(UTC) - timedelta(days=1)
    day_hi, day_lo = (await session.execute(
        select(func.max(PlayerPriceHistory.price), func.min(PlayerPriceHistory.price))
        .where(PlayerPriceHistory.player_id == player_id, PlayerPriceHistory.recorded_at >= since)
    )).one()
    ath, atl = (await session.execute(
        select(func.max(PlayerPriceHistory.price), func.min(PlayerPriceHistory.price)).where(PlayerPriceHistory.player_id == player_id)
    )).one()
    apps, goals, assists, avg_rating, clean = (await session.execute(
        select(func.count(), func.coalesce(func.sum(MatchPerformance.goals), 0), func.coalesce(func.sum(MatchPerformance.assists), 0),
               func.coalesce(func.avg(MatchPerformance.match_rating), 0),
               func.count().filter(MatchPerformance.clean_sheet.is_(True)))
        .where(MatchPerformance.player_id == player_id, MatchPerformance.minutes_played > 0)
    )).one()

    price = float(base["current_price"])
    my_qty, my_avg = 0.0, None
    if user is not None:
        holding = await session.scalar(select(Holding).where(Holding.user_id == user.id, Holding.player_id == player_id))
        if holding:
            my_qty, my_avg = float(holding.quantity), float(holding.average_buy_price)

    return {
        **base,
        "base_valuation": player.base_valuation,
        "total_shares_circulating": player.total_shares_circulating,
        "net_volume_24h": float(state.net_volume_24h) if state else 0.0,
        "day_high": max(float(day_hi or price), price),
        "day_low": min(float(day_lo or price), price),
        "all_time_high": max(float(ath or price), price),
        "all_time_low": min(float(atl or price), price),
        "stats": SeasonStats(appearances=apps, goals=goals, assists=assists, avg_rating=round(float(avg_rating), 2), clean_sheets=clean),
        "my_quantity": my_qty,
        "my_average_price": my_avg,
    }


@router.get("/players/{player_id}/history", response_model=PriceHistory)
async def price_history(player_id: int, session: SessionDep, range: Literal["1D", "1W", "1M", "ALL"] = "1M") -> PriceHistory:  # noqa: A002
    """Price points (downsampled to <= 500, match points always kept) plus OHLC candles."""
    await _get_player(session, player_id)
    now = datetime.now(UTC)
    span = RANGES[range]
    stmt = select(PlayerPriceHistory.recorded_at, PlayerPriceHistory.price, PlayerPriceHistory.trigger_reason).where(
        PlayerPriceHistory.player_id == player_id)
    start = now - span if span else None
    if start:
        stmt = stmt.where(PlayerPriceHistory.recorded_at >= start)
    rows = [(t, float(p), r) for t, p, r in (await session.execute(stmt.order_by(PlayerPriceHistory.recorded_at)))]

    if start is not None:
        # Anchor the chart at the left edge with the last price before the window.
        prior = (await session.execute(
            select(PlayerPriceHistory.price).where(PlayerPriceHistory.player_id == player_id, PlayerPriceHistory.recorded_at < start)
            .order_by(PlayerPriceHistory.recorded_at.desc()).limit(1)
        )).scalar_one_or_none()
        if prior is not None:
            rows.insert(0, (start, float(prior), "INITIAL"))
    live = market.price(player_id)
    if live is not None:
        rows.append((now, float(live), "LIVE"))

    candles = _candles(rows, CANDLE_BUCKET[range])
    if len(rows) > MAX_POINTS:
        step = len(rows) / MAX_POINTS
        keep = {int(i * step) for i in range(MAX_POINTS)} | {i for i, r in enumerate(rows) if r[2] == "MATCH_UPDATE"} | {len(rows) - 1}
        rows = [r for i, r in enumerate(rows) if i in keep]
    return PriceHistory(
        player_id=player_id, range=range,
        points=[PricePoint(t=t, price=round(p, 4), reason=r) for t, p, r in rows],
        candles=candles,
    )


def _candles(rows: list[tuple[datetime, float, str]], bucket: timedelta) -> list[Candle]:
    """Group consecutive prices into fixed time buckets: open/high/low/close each."""
    if not rows:
        return []
    width = bucket.total_seconds()
    out: list[Candle] = []
    current_key, o, h, lo, c = None, 0.0, 0.0, 0.0, 0.0
    for t, p, _ in rows:
        key = int(t.timestamp() // width)
        if key != current_key:
            if current_key is not None:
                out.append(Candle(t=datetime.fromtimestamp(current_key * width, UTC), open=o, high=h, low=lo, close=c))
            # Each candle opens where the previous one closed, like a real chart.
            o = c if current_key is not None else p
            current_key = key
            h, lo, c = max(o, p), min(o, p), p
        else:
            h, lo, c = max(h, p), min(lo, p), p
    out.append(Candle(t=datetime.fromtimestamp(current_key * width, UTC), open=o, high=h, low=lo, close=c))
    return out


@router.get("/players/{player_id}/matches", response_model=list[MatchOut])
async def match_log(player_id: int, session: SessionDep, limit: int = Query(20, ge=1, le=100)) -> list[dict]:
    await _get_player(session, player_id)
    rows = (await session.execute(
        select(MatchPerformance).where(MatchPerformance.player_id == player_id)
        .order_by(MatchPerformance.match_date.desc()).limit(limit)
    )).scalars()
    return [
        {"id": m.id, "match_date": m.match_date, "opponent": m.opponent, "competition": m.competition, "result": m.result,
         "goals": m.goals, "assists": m.assists, "clean_sheet": m.clean_sheet, "match_rating": float(m.match_rating),
         "minutes_played": m.minutes_played, "price_impact_pct": float(m.price_impact_pct)}
        for m in rows
    ]
