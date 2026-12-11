import clsx from 'clsx'
import { Briefcase, Coins, PiggyBank, TrendingUp, Trophy, Wallet } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { Cell, Pie, PieChart, ResponsiveContainer, Tooltip } from 'recharts'
import { Avatar, ChangeBadge, EmptyState, ErrorBox, PositionBadge, Segmented, Skeleton, StatCard } from '../components/ui'
import { useMarket } from '../context/MarketContext'
import { api } from '../lib/api'
import { money, pct, shares, signedMoney, trendColor } from '../lib/format'
import type { Portfolio } from '../lib/types'
import { useFetch } from '../lib/useFetch'

const PALETTE = ['#0ea5e9', '#38bdf8', '#0284c7', '#7dd3fc', '#0369a1', '#22d3ee', '#0891b2', '#a5f3fc', '#075985', '#bae6fd']
const POSITION_COLORS: Record<string, string> = { FWD: '#f43f5e', MID: '#0ea5e9', DEF: '#10b981', GK: '#f59e0b', Cash: '#cbd5e1' }

export function PortfolioPage() {
  const { ticks, matchdayVersion } = useMarket()
  const q = useFetch(() => api.get<Portfolio>('/api/portfolio'), [matchdayVersion])
  const [groupBy, setGroupBy] = useState<'player' | 'position'>('player')
  const reload = q.reload
  useEffect(() => {
    const id = setInterval(() => reload(true), 15000)
    return () => clearInterval(id)
  }, [reload])

  // Re-value holdings with live ticks between REST refreshes.
  const live = useMemo(() => {
    if (!q.data) return null
    const holdings = q.data.holdings.map((h) => {
      const t = ticks.get(h.player_id)
      const price = t?.price ?? h.current_price
      const value = h.quantity * price
      return { ...h, current_price: price, change_pct: t?.change_pct ?? h.change_pct, market_value: value,
        unrealized_pnl: value - h.cost_basis, unrealized_pnl_pct: h.cost_basis ? (value / h.cost_basis - 1) * 100 : 0 }
    })
    const equity = holdings.reduce((s, h) => s + h.market_value, 0)
    const s = q.data.summary
    const net = s.cash + equity
    return {
      summary: { ...s, equity_value: equity, net_worth: net, unrealized_pnl: equity - s.total_invested,
        all_time_return: net - s.starting_cash, all_time_return_pct: ((net - s.starting_cash) / s.starting_cash) * 100 },
      holdings: holdings.map((h) => ({ ...h, allocation_pct: equity ? (h.market_value / equity) * 100 : 0 })),
    }
  }, [q.data, ticks])

  if (q.error) return <ErrorBox message={q.error} onRetry={() => q.reload()} />
  if (!live) return <div className="space-y-6"><div className="grid gap-4 md:grid-cols-4">{[0, 1, 2, 3].map((i) => <Skeleton key={i} className="h-28" />)}</div><Skeleton className="h-96" /></div>

  const { summary: s, holdings } = live
  const pieRaw = groupBy === 'player'
    ? [...holdings.map((h) => ({ name: h.name, value: h.market_value })), { name: 'Cash', value: s.cash }]
    : [...Object.entries(holdings.reduce<Record<string, number>>((acc, h) => ({ ...acc, [h.position]: (acc[h.position] ?? 0) + h.market_value }), {}))
        .map(([name, value]) => ({ name, value })), { name: 'Cash', value: s.cash }]
  const pieData = [...pieRaw].sort((a, b) => b.value - a.value)
  const colorFor = (name: string, i: number) => (name === 'Cash' ? '#cbd5e1' : groupBy === 'position' ? POSITION_COLORS[name] : PALETTE[i % PALETTE.length])

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight sm:text-3xl">Portfolio</h1>
          <p className="mt-1 text-sm text-muted">Valued live with the latest market prices.</p>
        </div>
        {s.rank && (
          <Link to="/leaderboard" className="flex items-center gap-2 rounded-xl bg-white px-3 py-2 text-sm font-semibold ring-1 ring-line hover:ring-sky">
            <Trophy className="h-4 w-4 text-amber-500" /> Rank #{s.rank} of {s.total_users}
          </Link>
        )}
      </div>

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard accent label="Total net worth" value={money(s.net_worth)} icon={<Briefcase className="h-5 w-5" />}
          sub={<span className="num">{signedMoney(s.day_change)} today</span>} />
        <StatCard label="Available cash" value={money(s.cash)} icon={<Wallet className="h-5 w-5" />}
          sub={`${pct((s.cash / s.net_worth) * 100, 1).replace('+', '')} of portfolio`} />
        <StatCard label="Total invested" value={money(s.total_invested)} icon={<PiggyBank className="h-5 w-5" />}
          sub={<span className={clsx('num', trendColor(s.unrealized_pnl))}>{signedMoney(s.unrealized_pnl)} unrealized</span>} />
        <StatCard label="All-time return" value={<span className={trendColor(s.all_time_return)}>{signedMoney(s.all_time_return)}</span>}
          icon={<TrendingUp className="h-5 w-5" />} sub={<span className={clsx('num font-semibold', trendColor(s.all_time_return_pct))}>{pct(s.all_time_return_pct)} since start ({money(s.starting_cash)})</span>} />
      </div>

      {holdings.length === 0 ? (
        <div className="card">
          <EmptyState icon={<Coins className="h-6 w-6" />} title="No holdings yet" body="You have virtual cash ready to invest. Find a player you believe in and buy your first shares."
            action={<Link to="/" className="btn-primary">Browse the market</Link>} />
        </div>
      ) : (
        <div className="grid gap-6 lg:grid-cols-[340px_1fr]">
          <div className="card p-5">
            <div className="flex items-center justify-between">
              <h2 className="font-semibold">Allocation</h2>
              <Segmented options={[{ value: 'player', label: 'Player' }, { value: 'position', label: 'Position' }]} value={groupBy} onChange={setGroupBy} />
            </div>
            <div className="relative mt-2 h-60">
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie data={pieData} dataKey="value" nameKey="name" innerRadius="62%" outerRadius="92%" paddingAngle={1.5} stroke="none" isAnimationActive={false}>
                    {pieData.map((d, i) => <Cell key={d.name} fill={colorFor(d.name, i)} />)}
                  </Pie>
                  <Tooltip formatter={(v) => money(Number(v))} contentStyle={{ borderRadius: 12, border: '1px solid #e2e8f0', fontSize: 12 }} />
                </PieChart>
              </ResponsiveContainer>
              <div className="pointer-events-none absolute inset-0 grid place-items-center text-center">
                <div><p className="label">Equity</p><p className="num text-lg font-bold">{money(s.equity_value)}</p></div>
              </div>
            </div>
            <ul className="mt-3 space-y-1.5 text-sm">
              {pieData.map((d, i) => (
                <li key={d.name} className="flex items-center gap-2">
                  <span className="h-2.5 w-2.5 rounded-full" style={{ background: colorFor(d.name, i) }} />
                  <span className="flex-1 truncate">{d.name}</span>
                  <span className="num text-muted">{((d.value / s.net_worth) * 100).toFixed(1)}%</span>
                </li>
              ))}
            </ul>
          </div>

          <div className="card overflow-hidden">
            <div className="border-b border-line px-5 py-4"><h2 className="font-semibold">Holdings <span className="text-muted">({holdings.length})</span></h2></div>
            <div className="scrollbar-thin overflow-x-auto">
              <table className="w-full min-w-[720px]">
                <thead className="bg-ice/60">
                  <tr>
                    <th className="th">Player</th><th className="th text-right">Shares</th><th className="th text-right">Avg cost</th>
                    <th className="th text-right">Price</th><th className="th text-right">Value</th><th className="th text-right">Unrealized P&amp;L</th>
                    <th className="th text-right">Weight</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-line">
                  {[...holdings].sort((a, b) => b.market_value - a.market_value).map((h) => (
                    <tr key={h.player_id} className="hover:bg-ice/50">
                      <td className="td">
                        <Link to={`/players/${h.player_id}`} className="flex items-center gap-3">
                          <Avatar name={h.name} team={h.team} size={32} />
                          <span className="min-w-0">
                            <span className="flex items-center gap-2 font-semibold hover:text-sky-deep">{h.name}<PositionBadge position={h.position} /></span>
                            <span className="block text-xs text-muted">{h.team}</span>
                          </span>
                        </Link>
                      </td>
                      <td className="td num text-right">{shares(h.quantity)}</td>
                      <td className="td num text-right text-ink-2">{money(h.average_buy_price)}</td>
                      <td className="td text-right"><span className="num">{money(h.current_price)}</span><div><ChangeBadge value={h.change_pct} /></div></td>
                      <td className="td num text-right font-semibold">{money(h.market_value)}</td>
                      <td className={clsx('td num text-right font-semibold', trendColor(h.unrealized_pnl))}>
                        {signedMoney(h.unrealized_pnl)}<span className="block text-xs">{pct(h.unrealized_pnl_pct)}</span>
                      </td>
                      <td className="td text-right">
                        <span className="num text-sm">{h.allocation_pct.toFixed(1)}%</span>
                        <div className="ml-auto mt-1 h-1.5 w-16 overflow-hidden rounded-full bg-ice-2"><div className="h-full rounded-full bg-sky" style={{ width: `${h.allocation_pct}%` }} /></div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
