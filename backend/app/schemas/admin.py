from pydantic import BaseModel


class MoverOut(BaseModel):
    player_id: int
    name: str
    team: str
    old_price: float
    new_price: float
    impact_pct: float
    goals: int
    assists: int
    rating: float
    opponent: str
    result: str | None


class MatchdayResult(BaseModel):
    source: str
    players_updated: int
    biggest_gainers: list[MoverOut]
    biggest_losers: list[MoverOut]
    leader_before: str | None
    leader_after: str | None


class AdminStatus(BaseModel):
    data_provider: str
    api_key_configured: bool
    demo_bots_enabled: bool
    demo_bots_running: bool
    websocket_clients: int
    players_in_price_map: int
    users_in_leaderboard: int
    scheduled_jobs: list[str]
