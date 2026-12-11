from datetime import datetime

from pydantic import BaseModel

from app.schemas.common import Money


class PlayerOut(BaseModel):
    id: int
    name: str
    team: str
    league: str
    position: str
    nationality: str | None
    avatar_url: str | None
    current_price: Money
    previous_close_price: Money
    change_pct: float
    volume_24h: float
    trades_24h: int
    market_cap: float
    sparkline: list[float] = []


class SeasonStats(BaseModel):
    appearances: int
    goals: int
    assists: int
    avg_rating: float
    clean_sheets: int


class PlayerDetail(PlayerOut):
    base_valuation: Money
    total_shares_circulating: Money
    net_volume_24h: float
    day_high: float
    day_low: float
    all_time_high: float
    all_time_low: float
    stats: SeasonStats
    my_quantity: float = 0.0
    my_average_price: float | None = None


class PricePoint(BaseModel):
    t: datetime
    price: float
    reason: str


class Candle(BaseModel):
    t: datetime
    open: float
    high: float
    low: float
    close: float


class PriceHistory(BaseModel):
    player_id: int
    range: str
    points: list[PricePoint]
    candles: list[Candle]


class MatchOut(BaseModel):
    id: int
    match_date: datetime
    opponent: str
    competition: str | None
    result: str | None
    goals: int
    assists: int
    clean_sheet: bool
    match_rating: float
    minutes_played: int
    price_impact_pct: float


class TickerItem(BaseModel):
    id: int
    name: str
    team: str
    position: str
    price: float
    change_pct: float
    trades_24h: int
    volume_24h: float


class MarketSummary(BaseModel):
    gainers: list[TickerItem]
    losers: list[TickerItem]
    most_traded: list[TickerItem]
    players: int
    advancing: int
    declining: int
