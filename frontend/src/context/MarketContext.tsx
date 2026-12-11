/**
 * Live market feed. Opens one WebSocket to /ws/market and keeps:
 *  - ticks:       player_id -> latest price / 24h change (a JS Map, O(1) lookups like the backend)
 *  - leaderboard: the latest ranked rows pushed by the heap engine
 *  - tape:        the most recent trades across the whole market
 * Reconnects with exponential backoff if the connection drops.
 */
import { createContext, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { api, wsUrl } from '../lib/api'
import type { LeaderboardRow, Mover, Player, TapeTrade, Tick } from '../lib/types'
import { useToast } from './ToastContext'
import { pct } from '../lib/format'

interface MarketState {
  players: Map<number, Player>
  ticks: Map<number, Tick>
  leaderboard: LeaderboardRow[]
  leaderboardAt: string | null
  tape: TapeTrade[]
  connected: boolean
  matchdayVersion: number
  lastMatchday: Mover[] | null
}

const MarketContext = createContext<MarketState | null>(null)

export function MarketProvider({ children }: { children: ReactNode }) {
  const toast = useToast()
  const [ticks, setTicks] = useState<Map<number, Tick>>(new Map())
  const [leaderboard, setLeaderboard] = useState<LeaderboardRow[]>([])
  const [leaderboardAt, setLeaderboardAt] = useState<string | null>(null)
  const [tape, setTape] = useState<TapeTrade[]>([])
  const [connected, setConnected] = useState(false)
  const [matchdayVersion, setMatchdayVersion] = useState(0)
  const [lastMatchday, setLastMatchday] = useState<Mover[] | null>(null)
  const [players, setPlayers] = useState<Map<number, Player>>(new Map())
  const toastRef = useRef(toast)
  useEffect(() => { toastRef.current = toast }, [toast])

  // Player directory (names, teams) for the ticker tape and trade feed; refreshed after matchdays.
  useEffect(() => {
    api.get<Player[]>('/api/players').then((list) => setPlayers(new Map(list.map((p) => [p.id, p])))).catch(() => {})
  }, [matchdayVersion])

  useEffect(() => {
    let ws: WebSocket | null = null
    let retry = 0
    let timer: ReturnType<typeof setTimeout> | undefined
    let closed = false

    const connect = () => {
      ws = new WebSocket(wsUrl('/ws/market'))
      ws.onopen = () => { retry = 0; setConnected(true) }
      ws.onclose = () => {
        setConnected(false)
        if (!closed) timer = setTimeout(connect, Math.min(15000, 500 * 2 ** retry++))
      }
      ws.onmessage = (ev) => {
        const msg = JSON.parse(ev.data)
        if (msg.type === 'ticks') {
          setTicks((prev) => {
            const next = new Map(prev)
            for (const t of msg.data as Tick[]) next.set(t.id, t)
            return next
          })
        } else if (msg.type === 'leaderboard') {
          setLeaderboard(msg.data)
          setLeaderboardAt(msg.at)
        } else if (msg.type === 'trade') {
          setTape((prev) => [msg.data as TapeTrade, ...prev].slice(0, 40))
        } else if (msg.type === 'matchday') {
          const movers = msg.data.movers as Mover[]
          setLastMatchday(movers)
          setMatchdayVersion((v) => v + 1)
          const top = movers[0]
          toastRef.current('info', `Matchday complete: ${msg.data.players} players repriced`,
            top ? `Biggest mover: ${top.name} ${pct(top.impact_pct)} (${top.goals}G ${top.assists}A, ${top.rating.toFixed(1)} rating)` : undefined)
        }
      }
    }
    connect()
    return () => { closed = true; clearTimeout(timer); ws?.close() }
  }, [])

  const value = useMemo(
    () => ({ players, ticks, leaderboard, leaderboardAt, tape, connected, matchdayVersion, lastMatchday }),
    [players, ticks, leaderboard, leaderboardAt, tape, connected, matchdayVersion, lastMatchday],
  )
  return <MarketContext.Provider value={value}>{children}</MarketContext.Provider>
}

export function useMarket(): MarketState {
  const ctx = useContext(MarketContext)
  if (!ctx) throw new Error('useMarket must be used inside MarketProvider')
  return ctx
}

/** Live price for one player, falling back to the REST value until a tick arrives. */
export function useLivePrice(id: number, fallbackPrice: number, fallbackChange: number) {
  const { ticks } = useMarket()
  const t = ticks.get(id)
  return { price: t?.price ?? fallbackPrice, change: t?.change_pct ?? fallbackChange, tick: t }
}
