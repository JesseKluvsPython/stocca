"""Hybrid pricing engine.

A player's share price moves for exactly two reasons, and this module holds the
math for both. Every function here is *pure* (no database, no I/O): it takes
numbers in and returns numbers out. That makes the rules easy to unit test and
easy to explain.

1. Performance multiplier (after a match)
   ---------------------------------------
   delta = rating_part + goal_part + assist_part + clean_sheet_part
   then scaled by how much of the match the player was on the pitch, and
   clamped by a per-match circuit breaker (default +/-15%).

   * Rating: 6.5 is neutral. Each point above or below moves the price 2.5%.
     8.5+ adds a "surge" bonus, below 5.5 adds an extra dip.
   * Goals: +3% (forward) up to +6% (goalkeeper) per goal. A goal from a
     defender is rarer than a goal from a striker, so it is worth more.
   * Assists: +2% (forward) up to +4% (goalkeeper) per assist.
   * Clean sheet: defenders +2%, goalkeepers +3% (only if they played 60+ min).
   * Minutes: the rating part is multiplied by minutes/90, so a 10-minute cameo
     cannot swing the price like a full 90. Did not play at all: small -0.5%.

2. Supply and demand (every trade)
   --------------------------------
   impact = impact_coefficient * shares_traded / total_shares_circulating
   * BUY pushes the price up by `impact`, SELL pushes it down.
   * One order can move the price at most +/-2% (max_trade_impact).
   * Across the day, trades cannot push the price more than +/-25% away from
     the previous close (daily circuit breaker), like real exchanges halt
     runaway stocks.
   * Price never falls below a $1.00 floor.
"""

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

from app.core.config import Settings, settings as default_settings

PRICE_QUANT = Decimal("0.0001")
CENT = Decimal("0.01")

# Per-goal and per-assist bonuses by position (the spec's +3..6% and +2..4%).
GOAL_BONUS: dict[str, float] = {"FWD": 0.03, "MID": 0.04, "DEF": 0.05, "GK": 0.06}
ASSIST_BONUS: dict[str, float] = {"FWD": 0.02, "MID": 0.025, "DEF": 0.03, "GK": 0.04}
CLEAN_SHEET_BONUS: dict[str, float] = {"FWD": 0.0, "MID": 0.0, "DEF": 0.02, "GK": 0.03}


@dataclass(frozen=True, slots=True)
class MatchStats:
    """The stats from one match that the engine cares about."""

    position: str
    rating: float
    goals: int = 0
    assists: int = 0
    minutes_played: int = 90
    clean_sheet: bool = False


def clamp(value: float, low: float, high: float) -> float:
    """Keep `value` inside [low, high]."""
    return max(low, min(high, value))


def quantize_price(price: Decimal) -> Decimal:
    """Round a price to 4 decimal places (the database column precision)."""
    return price.quantize(PRICE_QUANT, rounding=ROUND_HALF_UP)


def quantize_cash(amount: Decimal) -> Decimal:
    """Round money to whole cents."""
    return amount.quantize(CENT, rounding=ROUND_HALF_UP)


def performance_delta(stats: MatchStats, cfg: Settings = default_settings) -> float:
    """Return the fractional price change for one match (0.05 means +5%).

    Example: a forward with a 8.7 rating, 1 goal, 90 minutes
        rating part  = (8.7 - 6.5) * 0.025 = 0.055, plus 0.02 surge = 0.075
        goal part    = 1 * 0.03            = 0.03
        total        = 0.105  -> +10.5%
    """
    if stats.minutes_played <= 0:
        return -cfg.did_not_play_penalty

    minutes_factor = clamp(stats.minutes_played / 90.0, 0.0, 1.0)

    rating_part = (stats.rating - cfg.rating_baseline) * cfg.rating_weight
    if stats.rating >= cfg.strong_rating_threshold:
        rating_part += cfg.strong_rating_bonus
    elif stats.rating < cfg.weak_rating_threshold:
        rating_part -= cfg.weak_rating_penalty
    rating_part *= minutes_factor

    goal_part = stats.goals * GOAL_BONUS[stats.position]
    assist_part = stats.assists * ASSIST_BONUS[stats.position]
    clean_sheet_part = CLEAN_SHEET_BONUS[stats.position] if stats.clean_sheet and stats.minutes_played >= 60 else 0.0

    total = rating_part + goal_part + assist_part + clean_sheet_part
    return clamp(total, -cfg.match_circuit_breaker, cfg.match_circuit_breaker)


def apply_performance(price: Decimal, stats: MatchStats, cfg: Settings = default_settings) -> tuple[Decimal, float]:
    """Apply a match to a price. Returns (new_price, delta_fraction)."""
    delta = performance_delta(stats, cfg)
    new_price = price * (Decimal(1) + Decimal(str(round(delta, 6))))
    return quantize_price(max(new_price, cfg.price_floor)), delta


def trade_impact(quantity: Decimal, liquidity: Decimal, cfg: Settings = default_settings) -> float:
    """Return the size of the price move one order causes (always >= 0).

    Proportional to the order's share of total liquidity, capped at
    `max_trade_impact`. Buying 100 shares of a player with 50,000 circulating
    shares: 5.0 * 100 / 50_000 = 0.01 -> 1%.
    """
    if liquidity <= 0:
        return cfg.max_trade_impact
    raw = cfg.impact_coefficient * float(quantity) / float(liquidity)
    return clamp(raw, 0.0, cfg.max_trade_impact)


def price_after_trade(
    price: Decimal,
    previous_close: Decimal,
    quantity: Decimal,
    liquidity: Decimal,
    is_buy: bool,
    cfg: Settings = default_settings,
) -> Decimal:
    """Return the new market price after one order executes.

    The order itself fills at `price` (the quote the user saw); this is the
    price the *next* trader will see.
    """
    impact = trade_impact(quantity, liquidity, cfg)
    direction = 1 if is_buy else -1
    raw = price * (Decimal(1) + Decimal(str(round(direction * impact, 8))))

    band = Decimal(str(cfg.daily_circuit_breaker))
    upper = previous_close * (Decimal(1) + band)
    lower = previous_close * (Decimal(1) - band)
    # A buy may push the price up to the upper band, a sell down to the lower
    # band. If a match already pushed the price past the band, trades in that
    # direction simply stop moving it (they never yank it back to the edge).
    if is_buy:
        bounded = min(raw, max(upper, price))
    else:
        bounded = max(raw, min(lower, price))

    return quantize_price(max(bounded, cfg.price_floor))


def change_pct(price: Decimal, previous_close: Decimal) -> float:
    """24h change as a percent (5.0 means +5%)."""
    if previous_close == 0:
        return 0.0
    return float((price - previous_close) / previous_close * 100)
