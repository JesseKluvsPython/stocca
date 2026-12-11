# Stocca architecture

This document explains how Stocca works, from a click on **Buy** to a new rank on
the leaderboard. It is written so you can explain every part out loud.

## 1. The big picture

```
            ┌──────────────── React SPA ────────────────┐
            │  pages  ·  order ticket  ·  Recharts       │
            │  MarketContext: one WebSocket, Map<id,tick>│
            └───────┬───────────────────────▲────────────┘
            REST    │                       │ WebSocket (batched pushes)
                    ▼                       │
   ┌──────────────────────── FastAPI (one async process) ─────────────────────┐
   │ routers ──► services                                                      │
   │              trading ──► pricing_engine (pure math)                       │
   │                 │                                                         │
   │                 ├─► PostgreSQL  (transaction: user, holding, player,      │
   │                 │               trade, price history)                     │
   │                 └─► after commit: market_state (hash map) + leaderboard   │
   │              match_engine ◄── simulator  /  football_api (API-Football)   │
   │              realtime: broadcast loop (1s ticks, 3s leaderboard)          │
   │              jobs: APScheduler (daily close, API polling, demo bots)      │
   └───────────────────────────────────────────────────────────────────────────┘
```

**PostgreSQL is the source of truth.** Two in-memory structures sit in front of it
for speed: the **price hash map** and the **leaderboard engine**. They are loaded
from the database at startup and patched after every committed change.

## 2. The O(1) price hash map (`services/market_state.py`)

```python
prices: dict[int, PlayerMarketState]   # player_id -> price, previous close, 24h volume, ...
```

**Why:** valuing portfolios is the hottest read path. The leaderboard multiplies
every holding of every user by a live price every few seconds. With H holdings
that is H price lookups. From the database that would be H queries (or a big join)
every few seconds; from a dict it's H hash lookups of about 50 ns each.

**Why a dict is O(1):** Python hashes the key (`player_id`) to find a slot in an
array, so a lookup doesn't depend on how many players exist. (Average case. The
worst case with many collisions is O(n), which doesn't happen with small ints.)
`test_lookup_time_does_not_grow_with_market_size` checks this: 100× more players
doesn't make lookups 100× slower.

**Keeping it consistent (write-through cache):**

1. Write the new price to PostgreSQL inside a transaction.
2. Only **after the commit succeeds**, update the dict.

If the transaction fails, step 2 never runs, so the map can never show a price the
database doesn't have. All writes to the map go through an `asyncio.Lock`. Reads
need no lock because asyncio runs one coroutine at a time and a dict lookup never
pauses half-way.

**The dirty set:** each price change adds the player id to a `set`. Once per second
the broadcast loop sends only those players to browsers, then clears the set. A burst
of 50 trades on one player becomes one WebSocket message, not 50.

## 3. The hybrid pricing engine (`services/pricing_engine.py`)

All pure functions (numbers in, numbers out), which is why they're easy to test.

### 3a. Match performance

```
delta = rating_part × minutes_factor + goals × goal_bonus + assists × assist_bonus + clean_sheet_bonus
delta = clamp(delta, −15%, +15%)          # per-match circuit breaker
new_price = old_price × (1 + delta)
```

