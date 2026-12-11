import clsx from 'clsx'
import { ArrowLeft, CandlestickChart, LineChart as LineIcon } from 'lucide-react'
import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { OrderTicket } from '../components/OrderTicket'
import { PriceChart } from '../components/PriceChart'
import { Avatar, ChangeBadge, ErrorBox, FlashPrice, PositionBadge, Segmented, Skeleton } from '../components/ui'
import { useMarket } from '../context/MarketContext'
import { api } from '../lib/api'
import { money, moneyCompact, num, pct, shares, shortDate, signedMoney, trendColor } from '../lib/format'
import type { MatchLine, PlayerDetail, PriceHistory } from '../lib/types'
import { useFetch } from '../lib/useFetch'

type Range = '1D' | '1W' | '1M' | 'ALL'

export function PlayerPage() {
  const id = Number(useParams().id)
  const { ticks, matchdayVersion } = useMarket()
  const [range, setRange] = useState<Range>('1M')
  const [mode, setMode] = useState<'line' | 'candles'>('line')
  const [version, setVersion] = useState(0)

  const detailQ = useFetch(() => api.get<PlayerDetail>(`/api/players/${id}`), [id, version, matchdayVersion])
  const historyQ = useFetch(() => api.get<PriceHistory>(`/api/players/${id}/history`, { range }), [id, range, version, matchdayVersion])
  const matchesQ = useFetch(() => api.get<MatchLine[]>(`/api/players/${id}/matches`, { limit: 30 }), [id, matchdayVersion])

  const p = detailQ.data
  if (detailQ.error) return <ErrorBox message={detailQ.error} onRetry={() => detailQ.reload()} />
  if (!p) return <PlayerSkeleton />

  const tick = ticks.get(p.id)
  const price = tick?.price ?? p.current_price
  const change = tick?.change_pct ?? p.change_pct
  const first = historyQ.data?.points[0]?.price
  const rangeChange = first ? ((price - first) / first) * 100 : 0
  const positionValue = p.my_quantity * price
  const positionPnl = p.my_average_price ? (price - p.my_average_price) * p.my_quantity : 0

  return (
    <div className="space-y-6">
      <Link to="/" className="inline-flex items-center gap-1 text-sm font-semibold text-muted hover:text-navy"><ArrowLeft className="h-4 w-4" /> Market</Link>

      <div className="flex flex-wrap items-start justify-between gap-6">
        <div className="flex items-center gap-4">
          <Avatar name={p.name} team={p.team} size={64} />
          <div>
            <div className="flex items-center gap-2"><h1 className="text-2xl font-bold tracking-tight sm:text-3xl">{p.name}</h1><PositionBadge position={p.position} /></div>
            <p className="mt-1 text-sm text-muted">{p.team} · {p.league}{p.nationality ? ` · ${p.nationality}` : ''}</p>
          </div>
        </div>
        <div className="text-right">
          <p className="text-3xl font-extrabold tracking-tight sm:text-4xl"><FlashPrice value={price} /></p>
          <div className="mt-1 flex items-center justify-end gap-2 text-sm">
            <ChangeBadge value={change} size="lg" /><span className="text-muted">today</span>
          </div>
        </div>
      </div>

      <div className="grid gap-6 lg:grid-cols-[1fr_360px]">
        <div className="space-y-6">
          <div className="card p-5">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <p className="label">{range === 'ALL' ? 'All time' : `Past ${({ '1D': 'day', '1W': 'week', '1M': 'month' } as const)[range]}`}</p>
                <p className={clsx('num mt-0.5 text-sm font-semibold', trendColor(rangeChange))}>{pct(rangeChange)} ({signedMoney(first ? price - first : 0)})</p>
              </div>
              <div className="flex items-center gap-2">
                <Segmented options={(['1D', '1W', '1M', 'ALL'] as Range[]).map((r) => ({ value: r, label: r }))} value={range} onChange={setRange} />
                <Segmented options={[{ value: 'line', label: <LineIcon className="h-4 w-4" /> }, { value: 'candles', label: <CandlestickChart className="h-4 w-4" /> }]} value={mode} onChange={setMode} />
              </div>
            </div>
            <div className="mt-4 h-80">
              {historyQ.data ? (
                <PriceChart points={historyQ.data.points} candles={historyQ.data.candles} matches={matchesQ.data ?? []} range={range} mode={mode}
                  reference={range === '1D' ? p.previous_close_price : undefined} />
              ) : <Skeleton className="h-full" />}
            </div>
            <div className="mt-3 flex flex-wrap items-center gap-4 text-xs text-muted">
              <span className="flex items-center gap-1.5"><span className="h-2.5 w-2.5 rounded-full bg-gain ring-2 ring-white" /> Match pushed price up</span>
              <span className="flex items-center gap-1.5"><span className="h-2.5 w-2.5 rounded-full bg-loss ring-2 ring-white" /> Match pushed price down</span>
              {range === '1D' && <span className="flex items-center gap-1.5"><span className="h-px w-4 border-t border-dashed border-slate-400" /> Previous close</span>}
            </div>
          </div>

          <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
            <Stat label="Day range" value={`${money(p.day_low)} – ${money(p.day_high)}`} />
            <Stat label="All-time high" value={money(p.all_time_high)} />
            <Stat label="Market cap" value={moneyCompact(price * p.total_shares_circulating)} />
            <Stat label="Shares outstanding" value={num(p.total_shares_circulating)} />
            <Stat label="Volume (24h)" value={`${num(tick?.volume_24h ?? p.volume_24h, 2)} sh`} />
            <Stat label="Net order flow" value={`${p.net_volume_24h >= 0 ? '+' : ''}${num(p.net_volume_24h, 2)} sh`} tone={p.net_volume_24h} />
            <Stat label="Goals / Assists" value={`${p.stats.goals} / ${p.stats.assists}`} sub={`${p.stats.appearances} apps`} />
            <Stat label="Avg rating" value={p.stats.avg_rating ? p.stats.avg_rating.toFixed(2) : '—'} sub={p.position === 'GK' || p.position === 'DEF' ? `${p.stats.clean_sheets} clean sheets` : undefined} />
          </div>

          <div className="card overflow-hidden">
            <div className="flex items-center justify-between border-b border-line px-5 py-4">
              <h2 className="font-semibold">Recent matches</h2>
              <span className="text-xs text-muted">How each match moved the price</span>
            </div>
            <div className="scrollbar-thin overflow-x-auto">
              <table className="w-full min-w-[640px]">
                <thead className="bg-ice/60">
                  <tr>
                    <th className="th">Date</th><th className="th">Opponent</th><th className="th">Result</th>
                    <th className="th text-right">Min</th><th className="th text-right">G</th><th className="th text-right">A</th>
                    <th className="th text-right">Rating</th><th className="th text-right">Price impact</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-line">
                  {(matchesQ.data ?? []).map((m) => (
                    <tr key={m.id} className="hover:bg-ice/50">
                      <td className="td text-muted">{shortDate(m.match_date)}</td>
                      <td className="td font-medium">{m.opponent}<span className="block text-xs font-normal text-muted">{m.competition}</span></td>
                      <td className="td">
                        {m.result && <span className={clsx('rounded-md px-1.5 py-0.5 text-xs font-bold', m.result.startsWith('W') ? 'bg-gain-soft text-gain' : m.result.startsWith('L') ? 'bg-loss-soft text-loss-strong' : 'bg-slate-100 text-ink-2')}>{m.result}</span>}
                        {m.clean_sheet && (p.position === 'GK' || p.position === 'DEF') && <span className="ml-1.5 text-xs text-sky-deep">CS</span>}
                      </td>
                      <td className="td num text-right">{m.minutes_played || <span className="text-muted">DNP</span>}</td>
                      <td className="td num text-right font-semibold">{m.goals || <span className="text-slate-300">0</span>}</td>
                      <td className="td num text-right font-semibold">{m.assists || <span className="text-slate-300">0</span>}</td>
                      <td className="td text-right"><RatingPill rating={m.match_rating} played={m.minutes_played > 0} /></td>
                      <td className={clsx('td num text-right font-semibold', trendColor(m.price_impact_pct))}>{pct(m.price_impact_pct)}</td>
                    </tr>
                  ))}
                  {matchesQ.data?.length === 0 && <tr><td className="td text-center text-muted" colSpan={8}>No matches recorded yet.</td></tr>}
                </tbody>
              </table>
            </div>
          </div>
        </div>

        <aside className="space-y-4 lg:sticky lg:top-32 lg:self-start">
          <OrderTicket playerId={p.id} playerName={p.name} price={price} liquidity={p.total_shares_circulating} owned={p.my_quantity}
            onFilled={() => setVersion((v) => v + 1)} />
          {p.my_quantity > 0 && (
            <div className="card p-5">
              <p className="label">Your position</p>
              <div className="mt-3 grid grid-cols-2 gap-y-3 text-sm">
                <span className="text-muted">Shares</span><span className="num text-right font-semibold">{shares(p.my_quantity)}</span>
                <span className="text-muted">Avg cost</span><span className="num text-right">{money(p.my_average_price ?? 0)}</span>
                <span className="text-muted">Market value</span><span className="num text-right font-semibold">{money(positionValue)}</span>
                <span className="text-muted">Unrealized P&amp;L</span>
                <span className={clsx('num text-right font-semibold', trendColor(positionPnl))}>
                  {signedMoney(positionPnl)} <span className="text-xs">({pct(p.my_average_price ? (price / p.my_average_price - 1) * 100 : 0)})</span>
                </span>
              </div>
            </div>
          )}
        </aside>
      </div>
    </div>
  )
}

