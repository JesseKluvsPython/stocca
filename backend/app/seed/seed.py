"""Seed the database so the market feels alive on first launch.

    python -m app.seed            # seed only if the database is empty
    python -m app.seed --reset    # wipe everything and seed again

What it creates (deterministic: the same random seed gives the same data):
* 60 real players with a starting price near their `base` valuation.
* 30 days of price history: a point every 2 hours (a gentle mean-reverting
  random walk standing in for order flow) plus a jump on every simulated
  matchday (~every 3.5 days), computed by the *real* pricing engine.
* `match_performances` rows for each of those matchdays.
* 18 DEMO trader accounts with varied strategies, plus a `demo` admin account.
  Their trades are replayed at historical prices so the ledger, holdings and
  leaderboard are consistent. These are fictional demo accounts, NOT real users.
"""

import argparse
import asyncio
import bisect
import random
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from sqlalchemy import func, insert, select, text

from app.core.config import settings
from app.core.database import SessionLocal
from app.core.security import hash_password
from app.models import Holding, MatchPerformance, Player, PlayerPriceHistory, Trade, User
from app.seed.players_data import PLAYERS
from app.services import pricing_engine
from app.services.simulator import SimPlayer, simulate_matchday

RNG_SEED = 2230
HISTORY_DAYS = 30
STEP = timedelta(hours=2)
DEMO_PASSWORD = "stocca123"

DEMO_TRADERS: list[tuple[str, str]] = [
    # (username, strategy)
    ("maya_trades", "momentum"), ("goalazo_gabe", "forwards"), ("cleansheet_cam", "keepers"),
    ("priya.fc", "diversified"), ("tiki_taka_tom", "la_liga"), ("nordic_nina", "concentrated"),
    ("leo_value", "value"), ("prem_pundit", "premier"), ("serie_a_sofia", "serie_a"),
    ("high_press_hank", "momentum"), ("wonderkid_wes", "young"), ("defensive_dana", "defenders"),
    ("bundesliga_ben", "bundesliga"), ("xg_xavier", "diversified"), ("ultra_uma", "concentrated"),
    ("park_the_bus", "cash_heavy"), ("rabona_rio", "forwards"), ("zonal_zoe", "value"),
]
YOUNG = {"Lamine Yamal", "Jamal Musiala", "Florian Wirtz", "Kenan Yıldız", "Michael Olise", "Cole Palmer", "Jude Bellingham", "Pedri"}


@dataclass
class Series:
    """A player's simulated price path: parallel lists of times and prices."""

    times: list[datetime] = field(default_factory=list)
    prices: list[Decimal] = field(default_factory=list)

    def at(self, t: datetime) -> Decimal:
        i = bisect.bisect_right(self.times, t) - 1
        return self.prices[max(i, 0)]


def _pick_universe(strategy: str, players: list[Player], rng: random.Random) -> list[Player]:
    filters = {
        "forwards": lambda p: p.position == "FWD",
        "keepers": lambda p: p.position in ("GK", "DEF"),
        "defenders": lambda p: p.position == "DEF",
        "la_liga": lambda p: p.league == "La Liga",
        "premier": lambda p: p.league == "Premier League",
        "serie_a": lambda p: p.league == "Serie A",
        "bundesliga": lambda p: p.league in ("Bundesliga", "Ligue 1"),
        "young": lambda p: p.name in YOUNG,
        "value": lambda p: float(p.base_valuation) < 70,
    }
    pool = [p for p in players if filters.get(strategy, lambda _p: True)(p)]
    size = {"concentrated": 3, "diversified": 10, "cash_heavy": 4}.get(strategy, 6)
    return rng.sample(pool, min(size, len(pool)))


