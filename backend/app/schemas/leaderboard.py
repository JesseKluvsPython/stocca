from datetime import datetime

from pydantic import BaseModel


class LeaderboardRow(BaseModel):
    rank: int
    user_id: int
    username: str
    net_worth: float
    cash: float
    equity: float
    return_pct: float
    is_demo: bool


class LeaderboardOut(BaseModel):
    rows: list[LeaderboardRow]
    me: LeaderboardRow | None
    total_users: int
    computed_at: datetime | None
    algorithm: str
