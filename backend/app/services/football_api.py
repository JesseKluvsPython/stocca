"""Real match data from API-Football (api-sports.io, v3).

Used when `DATA_PROVIDER=api_football` and `API_FOOTBALL_KEY` is set. The free
plan allows 100 requests a day, so a sync asks only for finished fixtures in
the tracked leagues on the given dates, and only fetches per-player stats for
fixtures involving a club we track.

Endpoints used:
    GET /fixtures?league={id}&season={year}&date={YYYY-MM-DD}&status=FT-AET-PEN
    GET /fixtures/players?fixture={fixture_id}

Matching API players to our players: by `external_api_id` when we have it,
otherwise by accent-insensitive surname + club name. The first successful name
match stores the API id on the player, so later syncs use the exact id.
"""

import logging
import unicodedata
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models import Player
from app.services.match_engine import AppliedPerformance, PerformanceInput, apply_match_results

log = logging.getLogger(__name__)


class FootballAPIError(RuntimeError):
    pass


def normalize(text: str) -> str:
    """'Martin Ødegaard' -> 'martin odegaard' (lowercase, accents stripped)."""
    text = text.replace("ø", "o").replace("Ø", "O").replace("ı", "i").replace("ß", "ss")
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(c for c in decomposed if not unicodedata.combining(c)).lower().strip()


def surname(name: str) -> str:
    parts = normalize(name).replace(".", " ").split()
    return parts[-1] if parts else ""


def teams_match(ours: str, theirs: str) -> bool:
    a, b = normalize(ours), normalize(theirs)
    a = a.replace("fc ", "").replace(" fc", "")
    b = b.replace("fc ", "").replace(" fc", "")
    return a in b or b in a or a.split()[0] == b.split()[0]


@dataclass(slots=True)
class TrackedPlayer:
    id: int
    name: str
    team: str
    external_api_id: str | None


class APIFootballClient:
    def __init__(self, api_key: str | None = None, base_url: str | None = None, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self.api_key = api_key if api_key is not None else settings.api_football_key
        self.base_url = base_url or settings.api_football_base_url
        self._transport = transport

    async def _get(self, client: httpx.AsyncClient, path: str, params: dict) -> list[dict]:
        resp = await client.get(path, params=params)
        if resp.status_code != 200:
            raise FootballAPIError(f"API-Football {path} returned HTTP {resp.status_code}")
        body = resp.json()
        errors = body.get("errors")
        if errors:  # API-Football reports auth/quota problems with HTTP 200 + "errors"
            raise FootballAPIError(f"API-Football error: {errors}")
        return body.get("response", [])

    def _client(self) -> httpx.AsyncClient:
        if not self.api_key:
            raise FootballAPIError("API_FOOTBALL_KEY is not set. Use the simulator or add a key to .env.")
        return httpx.AsyncClient(base_url=self.base_url, headers={"x-apisports-key": self.api_key}, timeout=20.0, transport=self._transport)

    async def fetch_performances(self, tracked: list[TrackedPlayer], days: list[date]) -> tuple[list[PerformanceInput], dict[int, str]]:
        """Return performances for tracked players plus newly learned {player_id: api_id}."""
        by_api_id = {p.external_api_id: p for p in tracked if p.external_api_id}
        results: list[PerformanceInput] = []
        learned: dict[int, str] = {}
        async with self._client() as client:
            fixtures: list[dict] = []
            for league_id in settings.api_football_leagues:
                for day in days:
                    fixtures += await self._get(client, "/fixtures", {
                        "league": league_id, "season": settings.api_football_season,
                        "date": day.isoformat(), "status": "FT-AET-PEN",
                    })
            for fx in fixtures:
                home, away = fx["teams"]["home"]["name"], fx["teams"]["away"]["name"]
                involved = [p for p in tracked if teams_match(p.team, home) or teams_match(p.team, away)]
                if not involved:
                    continue
                fixture_id = fx["fixture"]["id"]
                kickoff = datetime.fromisoformat(fx["fixture"]["date"]).astimezone(UTC)
                goals_home, goals_away = fx["goals"]["home"] or 0, fx["goals"]["away"] or 0
                competition = fx.get("league", {}).get("name")
                for team_block in await self._get(client, "/fixtures/players", {"fixture": fixture_id}):
                    team_name = team_block["team"]["name"]
                    is_home = team_name == home
                    scored, conceded = (goals_home, goals_away) if is_home else (goals_away, goals_home)
                    opponent = away if is_home else home
                    outcome = "W" if scored > conceded else "L" if scored < conceded else "D"
                    for entry in team_block.get("players", []):
                        api_id = str(entry["player"]["id"])
                        ours = by_api_id.get(api_id)
                        if ours is None:
                            ours = next((p for p in involved if p.external_api_id is None and teams_match(p.team, team_name)
                                         and surname(p.name) == surname(entry["player"]["name"])), None)
                            if ours is None:
                                continue
                            learned[ours.id] = api_id
                            by_api_id[api_id] = ours
                        stats = (entry.get("statistics") or [{}])[0]
                        minutes = int((stats.get("games") or {}).get("minutes") or 0)
                        rating_raw = (stats.get("games") or {}).get("rating")
                        rating = float(rating_raw) if rating_raw else (6.0 if minutes else 0.0)
                        goals = int((stats.get("goals") or {}).get("total") or 0)
                        assists = int((stats.get("goals") or {}).get("assists") or 0)
                        results.append(PerformanceInput(
                            player_id=ours.id, match_date=kickoff, opponent=opponent, goals=goals, assists=assists,
                            rating=min(10.0, max(0.0, rating)), minutes_played=min(130, minutes),
                            clean_sheet=conceded == 0 and minutes >= 60, competition=competition,
                            result=f"{outcome} {scored}-{conceded}",
                        ))
        return results, learned


async def sync_recent_matches(session: AsyncSession, days_back: int = 1, client: APIFootballClient | None = None) -> list[AppliedPerformance]:
    """Pull finished matches from the last `days_back` days and reprice players."""
    client = client or APIFootballClient()
    players = (await session.execute(select(Player).where(Player.is_active.is_(True)))).scalars().all()
    tracked = [TrackedPlayer(p.id, p.name, p.team, p.external_api_id) for p in players]
    today = datetime.now(UTC).date()
    days = [today - timedelta(days=i) for i in range(days_back, -1, -1)]
    performances, learned = await client.fetch_performances(tracked, days)

    await session.commit()  # end the read-only transaction opened by the query above
    if learned:
        async with session.begin():
            for p in (await session.execute(select(Player).where(Player.id.in_(learned)))).scalars():
                p.external_api_id = learned[p.id]
    log.info("API-Football sync: %d performances, %d new id matches", len(performances), len(learned))
    return await apply_match_results(session, performances)