async def seed(reset: bool = False) -> None:
    rng = random.Random(RNG_SEED)
    now = datetime.now(UTC).replace(microsecond=0)
    start = now - timedelta(days=HISTORY_DAYS)

    async with SessionLocal() as session:
        if reset:
            await session.execute(text(
                "TRUNCATE trades, holdings, player_price_history, match_performances, players, users RESTART IDENTITY CASCADE"))
            await session.commit()
        elif await session.scalar(select(func.count()).select_from(Player)):
            print("Database already seeded (use --reset to start over).")
            return

        # ---- players -----------------------------------------------------------------
        players: list[Player] = []
        for row in PLAYERS:
            base = Decimal(str(row["base"]))
            p0 = pricing_engine.quantize_price(base * Decimal(str(rng.uniform(0.86, 1.04))))
            players.append(Player(
                name=row["name"], team=row["team"], league=row["league"], position=row["position"],
                nationality=row["nationality"], current_price=p0, previous_close_price=p0, base_valuation=base,
                total_shares_circulating=Decimal(20_000 + int(row["base"]) * 300), is_active=True,
            ))
        session.add_all(players)
        await session.flush()

        # ---- 30 days of history ----------------------------------------------------------
        sim_players = [SimPlayer(p.id, p.team, p.league, p.position) for p in players]
        matchdays = []
        t = (start + timedelta(days=1)).replace(hour=19, minute=0, second=0)  # evening kick-offs
        while t < now - timedelta(hours=10):
            matchdays.append(t)
            t += timedelta(days=rng.choice([3, 4]), hours=rng.choice([-2, 0, 1]))
        if (now - matchdays[-1]) > timedelta(hours=20):
            matchdays.append((now - timedelta(hours=14)).replace(minute=0, second=0))

        price = {p.id: Decimal(p.current_price) for p in players}
        base = {p.id: Decimal(p.base_valuation) for p in players}
        series = {p.id: Series([start], [price[p.id]]) for p in players}
        history_rows: list[dict] = [
            {"player_id": p.id, "price": price[p.id], "trigger_reason": "INITIAL", "recorded_at": start} for p in players
        ]
        perf_rows: list[dict] = []
        pos = {p.id: p.position for p in players}

        step_t, md_index = start + STEP, 0
        while step_t <= now:
            while md_index < len(matchdays) and matchdays[md_index] <= step_t:
                when = matchdays[md_index]
                for r in simulate_matchday(sim_players, when, rng):
                    stats = pricing_engine.MatchStats(pos[r.player_id], r.rating, r.goals, r.assists, r.minutes_played, r.clean_sheet)
                    new_price, delta = pricing_engine.apply_performance(price[r.player_id], stats)
                    price[r.player_id] = new_price
                    series[r.player_id].times.append(when)
                    series[r.player_id].prices.append(new_price)
                    history_rows.append({"player_id": r.player_id, "price": new_price, "trigger_reason": "MATCH_UPDATE", "recorded_at": when})
                    perf_rows.append({
                        "player_id": r.player_id, "match_date": when, "opponent": r.opponent, "competition": r.competition,
                        "result": r.result, "goals": r.goals, "assists": r.assists, "clean_sheet": r.clean_sheet,
                        "match_rating": Decimal(str(r.rating)), "minutes_played": r.minutes_played,
                        "price_impact_pct": Decimal(str(round(delta * 100, 4))),
                    })
                md_index += 1
            for pid in price:
                # Order-flow noise with gentle pull back toward fundamental value.
                drift = 0.004 * float((base[pid] - price[pid]) / base[pid])
                shock = rng.gauss(0, 0.0045)
                new = pricing_engine.quantize_price(max(price[pid] * Decimal(str(1 + drift + shock)), settings.price_floor))
                price[pid] = new
                series[pid].times.append(step_t)
                series[pid].prices.append(new)
                history_rows.append({"player_id": pid, "price": new, "trigger_reason": "MARKET_TRADE", "recorded_at": step_t})
            step_t += STEP

        day_ago = now - timedelta(hours=24)
        for p in players:
            p.current_price = price[p.id]
            p.previous_close_price = series[p.id].at(day_ago)

        for chunk in range(0, len(history_rows), 5000):
            await session.execute(insert(PlayerPriceHistory), history_rows[chunk:chunk + 5000])
        await session.execute(insert(MatchPerformance), perf_rows)

        # ---- demo accounts and their trading history -------------------------------------------
        hashed = hash_password(DEMO_PASSWORD)
        accounts = [("demo", "diversified", True)] + [(u, s, False) for u, s in DEMO_TRADERS]
        trade_rows: list[dict] = []
        for username, strategy, is_admin in accounts:
            user = User(username=username, email=f"{username.replace('.', '_')}@example.com", hashed_password=hashed,
                        cash_balance=settings.starting_cash, is_admin=is_admin, is_demo=True,
                        created_at=start - timedelta(days=rng.randint(1, 20)))
            session.add(user)
            await session.flush()

            cash = Decimal(settings.starting_cash)
            book: dict[int, tuple[Decimal, Decimal]] = {}  # player_id -> (qty, avg)
            universe = _pick_universe(strategy, players, rng)
            deploy = {"cash_heavy": 0.35, "concentrated": 0.92}.get(strategy, rng.uniform(0.6, 0.88))
            n_trades = rng.randint(10, 26)
            times = sorted(start + timedelta(minutes=rng.randint(60, HISTORY_DAYS * 24 * 60 - 30)) for _ in range(n_trades))
            # Make sure every account traded recently so 24h volume looks alive.
            times[-1] = now - timedelta(minutes=rng.randint(5, 600))
            for i, when in enumerate(sorted(times)):
                target = rng.choice(universe)
                px = series[target.id].at(when)
                held = book.get(target.id)
                sell = held is not None and i > 3 and rng.random() < 0.28
                if sell:
                    qty = (held[0] * Decimal(str(rng.choice([0.25, 0.5, 1.0])))).quantize(Decimal("0.0001"))
                    if qty <= 0:
                        continue
                    total = pricing_engine.quantize_cash(qty * px)
                    cash += total
                    remaining = held[0] - qty
                    if remaining > 0:
                        book[target.id] = (remaining, held[1])
                    else:
                        book.pop(target.id)
                    side = "SELL"
                else:
                    budget = Decimal(str(round(float(settings.starting_cash) * deploy / max(3, len(universe)) * rng.uniform(0.4, 1.1), 2)))
                    # Keep (1 - deploy) of the starting wallet in cash: strategies differ in risk appetite.
                    reserve = Decimal(settings.starting_cash) * Decimal(str(round(1 - deploy, 4)))
                    budget = min(budget, cash - reserve)
                    if budget <= 20:
                        continue
                    fractional = rng.random() < 0.4
                    qty = (budget / px).quantize(Decimal("0.0001") if fractional else Decimal("1"), rounding="ROUND_DOWN")
                    if qty <= 0:
                        continue
                    total = pricing_engine.quantize_cash(qty * px)
                    cash -= total
                    old_q, old_avg = held if held else (Decimal(0), Decimal(0))
                    new_q = old_q + qty
                    book[target.id] = (new_q, pricing_engine.quantize_price((old_q * old_avg + qty * px) / new_q))
                    side = "BUY"
                trade_rows.append({"user_id": user.id, "player_id": target.id, "trade_type": side, "quantity": qty,
                                   "execution_price": px, "total_amount": total, "timestamp": when})
            user.cash_balance = cash
            for pid, (qty, avg) in book.items():
                session.add(Holding(user_id=user.id, player_id=pid, quantity=qty, average_buy_price=avg, updated_at=now))

        await session.execute(insert(Trade), trade_rows)
        await session.commit()
        print(f"Seeded {len(players)} players, {len(history_rows):,} price points, {len(perf_rows):,} match lines, "
              f"{len(accounts)} demo accounts and {len(trade_rows)} trades.")
        print(f"Log in as 'demo' / '{DEMO_PASSWORD}' (admin) or any demo trader with the same password.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed Stocca with players, history and demo accounts.")
    parser.add_argument("--reset", action="store_true", help="wipe all data first")
    args = parser.parse_args()
    asyncio.run(seed(reset=args.reset))


if __name__ == "__main__":
    main()
