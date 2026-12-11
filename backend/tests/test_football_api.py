"""API-Football parsing, using a fake HTTP transport (no network, no key needed)."""

from datetime import date

import httpx
import pytest

from app.services.football_api import APIFootballClient, FootballAPIError, TrackedPlayer, normalize, surname

FIXTURES = {"response": [{
    "fixture": {"id": 99, "date": "2026-12-06T15:00:00+00:00", "status": {"short": "FT"}},
    "league": {"name": "Premier League"},
    "teams": {"home": {"id": 50, "name": "Manchester City"}, "away": {"id": 42, "name": "Arsenal"}},
    "goals": {"home": 2, "away": 0},
}]}
PLAYERS = {"response": [
    {"team": {"id": 50, "name": "Manchester City"}, "players": [
        {"player": {"id": 1100, "name": "E. Haaland"}, "statistics": [
            {"games": {"minutes": 90, "rating": "8.9"}, "goals": {"total": 2, "assists": 0}}]},
    ]},
    {"team": {"id": 42, "name": "Arsenal"}, "players": [
        {"player": {"id": 1460, "name": "B. Saka"}, "statistics": [
            {"games": {"minutes": 77, "rating": "6.1"}, "goals": {"total": None, "assists": None}}]},
        {"player": {"id": 7, "name": "Unknown Player"}, "statistics": [{"games": {"minutes": 90, "rating": "7.0"}}]},
    ]},
]}


def handler(request: httpx.Request) -> httpx.Response:
    assert request.headers["x-apisports-key"] == "test-key"
    if request.url.path == "/fixtures":
        if request.url.params["league"] == "39":
            return httpx.Response(200, json=FIXTURES)
        return httpx.Response(200, json={"response": []})
    if request.url.path == "/fixtures/players":
        return httpx.Response(200, json=PLAYERS)
    return httpx.Response(404)


async def test_parses_fixture_players_and_learns_ids():
    client = APIFootballClient(api_key="test-key", base_url="https://api.test", transport=httpx.MockTransport(handler))
    tracked = [TrackedPlayer(1, "Erling Haaland", "Manchester City", None), TrackedPlayer(2, "Bukayo Saka", "Arsenal", "1460")]
    perfs, learned = await client.fetch_performances(tracked, [date(2026, 12, 6)])

    by_id = {p.player_id: p for p in perfs}
    assert set(by_id) == {1, 2}
    haaland, saka = by_id[1], by_id[2]
    assert (haaland.goals, haaland.rating, haaland.minutes_played, haaland.result) == (2, 8.9, 90, "W 2-0")
    assert haaland.opponent == "Arsenal"
    assert (saka.goals, saka.assists, saka.result, saka.clean_sheet) == (0, 0, "L 0-2", False)
    assert learned == {1: "1100"}  # matched by surname + club, id remembered


async def test_api_errors_are_raised():
    def failing(_req):
        return httpx.Response(200, json={"errors": {"token": "Invalid key"}, "response": []})

    client = APIFootballClient(api_key="bad", base_url="https://api.test", transport=httpx.MockTransport(failing))
    with pytest.raises(FootballAPIError):
        await client.fetch_performances([], [date(2026, 12, 6)])


async def test_missing_key_is_a_clear_error():
    with pytest.raises(FootballAPIError, match="API_FOOTBALL_KEY"):
        await APIFootballClient(api_key="").fetch_performances([], [date(2026, 12, 6)])


def test_name_normalisation():
    assert normalize("Martin Ødegaard") == "martin odegaard"
    assert surname("V. Gyökeres") == "gyokeres"
