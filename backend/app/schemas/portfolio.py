from pydantic import BaseModel


class HoldingOut(BaseModel):
    player_id: int
    name: str
    team: str
    position: str
    quantity: float
    average_buy_price: float
    current_price: float
    change_pct: float
    market_value: float
    cost_basis: float
    unrealized_pnl: float
    unrealized_pnl_pct: float
    allocation_pct: float


class PortfolioSummary(BaseModel):
    net_worth: float
    cash: float
    equity_value: float
    total_invested: float
    unrealized_pnl: float
    all_time_return: float
    all_time_return_pct: float
    day_change: float
    starting_cash: float
    rank: int | None
    total_users: int


class Portfolio(BaseModel):
    summary: PortfolioSummary
    holdings: list[HoldingOut]
