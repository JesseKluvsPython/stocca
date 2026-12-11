import clsx from 'clsx'
import { ArrowDownRight, ArrowUpRight, Loader2 } from 'lucide-react'
import { useEffect, useRef, useState, type ReactNode } from 'react'
import { money, pct } from '../lib/format'
import type { Position } from '../lib/types'

// Club colours for avatar rings (falls back to a hash-picked blue).
const TEAM_COLORS: Record<string, [string, string]> = {
  'Manchester City': ['#6CABDD', '#ffffff'], Liverpool: ['#C8102E', '#ffffff'], Arsenal: ['#EF0107', '#ffffff'],
  Chelsea: ['#034694', '#ffffff'], 'Manchester United': ['#DA291C', '#FBE122'], 'Aston Villa': ['#670E36', '#95BFE5'],
  'Newcastle United': ['#241F20', '#ffffff'], 'West Ham United': ['#7A263A', '#1BB1E7'], 'Real Madrid': ['#FEBE10', '#00529F'],
  'FC Barcelona': ['#A50044', '#004D98'], 'Atlético Madrid': ['#CB3524', '#ffffff'], 'Bayern Munich': ['#DC052D', '#ffffff'],
  'Borussia Dortmund': ['#FDE100', '#000000'], Inter: ['#0068A8', '#000000'], 'AC Milan': ['#FB090B', '#000000'],
  Juventus: ['#000000', '#ffffff'], Napoli: ['#12A0D7', '#ffffff'], 'Paris Saint-Germain': ['#004170', '#DA291C'],
  'Inter Miami': ['#F7B5CD', '#231F20'], 'Al Nassr': ['#FCDA00', '#0A2A6A'],
}

export function teamColors(team: string): [string, string] {
  if (TEAM_COLORS[team]) return TEAM_COLORS[team]
  let h = 0
  for (const c of team) h = (h * 31 + c.charCodeAt(0)) % 360
  return [`hsl(${190 + (h % 30)} 80% 45%)`, '#ffffff']
}

export function Avatar({ name, team, size = 40 }: { name: string; team: string; size?: number }) {
  const [bg, fg] = teamColors(team)
  const initials = name.split(' ').filter(Boolean).map((p) => p[0]).slice(0, 2).join('').toUpperCase()
  return (
    <div
      className="grid shrink-0 place-items-center rounded-full font-bold ring-2 ring-white shadow-sm"
      style={{ width: size, height: size, background: `linear-gradient(135deg, ${bg}, ${bg}cc)`, color: fg, fontSize: size * 0.36 }}
      aria-hidden
    >
      {initials}
    </div>
  )
}

const POS_STYLE: Record<Position, string> = {
  FWD: 'bg-rose-50 text-rose-700 ring-rose-200',
  MID: 'bg-sky-50 text-sky-700 ring-sky-200',
  DEF: 'bg-emerald-50 text-emerald-700 ring-emerald-200',
  GK: 'bg-amber-50 text-amber-700 ring-amber-200',
}

export function PositionBadge({ position }: { position: Position }) {
  return <span className={clsx('rounded-md px-1.5 py-0.5 text-[10px] font-bold tracking-wider ring-1', POS_STYLE[position])}>{position}</span>
}

export function ChangeBadge({ value, size = 'sm' }: { value: number; size?: 'sm' | 'lg' }) {
  const up = value > 0, down = value < 0
  const Icon = down ? ArrowDownRight : ArrowUpRight
  return (
    <span className={clsx(
      'num inline-flex items-center gap-0.5 rounded-lg font-semibold',
      size === 'lg' ? 'px-2.5 py-1 text-sm' : 'px-1.5 py-0.5 text-xs',
      up && 'bg-gain-soft text-gain', down && 'bg-loss-soft text-loss-strong', !up && !down && 'bg-slate-100 text-muted',
    )}>
      {(up || down) && <Icon className={size === 'lg' ? 'h-4 w-4' : 'h-3 w-3'} />}
      {pct(value)}
    </span>
  )
}

/** Shows a price and briefly flashes green/red whenever it changes. */
export function FlashPrice({ value, className }: { value: number; className?: string }) {
  const prev = useRef(value)
  const [flash, setFlash] = useState<'' | 'flash-up' | 'flash-down'>('')
  useEffect(() => {
    if (value !== prev.current) {
      setFlash(value > prev.current ? 'flash-up' : 'flash-down')
      prev.current = value
      const t = setTimeout(() => setFlash(''), 1100)
      return () => clearTimeout(t)
    }
  }, [value])
  return <span className={clsx('num rounded px-1 -mx-1', flash, className)}>{money(value)}</span>
}

