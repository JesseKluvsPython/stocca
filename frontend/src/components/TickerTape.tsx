import { Link } from 'react-router-dom'
import { useMarket } from '../context/MarketContext'
import { money, pct } from '../lib/format'

/** Bloomberg-style scrolling strip of every player's live price. */
export function TickerTape() {
  const { players, ticks } = useMarket()
  const items = [...players.values()]
    .map((p) => ({ ...p, price: ticks.get(p.id)?.price ?? p.current_price, change: ticks.get(p.id)?.change_pct ?? p.change_pct }))
    .sort((a, b) => b.market_cap - a.market_cap)
  if (!items.length) return <div className="h-9 border-t border-line bg-ice" />

  const renderRow = (prefix: string) => items.map((p) => (
    <Link key={prefix + p.id} to={`/players/${p.id}`} className="flex items-center gap-2 px-4 text-xs whitespace-nowrap hover:text-sky-deep">
      <span className="font-semibold">{p.name}</span>
      <span className="num text-ink-2">{money(p.price)}</span>
      <span className={`num font-semibold ${p.change > 0 ? 'text-gain' : p.change < 0 ? 'text-loss-strong' : 'text-muted'}`}>
        {p.change > 0 ? '▲' : p.change < 0 ? '▼' : '•'} {pct(p.change)}
      </span>
    </Link>
  ))
  return (
    <div className="h-9 overflow-hidden border-t border-line bg-ice">
      <div className="marquee flex h-full w-max items-center">
        {renderRow('a')}
        {/* Second copy makes the loop seamless: the strip scrolls exactly one copy's width. */}
        <div className="flex items-center" aria-hidden>{renderRow('b')}</div>
      </div>
    </div>
  )
}