| Rule | Value |
| --- | --- |
| Rating | `(rating − 6.5) × 2.5%`; 6.5 is neutral |
| Strong game | rating ≥ 8.5 adds +2% |
| Poor game | rating < 5.5 adds −1.5% |
| Minutes | rating part × `minutes / 90` (a 10-minute cameo can't swing the price) |
| Goal | FWD +3%, MID +4%, DEF +5%, GK +6% (rarer = worth more) |
| Assist | FWD +2%, MID +2.5%, DEF +3%, GK +4% |
| Clean sheet | DEF +2%, GK +3% (60+ minutes only) |
| Didn't play | −0.5% |

**Worked example.** A forward priced at $100 plays 90 minutes, scores once, rating 8.7:

```
rating part = (8.7 − 6.5) × 2.5% = 5.5%, + 2% surge bonus = 7.5%
goal part   = 1 × 3%                                       = 3.0%
total                                                      = 10.5%   →  $110.50
```

### 3b. Supply and demand

```
impact    = min(2%, 5.0 × shares_traded / total_shares_circulating)
new_price = price × (1 ± impact)        # + for BUY, − for SELL
then clamp to [previous_close × 0.75, previous_close × 1.25]   # daily circuit breaker
and never below $1.00
```

**Worked example.** Buying 100 shares of a player with 50,000 shares circulating:
`5 × 100 / 50,000 = 1%`. The order fills at the current price, and the *next* trader
sees the price 1% higher. Bigger stars get more circulating shares (deeper markets),
so the same order moves them less, just like a large-cap stock.

Edge case worth mentioning: if a hat-trick already pushed a price past the +25%
band, a buy doesn't drag it back to the band edge. Trades in that direction just stop
moving it. There's a test for this.

## 4. The heap leaderboard (`services/leaderboard.py`)

```
net_worth(user) = cash + Σ quantity × price_map[player_id]
```

The engine keeps every user's book (`cash`, `holdings: dict[player_id, qty]`) in memory.

**Full ranking (`recompute`):**

```python
heap = [(-net_worth, user_id, equity) for each user]   # negate: heapq is a MIN-heap
heapq.heapify(heap)                                    # O(N)
while heap: heapq.heappop(heap)                        # N × O(log N)
```

Negating the key turns Python's min-heap into a max-heap. `user_id` breaks ties so
the order is stable. Total: **O(N log N)**, plus O(H) to value the holdings.
It also builds `rank_by_user: dict[user_id, rank]`, so "what's my rank?" is O(1).

**Top K (`top_k`):** `heapq.nlargest(k, ...)` keeps a min-heap of size K while scanning
all N users. Each user is compared with the smallest of the current top K (the root,
O(1)) and replaces it if bigger (O(log K)). Total: **O(N log K)**. For a top 10 that's
about N × 3.3 steps instead of a full sort.

**Why not just sort?** For the full table a sort is also O(N log N). The heap wins for
top-K, and building with `heapify` is O(N), which you can explain. The tests compare
both methods with a brute-force `sorted()` on random data.

**When it runs:** the broadcast loop recomputes every 3 seconds and pushes the table to
every browser. A trade marks the snapshot stale, so the next read re-ranks.

## 5. Atomic trades (`services/trading.py`)

A trade changes five things: user cash, the holding, the player's price, a `trades` row
and a `player_price_history` row. They all happen in **one transaction**:

```python
async with session.begin():
    user    = SELECT ... FROM users   WHERE id = :u FOR UPDATE   # row lock
    player  = SELECT ... FROM players WHERE id = :p FOR UPDATE
    holding = SELECT ... FROM holdings WHERE ...    FOR UPDATE
    validate (enough cash? enough shares?)  → raise = automatic ROLLBACK
    update cash, holding, price; insert trade + history
# COMMIT here. Only now update the price map and leaderboard.
```

* **Row locks (`FOR UPDATE`)** serialize two orders from the same user, so a double-click
  can't spend the same cash twice. Locks are always taken in the same order (user, then
  player) so two transactions can't deadlock.
* **CHECK constraints** (`cash_balance >= 0`, `quantity >= 0`) are the last line of defence.
  Even buggy code can't commit a negative balance.
* **Weighted average cost** on buys: `(old_qty × old_avg + qty × price) / (old_qty + qty)`.

The tests prove it: a crash injected after the cash debit leaves *nothing* changed, and
20 concurrent $150 orders from a $1,000 account fill exactly 6 times.

## 6. Match data: simulator and API (`services/simulator.py`, `services/football_api.py`)

Both produce the same `PerformanceInput` list, and both feed `match_engine.apply_match_results`,
which reprices players in one transaction and broadcasts a `matchday` event.

The **simulator** pairs clubs from the same league (or picks a real opponent), draws goals
from a Poisson distribution (mean ~1.4, close to real top-flight averages), hands goals to
scorers weighted by position, assigns minutes, and builds a rating from a normal
distribution plus bumps for goals, assists, clean sheets and the result.

The **API-Football client** fetches finished fixtures, then per-player stats, and maps
API players to ours by stored id or by surname + club. A unique constraint on
`(player_id, match_date, opponent)` makes re-syncing the same match a no-op.

## 7. Real-time updates (`services/realtime.py`, `routers/ws.py`)

One WebSocket per browser at `/ws/market`. On connect the server sends a full snapshot,
then batched messages: `ticks` (1s, only changed players), `leaderboard` (3s), `trade`
(each execution, for the tape) and `matchday`. The React `MarketContext` keeps ticks in a
`Map` and reconnects with exponential backoff.

## 8. Background jobs (`services/jobs.py`)

APScheduler runs inside the FastAPI process:

| Job | When | What |
| --- | --- | --- |
| `daily_close` | 00:00 UTC | previous close := current price; resets 24h change and volume |
| `api_sync` | every 30 min (API mode) | pull finished matches and reprice |
| `demo_bots` | every 20 s (optional) | a demo account places one small trade |

## 9. Scaling: what would change

Today's design is deliberately **one process**, because the hash map and heap live in
its memory. To run many backend instances:

* Move the price map to **Redis** (a hash per player) and publish ticks with
  **Redis pub/sub** so every instance can push them to its own WebSocket clients.
* Keep the leaderboard in a **Redis sorted set** (`ZADD` / `ZREVRANGE`, O(log N) per update),
  or compute it in one dedicated worker.
* Move scheduled jobs to a single worker (Celery beat or a dedicated APScheduler process)
  so they don't run once per instance.
* The trade path already uses database row locks, so it stays correct with many instances.

## 10. Design decisions in one line each

* **Decimal, not float** for money: `0.1 + 0.2 != 0.3` in floating point.
* **Write-through cache**: DB first, memory after commit, so memory never lies.
* **Pure pricing functions**: the rules are testable without a database.
* **Batched WebSocket pushes**: bounded message rate no matter how busy the market is.
* **Same pipeline for simulated and real matches**: the simulator is a drop-in for the API.