export function Sparkline({ data, width = 110, height = 32, positive }: { data: number[]; width?: number; height?: number; positive?: boolean }) {
  if (data.length < 2) return <div style={{ width, height }} />
  const min = Math.min(...data), max = Math.max(...data)
  const span = max - min || 1
  const pts = data.map((v, i) => [(i / (data.length - 1)) * width, height - 3 - ((v - min) / span) * (height - 6)])
  const up = positive ?? data[data.length - 1] >= data[0]
  const color = up ? '#059669' : '#f05252'
  const line = pts.map(([x, y], i) => `${i ? 'L' : 'M'}${x.toFixed(1)},${y.toFixed(1)}`).join(' ')
  const id = `spark-${up ? 'g' : 'r'}`
  return (
    <svg width={width} height={height} viewBox={`0 0 ${width} ${height}`} aria-hidden>
      <defs>
        <linearGradient id={id} x1="0" x2="0" y1="0" y2="1">
          <stop offset="0%" stopColor={color} stopOpacity={0.18} />
          <stop offset="100%" stopColor={color} stopOpacity={0} />
        </linearGradient>
      </defs>
      <path d={`${line} L${width},${height} L0,${height} Z`} fill={`url(#${id})`} />
      <path d={line} fill="none" stroke={color} strokeWidth={1.6} strokeLinejoin="round" strokeLinecap="round" />
    </svg>
  )
}

export function StatCard({ label, value, sub, icon, accent }: { label: string; value: ReactNode; sub?: ReactNode; icon?: ReactNode; accent?: boolean }) {
  return (
    <div className={clsx('card p-5', accent && 'bg-gradient-to-br from-sky-strong to-sky-deep border-transparent text-white')}>
      <div className="flex items-center justify-between">
        <p className={clsx('text-xs font-semibold uppercase tracking-wide', accent ? 'text-sky-100' : 'text-muted')}>{label}</p>
        {icon && <span className={accent ? 'text-sky-100' : 'text-sky'}>{icon}</span>}
      </div>
      <p className="num mt-2 text-2xl font-bold tracking-tight">{value}</p>
      {sub && <div className={clsx('mt-1 text-sm', accent ? 'text-sky-100' : 'text-muted')}>{sub}</div>}
    </div>
  )
}

export function Spinner({ className }: { className?: string }) {
  return <Loader2 className={clsx('h-5 w-5 animate-spin text-sky', className)} />
}

export function Skeleton({ className }: { className?: string }) {
  return <div className={clsx('animate-pulse rounded-lg bg-slate-200/70', className)} />
}

export function ErrorBox({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div className="card flex items-center justify-between gap-4 border-loss/30 bg-loss-soft/40 p-4 text-sm text-loss-strong">
      <span>{message}</span>
      {onRetry && <button className="btn-outline" onClick={onRetry}>Retry</button>}
    </div>
  )
}

export function EmptyState({ icon, title, body, action }: { icon: ReactNode; title: string; body?: string; action?: ReactNode }) {
  return (
    <div className="flex flex-col items-center justify-center px-6 py-14 text-center">
      <div className="grid h-12 w-12 place-items-center rounded-2xl bg-ice-2 text-sky-deep">{icon}</div>
      <p className="mt-4 font-semibold">{title}</p>
      {body && <p className="mt-1 max-w-sm text-sm text-muted">{body}</p>}
      {action && <div className="mt-5">{action}</div>}
    </div>
  )
}

export function Segmented<T extends string>({ options, value, onChange, size = 'sm' }: {
  options: { value: T; label: ReactNode }[]; value: T; onChange: (v: T) => void; size?: 'sm' | 'md'
}) {
  return (
    <div className="inline-flex rounded-xl bg-ice-2/70 p-1">
      {options.map((o) => (
        <button
          key={o.value}
          onClick={() => onChange(o.value)}
          className={clsx(
            'rounded-lg font-semibold transition',
            size === 'sm' ? 'px-3 py-1 text-xs' : 'px-4 py-1.5 text-sm',
            value === o.value ? 'bg-white text-navy shadow-sm' : 'text-muted hover:text-navy',
          )}
        >
          {o.label}
        </button>
      ))}
    </div>
  )
}
