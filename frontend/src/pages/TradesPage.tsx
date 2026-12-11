import clsx from 'clsx'
import { ChevronLeft, ChevronRight, ReceiptText, Search } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Avatar, EmptyState, ErrorBox, Segmented, Skeleton } from '../components/ui'
import { api } from '../lib/api'
import { dateTime, money, shares } from '../lib/format'
import type { Page, Trade } from '../lib/types'
import { useFetch } from '../lib/useFetch'

type SideFilter = 'ALL' | 'BUY' | 'SELL'

export function TradesPage() {
  const [page, setPage] = useState(1)
  const [side, setSide] = useState<SideFilter>('ALL')
  const [search, setSearch] = useState('')
  const [debounced, setDebounced] = useState('')
  const pageSize = 15

  useEffect(() => {
    const t = setTimeout(() => { setDebounced(search); setPage(1) }, 250)
    return () => clearTimeout(t)
  }, [search])

  const q = useFetch(() => api.get<Page<Trade>>('/api/trades', { page, page_size: pageSize, side: side === 'ALL' ? undefined : side, q: debounced }), [page, side, debounced])
  const stats = useFetch(() => api.get<Record<'BUY' | 'SELL', { count: number; amount: number }>>('/api/trades/stats'), [])

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight sm:text-3xl">Trade history</h1>
          <p className="mt-1 text-sm text-muted">Every order you've executed, newest first.</p>
        </div>
        {stats.data && (
          <div className="flex gap-6 text-sm">
            <div><p className="label">Buys</p><p className="num mt-0.5 font-bold">{stats.data.BUY.count} · {money(stats.data.BUY.amount)}</p></div>
            <div><p className="label">Sells</p><p className="num mt-0.5 font-bold">{stats.data.SELL.count} · {money(stats.data.SELL.amount)}</p></div>
          </div>
        )}
      </div>

      <div className="card overflow-hidden">
        <div className="flex flex-wrap items-center gap-3 border-b border-line p-4">
          <div className="relative min-w-56 flex-1">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
            <input className="input pl-9" placeholder="Filter by player…" value={search} onChange={(e) => setSearch(e.target.value)} aria-label="Filter by player" />
          </div>
          <Segmented options={[{ value: 'ALL', label: 'All' }, { value: 'BUY', label: 'Buys' }, { value: 'SELL', label: 'Sells' }]} value={side}
            onChange={(v) => { setSide(v); setPage(1) }} />
        </div>

        {q.error && <div className="p-4"><ErrorBox message={q.error} onRetry={() => q.reload()} /></div>}
        {q.loading && !q.data ? (
          <div className="space-y-3 p-4">{Array.from({ length: 6 }).map((_, i) => <Skeleton key={i} className="h-11" />)}</div>
        ) : q.data && q.data.items.length === 0 ? (
          <EmptyState icon={<ReceiptText className="h-6 w-6" />} title="No trades found"
            body={side !== 'ALL' || debounced ? 'Nothing matches these filters.' : 'Your executed orders will appear here.'}
            action={<Link to="/" className="btn-primary">Go to market</Link>} />
        ) : q.data && (
          <>
            <div className="scrollbar-thin overflow-x-auto">
              <table className={clsx('w-full min-w-[720px] transition-opacity', q.loading && 'opacity-60')}>
                <thead className="bg-ice/60">
                  <tr>
                    <th className="th">Date</th><th className="th">Player</th><th className="th">Side</th>
                    <th className="th text-right">Shares</th><th className="th text-right">Price</th><th className="th text-right">Total</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-line">
                  {q.data.items.map((t) => (
                    <tr key={t.id} className="hover:bg-ice/50">
                      <td className="td whitespace-nowrap text-muted">{dateTime(t.timestamp)}</td>
                      <td className="td">
                        <Link to={`/players/${t.player_id}`} className="flex items-center gap-3 font-semibold hover:text-sky-deep">
                          <Avatar name={t.player_name} team={t.team} size={28} />{t.player_name}
                        </Link>
                      </td>
                      <td className="td">
                        <span className={clsx('rounded-md px-2 py-0.5 text-xs font-bold', t.trade_type === 'BUY' ? 'bg-gain-soft text-gain' : 'bg-loss-soft text-loss-strong')}>{t.trade_type}</span>
                      </td>
                      <td className="td num text-right">{shares(t.quantity)}</td>
                      <td className="td num text-right text-ink-2">{money(t.execution_price)}</td>
                      <td className={clsx('td num text-right font-semibold', t.trade_type === 'SELL' && 'text-gain')}>
                        {t.trade_type === 'BUY' ? '−' : '+'}{money(t.total_amount)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="flex items-center justify-between border-t border-line px-4 py-3 text-sm">
              <span className="text-muted">
                Showing {(q.data.page - 1) * q.data.page_size + 1}–{Math.min(q.data.page * q.data.page_size, q.data.total)} of {q.data.total}
              </span>
              <div className="flex items-center gap-2">
                <button className="btn-outline px-2.5 py-1.5" disabled={page <= 1} onClick={() => setPage(page - 1)} aria-label="Previous page"><ChevronLeft className="h-4 w-4" /></button>
                <span className="num font-medium">Page {q.data.page} / {q.data.pages}</span>
                <button className="btn-outline px-2.5 py-1.5" disabled={page >= q.data.pages} onClick={() => setPage(page + 1)} aria-label="Next page"><ChevronRight className="h-4 w-4" /></button>
              </div>
            </div>
          </>
        )}
      </div>
    </div>
  )
}
