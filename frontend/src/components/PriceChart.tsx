/**
 * Interactive price chart (Recharts): area line or OHLC candlesticks, with a
 * marker on every point where a real match moved the price.
 */
import { useMemo } from 'react'
import {
  Area, Bar, CartesianGrid, ComposedChart, ReferenceDot, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from 'recharts'
import { money, pct } from '../lib/format'
import type { Candle, MatchLine, PricePoint } from '../lib/types'

const GAIN = '#059669'
const LOSS = '#f05252'
const SKY = '#0ea5e9'

function tickLabel(t: number, range: string) {
  const d = new Date(t)
  if (range === '1D') return d.toLocaleTimeString('en-US', { hour: 'numeric' })
  return d.toLocaleDateString('en-US', { month: 'short', day: 'numeric' })
}

interface Props {
  points: PricePoint[]
  candles: Candle[]
  matches: MatchLine[]
  range: string
  mode: 'line' | 'candles'
  reference?: number
}

export function PriceChart({ points, candles, matches, range, mode, reference }: Props) {
  const lineData = useMemo(() => points.map((p) => ({ t: new Date(p.t).getTime(), price: p.price, reason: p.reason })), [points])
  const candleData = useMemo(() => candles.map((c) => ({ ...c, t: new Date(c.t).getTime(), range: [c.low, c.high] as [number, number] })), [candles])
  const start = lineData[0]?.t ?? 0
  const up = lineData.length > 1 ? lineData[lineData.length - 1].price >= lineData[0].price : true
  const color = up ? GAIN : LOSS

  // Match markers: place a dot at the price recorded at each match time inside the window.
  const markers = useMemo(() => {
    const byTime = new Map(lineData.filter((d) => d.reason === 'MATCH_UPDATE').map((d) => [d.t, d.price]))
    return matches
      .map((m) => ({ m, t: new Date(m.match_date).getTime() }))
      .filter(({ t }) => t >= start && byTime.has(t))
      .map(({ m, t }) => ({ m, t, price: byTime.get(t)! }))
  }, [matches, lineData, start])

  // In candle mode the x-axis is categorical (one slot per candle), so snap each match to its candle.
  const candleMarkers = useMemo(() => {
    if (mode !== 'candles' || !candleData.length) return []
    return markers.flatMap(({ m, t }) => {
      let idx = -1
      for (let i = 0; i < candleData.length && candleData[i].t <= t; i++) idx = i
      return idx >= 0 ? [{ m, t: candleData[idx].t, price: candleData[idx].high }] : []
    })
  }, [markers, candleData, mode])
  const shownMarkers = mode === 'line' ? markers : candleMarkers
  const matchAt = useMemo(() => new Map(shownMarkers.map((x) => [x.t, x.m])), [shownMarkers])
  const values = mode === 'line' ? lineData.map((d) => d.price) : candleData.flatMap((c) => [c.low, c.high])
  const lo = Math.min(...values), hi = Math.max(...values)
  const pad = (hi - lo) * 0.12 || hi * 0.02 || 1

  if (!lineData.length) return <div className="grid h-full place-items-center text-sm text-muted">No price data for this range yet.</div>

  return (
    <ResponsiveContainer width="100%" height="100%">
      <ComposedChart data={(mode === 'line' ? lineData : candleData) as object[]} margin={{ top: 12, right: 8, bottom: 0, left: 0 }}>
        <defs>
          <linearGradient id="priceFill" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor={color} stopOpacity={0.22} />
            <stop offset="100%" stopColor={color} stopOpacity={0} />
          </linearGradient>
        </defs>
        <CartesianGrid stroke="#e2e8f0" strokeDasharray="3 3" vertical={false} />
        <XAxis dataKey="t" {...(mode === 'line' ? { type: 'number' as const, scale: 'time' as const, domain: ['dataMin', 'dataMax'] } : { type: 'category' as const })}
          tickFormatter={(t) => tickLabel(t, range)}
          tick={{ fontSize: 11, fill: '#64748b' }} axisLine={false} tickLine={false} minTickGap={40} />
        <YAxis domain={[lo - pad, hi + pad]} orientation="right" tickFormatter={(v) => `$${Number(v).toFixed(v >= 100 ? 0 : 2)}`}
          tick={{ fontSize: 11, fill: '#64748b' }} axisLine={false} tickLine={false} width={56} />
        {reference !== undefined && <ReferenceLine y={reference} stroke="#94a3b8" strokeDasharray="4 4" ifOverflow="extendDomain" />}
        <Tooltip
          cursor={{ stroke: SKY, strokeWidth: 1, strokeDasharray: '3 3' }}
          content={({ active, payload }) => {
            if (!active || !payload?.length) return null
            const d = payload[0].payload as { t: number; price?: number; open?: number; high?: number; low?: number; close?: number }
            const m = matchAt.get(d.t)
            return (
              <div className="card min-w-44 p-3 text-xs">
                <p className="font-semibold text-muted">{new Date(d.t).toLocaleString('en-US', { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' })}</p>
                {d.price !== undefined ? <p className="num mt-1 text-base font-bold">{money(d.price)}</p> : (
                  <div className="num mt-1 grid grid-cols-2 gap-x-3">
                    <span className="text-muted">Open</span><span className="text-right">{money(d.open!)}</span>
                    <span className="text-muted">High</span><span className="text-right">{money(d.high!)}</span>
                    <span className="text-muted">Low</span><span className="text-right">{money(d.low!)}</span>
                    <span className="text-muted">Close</span><span className="text-right font-semibold">{money(d.close!)}</span>
                  </div>
                )}
                {m && (
                  <div className="mt-2 border-t border-line pt-2">
                    <p className="font-semibold">⚽ vs {m.opponent} <span className="text-muted">{m.result}</span></p>
                    <p className="text-muted">{m.goals}G · {m.assists}A · rating {m.match_rating.toFixed(1)} · {m.minutes_played}'</p>
                    <p className={`num font-semibold ${m.price_impact_pct >= 0 ? 'text-gain' : 'text-loss-strong'}`}>Match impact {pct(m.price_impact_pct)}</p>
                  </div>
                )}
              </div>
            )
          }}
        />
        {mode === 'line' ? (
          <Area type="monotone" dataKey="price" stroke={color} strokeWidth={2} fill="url(#priceFill)" isAnimationActive={false} dot={false}
            activeDot={{ r: 4, fill: color, stroke: '#fff', strokeWidth: 2 }} />
        ) : (
          <Bar dataKey="range" isAnimationActive={false} shape={<CandleShape />} />
        )}
        {shownMarkers.map(({ m, t, price }) => (
          <ReferenceDot key={m.id} x={t} y={price} r={5} ifOverflow="visible"
            fill={m.price_impact_pct >= 0 ? GAIN : LOSS} stroke="#fff" strokeWidth={2} />
        ))}
      </ComposedChart>
    </ResponsiveContainer>
  )
}

// Recharts gives a bar spanning low..high; we draw the wick there and the body between open and close.
function CandleShape(props: unknown) {
  const { x, y, width, height, payload } = props as { x: number; y: number; width: number; height: number; payload: Candle }
  if (!payload || height === undefined) return null
  const { open, close, high, low } = payload
  const span = high - low || 1
  const yOf = (v: number) => y + ((high - v) / span) * height
  const bodyTop = yOf(Math.max(open, close))
  const bodyH = Math.max(1.5, Math.abs(yOf(open) - yOf(close)))
  const color = close >= open ? GAIN : LOSS
  const cx = x + width / 2
  const bw = Math.max(2, Math.min(12, width * 0.7))
  return (
    <g>
      <line x1={cx} x2={cx} y1={y} y2={y + Math.max(height, 1)} stroke={color} strokeWidth={1.2} />
      <rect x={cx - bw / 2} y={bodyTop} width={bw} height={bodyH} fill={color} rx={1} />
    </g>
  )
}
