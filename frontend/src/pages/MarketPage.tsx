import clsx from 'clsx'
import { Activity, ArrowDownRight, ArrowUpDown, ArrowUpRight, Flame, LayoutGrid, List, Search, SearchX } from 'lucide-react'
import { useEffect, useMemo, useState, type ReactNode } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { Avatar, ChangeBadge, EmptyState, ErrorBox, FlashPrice, PositionBadge, Segmented, Skeleton, Sparkline } from '../components/ui'
import { useMarket } from '../context/MarketContext'
import { api } from '../lib/api'
import { money, moneyCompact, num, pct, shares } from '../lib/format'
import type { MarketSummary, Player, Position, TickerItem } from '../lib/types'
import { useFetch } from '../lib/useFetch'

type SortKey = 'market_cap' | 'price' | 'change' | 'volume' | 'name'
const POSITIONS: (Position | 'ALL')[] = ['ALL', 'FWD', 'MID', 'DEF', 'GK']

export function MarketPage() {
  const { ticks, matchdayVersion, tape, players: directory } = useMarket()
  const playersQ = useFetch(() => api.get<Player[]>('/api/players'), [matchdayVersion])
  const summaryQ = useFetch(() => api.get<MarketSummary>('/api/market/summary', { limit: 6 }), [matchdayVersion])
  const reloadSummary = summaryQ.reload
  useEffect(() => {
    const id = setInterval(() => reloadSummary(true), 10000)
    return () => clearInterval(id)
  }, [reloadSummary])

  const [q, setQ] = useState('')
  const [position, setPosition] = useState<Position | 'ALL'>('ALL')
  const [league, setLeague] = useState('ALL')
  const [sort, setSort] = useState<SortKey>('market_cap')
  const [desc, setDesc] = useState(true)
  const [view, setView] = useState<'table' | 'grid'>('table')

  // Merge REST data with live WebSocket ticks (Map lookups are O(1)).
  const rows = useMemo(() => (playersQ.data ?? []).map((p) => {
    const t = ticks.get(p.id)
    const price = t?.price ?? p.current_price
    return {
      ...p,
      current_price: price,
      change_pct: t?.change_pct ?? p.change_pct,
      volume_24h: t?.volume_24h ?? p.volume_24h,
      trades_24h: t?.trades_24h ?? p.trades_24h,
      market_cap: p.market_cap * (price / p.current_price),
      sparkline: [...p.sparkline.slice(0, -1), price],
    }
  }), [playersQ.data, ticks])

  const leagues = useMemo(() => [...new Set(rows.map((r) => r.league))].sort(), [rows])

  const filtered = useMemo(() => {
    const needle = q.trim().toLowerCase()
    const out = rows.filter((r) =>
      (position === 'ALL' || r.position === position) &&
      (league === 'ALL' || r.league === league) &&
      (!needle || r.name.toLowerCase().includes(needle) || r.team.toLowerCase().includes(needle) || (r.nationality ?? '').toLowerCase().includes(needle)))
    const key: Record<SortKey, (r: Player) => number | string> = {
      market_cap: (r) => r.market_cap, price: (r) => r.current_price, change: (r) => r.change_pct, volume: (r) => r.volume_24h, name: (r) => r.name,
    }
    out.sort((a, b) => {
      const av = key[sort](a), bv = key[sort](b)
      const cmp = typeof av === 'string' ? av.localeCompare(bv as string) : (av as number) - (bv as number)
      return desc ? -cmp : cmp
    })
    return out
  }, [rows, q, position, league, sort, desc])

  const advancing = rows.filter((r) => r.change_pct > 0).length
  const declining = rows.filter((r) => r.change_pct < 0).length
  const totalCap = rows.reduce((s, r) => s + r.market_cap, 0)

  function toggleSort(k: SortKey) {
    if (sort === k) setDesc(!desc)
    else { setSort(k); setDesc(k !== 'name') }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight sm:text-3xl">Market</h1>
          <p className="mt-1 text-sm text-muted">Live prices for {rows.length || '…'} players across Europe's top leagues and beyond.</p>
        </div>
        <div className="flex gap-6 text-sm">
          <div><p className="label">Market cap</p><p className="num mt-0.5 font-bold">{moneyCompact(totalCap)}</p></div>
          <div><p className="label">Advancing</p><p className="num mt-0.5 font-bold text-gain">{advancing}</p></div>
          <div><p className="label">Declining</p><p className="num mt-0.5 font-bold text-loss-strong">{declining}</p></div>
        </div>
      </div>

      <div className="grid gap-4 lg:grid-cols-3">
        <TickerStrip title="Top gainers" icon={<ArrowUpRight className="h-4 w-4 text-gain" />} items={summaryQ.data?.gainers} metric="change" />
        <TickerStrip title="Top losers" icon={<ArrowDownRight className="h-4 w-4 text-loss-strong" />} items={summaryQ.data?.losers} metric="change" />
        <TickerStrip title="Most traded (24h)" icon={<Flame className="h-4 w-4 text-amber-500" />} items={summaryQ.data?.most_traded} metric="trades" />
      </div>

      <div className="card overflow-hidden">
        <div className="flex flex-wrap items-center gap-3 border-b border-line p-4">
          <div className="relative min-w-56 flex-1">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
            <input className="input pl-9" placeholder="Search players, clubs, countries…" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Search players" />
          </div>
          <Segmented options={POSITIONS.map((p) => ({ value: p, label: p === 'ALL' ? 'All' : p }))} value={position} onChange={setPosition} />
          <select className="input w-auto py-2" value={league} onChange={(e) => setLeague(e.target.value)} aria-label="League">
            <option value="ALL">All leagues</option>
            {leagues.map((l) => <option key={l}>{l}</option>)}
          </select>
          <Segmented
            options={[{ value: 'table', label: <List className="h-4 w-4" /> }, { value: 'grid', label: <LayoutGrid className="h-4 w-4" /> }]}
            value={view}
            onChange={setView}
          />
        </div>

        {playersQ.error && <div className="p-4"><ErrorBox message={playersQ.error} onRetry={() => playersQ.reload()} /></div>}
        {playersQ.loading && !playersQ.data ? (
          <div className="space-y-3 p-4">{Array.from({ length: 8 }).map((_, i) => <Skeleton key={i} className="h-12" />)}</div>
        ) : filtered.length === 0 ? (
          <EmptyState icon={<SearchX className="h-6 w-6" />} title="No players match" body="Try a different search or clear the filters."
            action={<button className="btn-outline" onClick={() => { setQ(''); setPosition('ALL'); setLeague('ALL') }}>Clear filters</button>} />
        ) : view === 'table' ? (
          <PlayerTable rows={filtered} sort={sort} desc={desc} onSort={toggleSort} />
        ) : (
          <div className="grid gap-4 p-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
            {filtered.map((p) => <PlayerCard key={p.id} p={p} />)}
          </div>
        )}
      </div>

      {tape.length > 0 && (
        <div className="card p-5">
          <div className="mb-3 flex items-center gap-2"><Activity className="h-4 w-4 text-sky" /><h2 className="font-semibold">Live trade feed</h2></div>
          <ul className="divide-y divide-line">
            {tape.slice(0, 8).map((t, i) => (
              <li key={`${t.at}-${i}`} className="flex items-center justify-between py-2 text-sm">
                <span>
                  <span className="font-semibold">{t.username}</span>
                  <span className={clsx('mx-2 rounded-md px-1.5 py-0.5 text-[10px] font-bold', t.side === 'BUY' ? 'bg-gain-soft text-gain' : 'bg-loss-soft text-loss-strong')}>{t.side}</span>
                  <span className="num">{shares(t.quantity)}</span> × <Link className="font-medium hover:text-sky-deep" to={`/players/${t.player_id}`}>{directory.get(t.player_id)?.name ?? `#${t.player_id}`}</Link>
                </span>
                <span className="num text-muted">@ {money(t.price)}</span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  )
}

function TickerStrip({ title, icon, items, metric }: { title: string; icon: ReactNode; items?: TickerItem[]; metric: 'change' | 'trades' }) {
  return (
    <div className="card p-4">
      <div className="mb-2 flex items-center gap-2">{icon}<h2 className="text-sm font-semibold">{title}</h2></div>
      {!items ? <div className="space-y-2">{Array.from({ length: 4 }).map((_, i) => <Skeleton key={i} className="h-8" />)}</div> : (
        <ul className="space-y-0.5">
          {items.slice(0, 5).map((t) => (
            <li key={t.id}>
              <Link to={`/players/${t.id}`} className="flex items-center gap-3 rounded-xl px-2 py-1.5 transition hover:bg-ice">
                <Avatar name={t.name} team={t.team} size={28} />
                <span className="min-w-0 flex-1">
                  <span className="block truncate text-sm font-semibold">{t.name}</span>
                  <span className="block truncate text-xs text-muted">{t.team}</span>
                </span>
                <span className="text-right">
                  <span className="num block text-sm font-semibold">{money(t.price)}</span>
                  {metric === 'change' ? <span className={clsx('num text-xs font-semibold', t.change_pct >= 0 ? 'text-gain' : 'text-loss-strong')}>{pct(t.change_pct)}</span>
                    : <span className="num text-xs text-muted">{t.trades_24h} trades</span>}
                </span>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

function SortHeader({ label, k, sort, desc, onSort, right }: { label: string; k: SortKey; sort: SortKey; desc: boolean; onSort: (k: SortKey) => void; right?: boolean }) {
  return (
    <th className={clsx('th', right && 'text-right')}>
      <button className={clsx('inline-flex items-center gap-1 uppercase hover:text-navy', sort === k && 'text-sky-deep')} onClick={() => onSort(k)}>
        {label}<ArrowUpDown className={clsx('h-3 w-3', sort === k ? 'opacity-100' : 'opacity-40')} />
        <span className="sr-only">{sort === k ? (desc ? 'sorted descending' : 'sorted ascending') : ''}</span>
      </button>
    </th>
  )
}

function PlayerTable({ rows, sort, desc, onSort }: { rows: Player[]; sort: SortKey; desc: boolean; onSort: (k: SortKey) => void }) {
  const navigate = useNavigate()
  return (
    <div className="scrollbar-thin overflow-x-auto">
      <table className="w-full min-w-[760px]">
        <thead className="bg-ice/60">
          <tr>
            <SortHeader label="Player" k="name" sort={sort} desc={desc} onSort={onSort} />
            <SortHeader label="Price" k="price" sort={sort} desc={desc} onSort={onSort} right />
            <SortHeader label="24h" k="change" sort={sort} desc={desc} onSort={onSort} right />
            <th className="th">7 days</th>
            <SortHeader label="Volume" k="volume" sort={sort} desc={desc} onSort={onSort} right />
            <SortHeader label="Mkt cap" k="market_cap" sort={sort} desc={desc} onSort={onSort} right />
            <th className="th" />
          </tr>
        </thead>
        <tbody className="divide-y divide-line">
          {rows.map((p) => (
            <tr key={p.id} className="group cursor-pointer transition hover:bg-ice/70" onClick={() => navigate(`/players/${p.id}`)}>
              <td className="td">
                <div className="flex items-center gap-3">
                  <Avatar name={p.name} team={p.team} size={36} />
                  <div className="min-w-0">
                    <div className="flex items-center gap-2"><span className="truncate font-semibold">{p.name}</span><PositionBadge position={p.position} /></div>
                    <p className="truncate text-xs text-muted">{p.team} · {p.league}</p>
                  </div>
                </div>
              </td>
              <td className="td text-right font-semibold"><FlashPrice value={p.current_price} /></td>
              <td className="td text-right"><ChangeBadge value={p.change_pct} /></td>
              <td className="td"><Sparkline data={p.sparkline} /></td>
              <td className="td num text-right text-ink-2">{num(p.volume_24h, 1)}</td>
              <td className="td num text-right text-ink-2">{moneyCompact(p.market_cap)}</td>
              <td className="td text-right">
                <Link to={`/players/${p.id}`} onClick={(e) => e.stopPropagation()} className="btn-outline px-3 py-1.5 text-xs opacity-80 group-hover:opacity-100">Trade</Link>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function PlayerCard({ p }: { p: Player }) {
  return (
    <Link to={`/players/${p.id}`} className="card group block p-4 transition hover:-translate-y-0.5 hover:border-sky">
      <div className="flex items-center gap-3">
        <Avatar name={p.name} team={p.team} size={42} />
        <div className="min-w-0 flex-1">
          <p className="truncate font-semibold">{p.name}</p>
          <p className="truncate text-xs text-muted">{p.team}</p>
        </div>
        <PositionBadge position={p.position} />
      </div>
      <div className="mt-4 flex items-end justify-between">
        <div>
          <p className="text-xl font-bold"><FlashPrice value={p.current_price} /></p>
          <div className="mt-1"><ChangeBadge value={p.change_pct} /></div>
        </div>
        <Sparkline data={p.sparkline} width={100} height={40} />
      </div>
    </Link>
  )
}
