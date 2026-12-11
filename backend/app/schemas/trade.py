from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.common import Money


class TradeRequest(BaseModel):
    player_id: int
    side: Literal["BUY", "SELL"]
    quantity: Decimal = Field(gt=0, max_digits=18, decimal_places=6)


class TradeOut(BaseModel):
    id: int
    player_id: int
    player_name: str
    team: str
    position: str
    trade_type: str
    quantity: float
    execution_price: float
    total_amount: float
    timestamp: datetime


class TradeExecution(BaseModel):
    trade: TradeOut
    cash_balance: Money
    holding_quantity: float
    average_buy_price: float | None
    new_market_price: float
