"""Application settings.

All configuration is read from environment variables (or a `.env` file) through
pydantic-settings, so the same code runs locally, in Docker and in tests.
Every tunable number in the pricing engine lives here, which keeps the
algorithm code free of magic constants.
"""

from decimal import Decimal
from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed settings object. Field names map to UPPER_CASE env vars."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # --- App -----------------------------------------------------------------
    app_name: str = "Stocca"
    environment: Literal["development", "production", "test"] = "development"
    cors_origins: list[str] = Field(
        default_factory=lambda: ["http://localhost:5173", "http://127.0.0.1:5173"]
    )

    # --- Database ------------------------------------------------------------
    database_url: str = "postgresql+asyncpg://stocca:stocca@localhost:5432/stocca"

    # --- Auth ----------------------------------------------------------------
    jwt_secret: str = "dev-only-secret-change-me-in-production-0123456789"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 60 * 24 * 7  # one week keeps demo sessions alive

    # --- Wallet --------------------------------------------------------------
    starting_cash: Decimal = Decimal("10000.00")

    # --- Pricing engine: match performance -----------------------------------
    rating_baseline: float = 6.5          # a 6.5 rating moves the price 0%
    rating_weight: float = 0.025          # +/-2.5% per rating point from baseline
    strong_rating_threshold: float = 8.5  # ratings at or above this get a surge bonus
    strong_rating_bonus: float = 0.02
    weak_rating_threshold: float = 5.5    # ratings below this get an extra dip
    weak_rating_penalty: float = 0.015
    did_not_play_penalty: float = 0.005   # unused squad player drifts down slightly
    match_circuit_breaker: float = 0.15   # one match can move a price at most +/-15%

    # --- Pricing engine: supply and demand -----------------------------------
    impact_coefficient: float = 5.0       # price impact = coef * shares / liquidity
    max_trade_impact: float = 0.02        # one order moves the price at most 2%
    daily_circuit_breaker: float = 0.25   # trades cannot push price >25% from prev close
    price_floor: Decimal = Decimal("1.00")

    # --- Live feed / background jobs -----------------------------------------
    data_provider: Literal["simulator", "api_football"] = "simulator"
    api_football_key: str = ""
    api_football_base_url: str = "https://v3.football.api-sports.io"
    api_football_season: int = 2026
    api_football_leagues: list[int] = Field(default_factory=lambda: [39, 140, 78, 135, 61, 2])
    sync_interval_minutes: int = 30
    demo_bots_enabled: bool = True        # demo accounts place small random trades
    demo_bot_interval_seconds: int = 20
    tick_interval_seconds: float = 1.0    # how often price ticks are pushed over WS
    leaderboard_interval_seconds: float = 3.0
    scheduler_enabled: bool = True


@lru_cache
def get_settings() -> Settings:
    """Return a cached Settings instance (read the environment once)."""
    return Settings()


settings = get_settings()
