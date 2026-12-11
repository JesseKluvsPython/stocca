// Shapes returned by the FastAPI backend (see backend/app/schemas).

export type Position = 'FWD' | 'MID' | 'DEF' | 'GK'
export type Side = 'BUY' | 'SELL'

export interface User {
  id: number
  username: string
  email: string
  cash_balance: number
  is_admin: boolean
  is_demo: boolean
  created_at: string
}

export interface Player {
  id: number
  name: string
  team: string
  league: string
  position: Position
  nationality: string | null
  avatar_url: string | null
  current_price: number
  previous_close_price: number
  change_pct: number
  volume_24h: number
  trades_24h: number
  market_cap: number
  sparkline: number[]
}

export interface PlayerDetail extends Player {
  base_valuation: number
  total_shares_circulating: number
  net_volume_24h: number
  day_high: number
  day_low: number
  all_time_high: number
  all_time_low: number
  stats: { appearances: number; goals: number; assists: number; avg_rating: number; clean_sheets: number }
  my_quantity: number
  my_average_price: number | null
}

export interface PricePoint { t: string; price: number; reason: string }
export interface Candle { t: string; open: number; high: number; low: number; close: number }
export interface PriceHistory { player_id: number; range: string; points: PricePoint[]; candles: Candle[] }

export interface MatchLine {
  id: number
  match_date: string
  opponent: string
  competition: string | null
  result: string | null
  goals: number
  assists: number
  clean_sheet: boolean
  match_rating: number
  minutes_played: number
  price_impact_pct: number
}

export interface TickerItem {
  id: number
  name: string
  team: string
  position: Position
  price: number
  change_pct: number
  trades_24h: number
  volume_24h: number
}

export interface MarketSummary {
  gainers: TickerItem[]
  losers: TickerItem[]
  most_traded: TickerItem[]
  players: number
  advancing: number
  declining: number
}

export interface Trade {
  id: number
  player_id: number
  player_name: string
  team: string
  position: Position
  trade_type: Side
  quantity: number
  execution_price: number
  total_amount: number
  timestamp: string
}

export interface TradeExecution {
  trade: Trade
  cash_balance: number
  holding_quantity: number
  average_buy_price: number | null
  new_market_price: number
}

export interface Page<T> { items: T[]; total: number; page: number; page_size: number; pages: number }

export interface Holding {
  player_id: number
  name: string
  team: string
  position: Position
  quantity: number
  average_buy_price: number
  current_price: number
  change_pct: number
  market_value: number
  cost_basis: number
  unrealized_pnl: number
  unrealized_pnl_pct: number
  allocation_pct: number
}

export interface Portfolio {
  summary: {
    net_worth: number
    cash: number
    equity_value: number
    total_invested: number
    unrealized_pnl: number
    all_time_return: number
    all_time_return_pct: number
    day_change: number
    starting_cash: number
    rank: number | null
    total_users: number
  }
  holdings: Holding[]
}

export interface LeaderboardRow {
  rank: number
  user_id: number
  username: string
  net_worth: number
  cash: number
  equity: number
  return_pct: number
  is_demo: boolean
}

export interface Leaderboard {
  rows: LeaderboardRow[]
  me: LeaderboardRow | null
  total_users: number
  computed_at: string | null
  algorithm: string
}

export interface Mover {
  player_id: number
  name: string
  team: string
  old_price: number
  new_price: number
  impact_pct: number
  goals: number
  assists: number
  rating: number
  opponent: string
  result: string | null
}

export interface MatchdayResult {
  source: string
  players_updated: number
  biggest_gainers: Mover[]
  biggest_losers: Mover[]
  leader_before: string | null
  leader_after: string | null
}

export interface AdminStatus {
  data_provider: string
  api_key_configured: boolean
  demo_bots_enabled: boolean
  demo_bots_running: boolean
  websocket_clients: number
  players_in_price_map: number
  users_in_leaderboard: number
  scheduled_jobs: string[]
}

export interface Tick { id: number; price: number; change_pct: number; volume_24h: number; trades_24h: number }
export interface TapeTrade { username: string; player_id: number; side: Side; quantity: number; price: number; at: string }
