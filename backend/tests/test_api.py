"""End-to-end HTTP tests through the real FastAPI app and a real database."""

from decimal import Decimal

import httpx
import pytest

from app.core.database import SessionLocal
from app.main import app
from app.services.leaderboard import leaderboard
from app.services.market_state import market
from tests.conftest import make_player, make_user


@pytest.fixture
async def client(db):
    for i, pos in enumerate(["FWD", "MID", "DEF", "GK"]):
        await make_player(name=f"Player {i}", position=pos, price=str(50 + 10 * i), team="Alpha FC" if i < 2 else "Beta FC")
    await make_user("admin", is_admin=True)
    async with SessionLocal() as s:
        await market.load(s)
        await leaderboard.load(s)
    app.state.scheduler = None
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as c:
        yield c


async def auth(client, username="newbie") -> dict:
    r = await client.post("/api/auth/signup", json={"username": username, "email": f"{username}@example.com", "password": "password123"})
    assert r.status_code == 201, r.text
    assert r.json()["user"]["cash_balance"] == 10000.0
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


async def test_signup_login_and_me(client):
    h = await auth(client)
    assert (await client.get("/api/auth/me", headers=h)).json()["username"] == "newbie"
    r = await client.post("/api/auth/login", json={"username": "NEWBIE@example.com", "password": "password123"})
    assert r.status_code == 200
    assert (await client.post("/api/auth/login", json={"username": "newbie", "password": "nope"})).status_code == 401
    dup = await client.post("/api/auth/signup", json={"username": "newbie", "email": "x@example.com", "password": "password123"})
    assert dup.status_code == 409


async def test_requires_auth(client):
    assert (await client.get("/api/portfolio")).status_code == 401
    assert (await client.post("/api/trades", json={"player_id": 1, "side": "BUY", "quantity": 1})).status_code == 401


async def test_market_endpoints(client):
    players = (await client.get("/api/players")).json()
    assert len(players) == 4
    assert len((await client.get("/api/players", params={"position": "GK"})).json()) == 1
    assert len((await client.get("/api/players", params={"q": "beta"})).json()) == 2
    summary = (await client.get("/api/market/summary")).json()
    assert summary["players"] == 4
    detail = (await client.get("/api/players/1")).json()
    assert detail["name"] == "Player 0" and detail["my_quantity"] == 0
    assert (await client.get("/api/players/1/history", params={"range": "1W"})).status_code == 200
    assert (await client.get("/api/players/999")).status_code == 404


async def test_trade_portfolio_and_leaderboard_flow(client):
    h = await auth(client, "trader")
    r = await client.post("/api/trades", headers=h, json={"player_id": 1, "side": "BUY", "quantity": "10"})
    assert r.status_code == 201, r.text
    assert r.json()["cash_balance"] == 9500.0

    r = await client.post("/api/trades", headers=h, json={"player_id": 1, "side": "SELL", "quantity": "11"})
    assert r.status_code == 400 and "Short selling" in r.json()["detail"]
    r = await client.post("/api/trades", headers=h, json={"player_id": 2, "side": "BUY", "quantity": "1000"})
    assert r.status_code == 400 and "Insufficient funds" in r.json()["detail"]

    pf = (await client.get("/api/portfolio", headers=h)).json()
    assert pf["summary"]["cash"] == 9500.0
    assert pf["holdings"][0]["quantity"] == 10
    assert pf["summary"]["net_worth"] == pytest.approx(9500 + 10 * float(market.price(1)), abs=0.01)

    trades = (await client.get("/api/trades", headers=h, params={"side": "BUY"})).json()
    assert trades["total"] == 1 and trades["items"][0]["player_name"] == "Player 0"

    board = (await client.get("/api/leaderboard", headers=h)).json()
    assert board["me"]["username"] == "trader"
    assert board["total_users"] == 2
    assert [r["rank"] for r in board["rows"]] == [1, 2]
    assert market.price(1) > Decimal(50)  # buy pressure moved the price


async def test_admin_matchday_requires_admin(client):
    h = await auth(client, "regular")
    assert (await client.post("/api/admin/simulate-matchday", headers=h)).status_code == 403

    r = await client.post("/api/auth/login", json={"username": "admin", "password": "password123"})
    admin_h = {"Authorization": f"Bearer {r.json()['access_token']}"}
    r = await client.post("/api/admin/simulate-matchday", headers=admin_h, params={"seed": 1})
    assert r.status_code == 200
    assert r.json()["players_updated"] == 4
    matches = (await client.get("/api/players/1/matches")).json()
    assert len(matches) == 1