function Stat({ label, value, sub, tone }: { label: string; value: string; sub?: string; tone?: number }) {
  return (
    <div className="card p-4">
      <p className="label">{label}</p>
      <p className={clsx('num mt-1 text-sm font-bold', tone !== undefined && trendColor(tone))}>{value}</p>
      {sub && <p className="text-xs text-muted">{sub}</p>}
    </div>
  )
}

function RatingPill({ rating, played }: { rating: number; played: boolean }) {
  if (!played) return <span className="text-xs text-muted">—</span>
  const tone = rating >= 8 ? 'bg-gain text-white' : rating >= 7 ? 'bg-emerald-100 text-emerald-800' : rating >= 6 ? 'bg-amber-100 text-amber-800' : 'bg-loss-soft text-loss-strong'
  return <span className={clsx('num inline-block min-w-10 rounded-md px-1.5 py-0.5 text-center text-xs font-bold', tone)}>{rating.toFixed(1)}</span>
}

function PlayerSkeleton() {
  return (
    <div className="space-y-6">
      <div className="flex items-center gap-4"><Skeleton className="h-16 w-16 rounded-full" /><div className="space-y-2"><Skeleton className="h-7 w-56" /><Skeleton className="h-4 w-40" /></div></div>
      <div className="grid gap-6 lg:grid-cols-[1fr_360px]"><Skeleton className="h-96" /><Skeleton className="h-96" /></div>
    </div>
  )
}
