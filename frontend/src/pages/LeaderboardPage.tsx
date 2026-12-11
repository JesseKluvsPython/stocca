import clsx from 'clsx'
import { ChevronDown, ChevronUp, Crown, Info, Medal } from 'lucide-react'
import { useEffect, useMemo, useRef, useState } from 'react'
import { ErrorBox, Skeleton } from '../components/ui'
import { useAuth } from '../context/AuthContext'
import { useMarket } from '../context/MarketContext'
import { api } from '../lib/api'
import { money, pct, timeAgo, trendColor } from '../lib/format'
import type { Leaderboard, LeaderboardRow } from '../lib/types'
import { useFetch } from '../lib/useFetch'

export function LeaderboardPage() {
  const { user } = useAuth()
  const { leaderboard: liveRows, leaderboardAt } = useMarket()
  const q = useFetch(() => api.get<Leaderboard>('/api/leaderboard', { limit: 500 }), [])
  const rows: LeaderboardRow[] = useMemo(() => (liveRows.length ? liveRows : q.data?.rows ?? []), [liveRows, q.data])
  const me = rows.find((r) => r.user_id === user?.id) ?? q.data?.me ?? null

  // Remember the previous rank of each user so we can show movement arrows.
  const prevRanks = useRef<Map<number, number>>(new Map())
  const [moves, setMoves] = useState<Map<number, number>>(new Map())
  useEffect(() => {
    if (!rows.length) return
    const next = new Map<number, number>()
    for (const r of rows) {
      const before = prevRanks.current.get(r.user_id)
      if (before !== undefined && before !== r.rank) next.set(r.user_id, before - r.rank)
    }
    if (next.size) setMoves(next)
    prevRanks.current = new Map(rows.map((r) => [r.user_id, r.rank]))
  }, [rows])

  const [, force] = useState(0)
  useEffect(() => { const id = setInterval(() => force((n) => n + 1), 1000); return () => clearInterval(id) }, [])

  if (q.error && !rows.length) return <ErrorBox message={q.error} onRetry={() => q.reload()} />
  if (!rows.length) return <div className="space-y-4"><Skeleton className="h-40" /><Skeleton className="h-96" /></div>

  const podium = rows.slice(0, 3)
  const at = leaderboardAt ?? q.data?.computed_at

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight sm:text-3xl">Leaderboard</h1>
          <p className="mt-1 text-sm text-muted">{rows.length} traders ranked by net worth (cash + shares at live prices).</p>
        </div>
        <p className="flex items-center gap-1.5 text-xs text-muted">
          <span className="pulse-dot h-2 w-2 rounded-full bg-gain" /> Live · updated {at ? timeAgo(at) : 'now'}
        </p>
      </div>

      {me && (
        <div className="card flex flex-wrap items-center gap-6 border-sky/40 bg-gradient-to-r from-ice-2/80 to-white p-5">
          <div><p className="label">Your rank</p><p className="num text-3xl font-extrabold">#{me.rank}<span className="text-base font-semibold text-muted"> / {rows.length}</span></p></div>
          <div><p className="label">Net worth</p><p className="num text-xl font-bold">{money(me.net_worth)}</p></div>
          <div><p className="label">Return</p><p className={clsx('num text-xl font-bold', trendColor(me.return_pct))}>{pct(me.return_pct)}</p></div>
          {me.rank > 1 && <p className="text-sm text-muted">You're <span className="num font-semibold text-navy">{money(rows[me.rank - 2].net_worth - me.net_worth)}</span> behind #{me.rank - 1}.</p>}
        </div>
      )}

      <div className="grid gap-4 sm:grid-cols-3">
        {podium.map((r, i) => (
          <div key={r.user_id} className={clsx('card relative overflow-hidden p-5', i === 0 && 'border-amber-300 bg-gradient-to-br from-amber-50 to-white', r.user_id === user?.id && 'ring-2 ring-sky')}>
            <div className="flex items-center gap-3">
              <div className={clsx('grid h-11 w-11 place-items-center rounded-full', ['bg-amber-400 text-white', 'bg-slate-300 text-white', 'bg-orange-300 text-white'][i])}>
                {i === 0 ? <Crown className="h-5 w-5" /> : <Medal className="h-5 w-5" />}
              </div>
              <div className="min-w-0">
                <p className="text-xs font-semibold text-muted">#{r.rank}</p>
                <p className="truncate font-bold">{r.username}{r.user_id === user?.id && <span className="ml-1 text-xs text-sky-deep">(you)</span>}</p>
              </div>
            </div>
            <p className="num mt-4 text-2xl font-extrabold">{money(r.net_worth)}</p>
            <p className={clsx('num text-sm font-semibold', trendColor(r.return_pct))}>{pct(r.return_pct)} all-time</p>
          </div>
        ))}
      </div>

      <div className="card overflow-hidden">
        <div className="scrollbar-thin overflow-x-auto">
          <table className="w-full min-w-[720px]">
            <thead className="bg-ice/60">
              <tr>
                <th className="th w-20">Rank</th><th className="th">Trader</th><th className="th text-right">Portfolio value</th>
                <th className="th">Cash vs equity</th><th className="th text-right">Return</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {rows.map((r) => {
                const mine = r.user_id === user?.id
                const move = moves.get(r.user_id)
                const equityPct = r.net_worth ? (r.equity / r.net_worth) * 100 : 0
                return (
                  <tr key={r.user_id} className={clsx('transition-colors', mine ? 'bg-ice-2/70 shadow-[inset_3px_0_0_#0ea5e9]' : 'hover:bg-ice/50')}>
                    <td className="td">
                      <span className="num inline-flex items-center gap-1 font-bold">
                        {r.rank}
                        {move ? (move > 0 ? <ChevronUp className="h-4 w-4 text-gain" /> : <ChevronDown className="h-4 w-4 text-loss-strong" />) : null}
                      </span>
                    </td>
                    <td className="td">
                      <span className="flex items-center gap-3">
                        <span className={clsx('grid h-8 w-8 place-items-center rounded-full text-xs font-bold', mine ? 'bg-sky-strong text-white' : 'bg-ice-2 text-sky-deep')}>{r.username[0]?.toUpperCase()}</span>
                        <span className="font-semibold">{r.username}</span>
                        {mine && <span className="rounded-md bg-sky-strong px-1.5 py-0.5 text-[10px] font-bold text-white">YOU</span>}
                        {r.is_demo && !mine && <span className="rounded-md bg-slate-100 px-1.5 py-0.5 text-[10px] font-semibold text-muted" title="Seeded demo account">DEMO</span>}
                      </span>
                    </td>
                    <td className="td num text-right font-semibold">{money(r.net_worth)}</td>
                    <td className="td">
                      <div className="flex w-48 items-center gap-2">
                        <div className="flex h-2 flex-1 overflow-hidden rounded-full bg-slate-200" title={`Equity ${equityPct.toFixed(0)}% · Cash ${(100 - equityPct).toFixed(0)}%`}>
                          <div className="h-full bg-sky" style={{ width: `${equityPct}%` }} />
                        </div>
                        <span className="num w-10 text-right text-xs text-muted">{equityPct.toFixed(0)}%</span>
                      </div>
                      <p className="num mt-0.5 text-[11px] text-muted">{money(r.equity)} shares · {money(r.cash)} cash</p>
                    </td>
                    <td className={clsx('td num text-right font-semibold', trendColor(r.return_pct))}>{pct(r.return_pct)}</td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      </div>

      <p className="flex items-start gap-2 text-xs text-muted">
        <Info className="mt-0.5 h-3.5 w-3.5 shrink-0" />
        Rankings come from the backend's heap engine: every few seconds it values every portfolio with O(1) price lookups,
        heapifies the results in O(N) and pops them in order. Accounts marked DEMO are seeded sample traders, not real people.
      </p>
    </div>
  )
}
