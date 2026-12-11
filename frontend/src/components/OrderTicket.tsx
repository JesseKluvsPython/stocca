import clsx from 'clsx'
import { AlertCircle, ArrowLeft, CheckCircle2 } from 'lucide-react'
import { useMemo, useState } from 'react'
import { useAuth } from '../context/AuthContext'
import { useToast } from '../context/ToastContext'
import { api } from '../lib/api'
import { money, shares } from '../lib/format'
import type { Side, TradeExecution } from '../lib/types'
import { Segmented, Spinner } from './ui'

// Mirrors backend/app/core/config.py so the ticket can preview the price impact.
const IMPACT_COEFFICIENT = 5
const MAX_TRADE_IMPACT = 0.02

interface Props {
  playerId: number
  playerName: string
  price: number
  liquidity: number
  owned: number
  onFilled: (r: TradeExecution) => void
}

export function OrderTicket({ playerId, playerName, price, liquidity, owned, onFilled }: Props) {
  const { user, setCash } = useAuth()
  const toast = useToast()
  const [side, setSide] = useState<Side>('BUY')
  const [unit, setUnit] = useState<'shares' | 'dollars'>('shares')
  const [amount, setAmount] = useState('')
  const [review, setReview] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const cash = user?.cash_balance ?? 0

  // Any edit to the order sends the user back from the review step.
  const edit = <T,>(setter: (v: T) => void) => (v: T) => { setter(v); setReview(false); setError(null) }
  const changeSide = edit(setSide)
  const changeAmount = edit(setAmount)

  const value = Number(amount)
  // Shares are rounded DOWN to 4 decimals so a dollar-amount order never costs more than typed.
  const qty = unit === 'shares' ? value : Math.floor((value / price) * 10000) / 10000
  const total = qty * price
  const impact = Math.min(MAX_TRADE_IMPACT, (IMPACT_COEFFICIENT * qty) / (liquidity || 1)) * 100

  const problem = useMemo(() => {
    if (!amount) return null
    if (!Number.isFinite(value) || value <= 0) return 'Enter an amount greater than zero.'
    if (qty < 0.0001) return 'Minimum order is 0.0001 shares.'
    if (side === 'BUY' && total > cash + 1e-9) return `Not enough cash. You have ${money(cash)} available.`
    if (side === 'SELL' && qty > owned + 1e-9) return owned > 0 ? `You only own ${shares(owned)} shares.` : `You don't own any ${playerName} shares to sell.`
    return null
  }, [amount, value, qty, side, total, cash, owned, playerName])

  function setFraction(f: number) {
    if (side === 'BUY') {
      const dollars = Math.floor(cash * f * 100) / 100
      changeAmount(unit === 'dollars' ? dollars.toFixed(2) : (Math.floor((dollars / price) * 10000) / 10000).toString())
    } else {
      const q = Math.floor(owned * f * 10000) / 10000
      changeAmount(unit === 'shares' ? q.toString() : (Math.floor(q * price * 100) / 100).toFixed(2))
    }
  }

  async function submit() {
    setBusy(true)
    setError(null)
    try {
      const res = await api.post<TradeExecution>('/api/trades', { player_id: playerId, side, quantity: qty.toFixed(6) })
      setCash(res.cash_balance)
      toast('success', `${side === 'BUY' ? 'Bought' : 'Sold'} ${shares(res.trade.quantity)} ${playerName}`,
        `Filled at ${money(res.trade.execution_price)} · total ${money(res.trade.total_amount)}`)
      setAmount('')
      setReview(false)
      onFilled(res)
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Order failed')
      setReview(false)
    } finally {
      setBusy(false)
    }
  }

  const isBuy = side === 'BUY'
  return (
    <div className="card overflow-hidden">
      <div className="grid grid-cols-2 border-b border-line">
        {(['BUY', 'SELL'] as Side[]).map((s) => (
          <button key={s} onClick={() => changeSide(s)}
            className={clsx('py-3 text-sm font-bold tracking-wide transition',
              side === s ? (s === 'BUY' ? 'bg-gain-soft/60 text-gain shadow-[inset_0_-2px_0_#059669]' : 'bg-loss-soft/60 text-loss-strong shadow-[inset_0_-2px_0_#e02424]') : 'text-muted hover:bg-ice')}>
            {s === 'BUY' ? 'Buy' : 'Sell'}
          </button>
        ))}
      </div>

      <div className="space-y-4 p-5">
        {!review ? (
          <>
            <div className="flex items-center justify-between">
              <span className="label">Order in</span>
              <Segmented options={[{ value: 'shares', label: 'Shares' }, { value: 'dollars', label: 'Dollars' }]} value={unit}
                onChange={(u) => { setUnit(u); changeAmount('') }} />
            </div>
            <div className="relative">
              {unit === 'dollars' && <span className="absolute left-3.5 top-1/2 -translate-y-1/2 text-lg font-semibold text-muted">$</span>}
              <input
                className={clsx('input num py-3 text-right text-2xl font-bold', unit === 'dollars' && 'pl-8', problem && 'border-loss focus:border-loss focus:ring-loss/15')}
                inputMode="decimal" placeholder="0" value={amount}
                onChange={(e) => { if (/^\d*\.?\d{0,6}$/.test(e.target.value)) changeAmount(e.target.value) }}
                aria-label={unit === 'shares' ? 'Number of shares' : 'Dollar amount'}
              />
            </div>
            <div className="grid grid-cols-4 gap-2">
              {[0.25, 0.5, 0.75, 1].map((f) => (
                <button key={f} className="btn-outline px-0 py-1.5 text-xs" onClick={() => setFraction(f)} disabled={isBuy ? cash <= 0 : owned <= 0}>
                  {f === 1 ? 'Max' : `${f * 100}%`}
                </button>
              ))}
            </div>

            <dl className="space-y-2 rounded-xl bg-ice/70 p-4 text-sm">
              <Row label="Market price" value={money(price)} />
              {unit === 'dollars' && <Row label="Shares" value={shares(qty || 0)} />}
              <Row label={isBuy ? 'Estimated cost' : 'Estimated proceeds'} value={money(total || 0)} strong />
              <Row label="Est. price impact" value={qty > 0 ? `${isBuy ? '+' : '−'}${impact.toFixed(3)}%` : '—'} />
              <div className="my-1 h-px bg-line" />
              <Row label="Cash available" value={money(cash)} />
              <Row label="Shares owned" value={shares(owned)} />
            </dl>

            {(problem || error) && (
              <p className="flex items-start gap-2 text-sm text-loss-strong" role="alert"><AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />{problem ?? error}</p>
            )}
            <button className={clsx('btn w-full py-3 text-white', isBuy ? 'bg-gain hover:bg-emerald-700' : 'bg-loss-strong hover:bg-red-700')}
              disabled={!amount || !!problem || qty <= 0} onClick={() => setReview(true)}>
              Review order
            </button>
          </>
        ) : (
          <>
            <button className="flex items-center gap-1 text-sm font-semibold text-muted hover:text-navy" onClick={() => setReview(false)}>
              <ArrowLeft className="h-4 w-4" /> Edit
            </button>
            <div className="rounded-xl border border-line p-4">
              <p className="text-sm text-muted">You are about to</p>
              <p className="mt-1 text-lg font-bold">
                <span className={isBuy ? 'text-gain' : 'text-loss-strong'}>{isBuy ? 'Buy' : 'Sell'}</span> {shares(qty)} shares of {playerName}
              </p>
              <dl className="mt-3 space-y-2 text-sm">
                <Row label="At market price" value={money(price)} />
                <Row label={isBuy ? 'Total cost' : 'Total proceeds'} value={money(total)} strong />
                <Row label="Cash after" value={money(isBuy ? cash - total : cash + total)} />
                <Row label="Price impact" value={`${isBuy ? '+' : '−'}${impact.toFixed(3)}%`} />
              </dl>
              <p className="mt-3 text-xs text-muted">Market orders fill at the live price at the moment they execute, which can differ slightly from this preview if someone else trades first.</p>
            </div>
            <button className={clsx('btn w-full py-3 text-white', isBuy ? 'bg-gain hover:bg-emerald-700' : 'bg-loss-strong hover:bg-red-700')} onClick={submit} disabled={busy}>
              {busy ? <Spinner className="h-4 w-4 text-white" /> : <><CheckCircle2 className="h-4 w-4" /> Confirm {isBuy ? 'buy' : 'sell'}</>}
            </button>
          </>
        )}
      </div>
    </div>
  )
}

function Row({ label, value, strong }: { label: string; value: string; strong?: boolean }) {
  return (
    <div className="flex items-center justify-between">
      <dt className="text-muted">{label}</dt>
      <dd className={clsx('num', strong && 'font-bold text-navy')}>{value}</dd>
    </div>
  )
}
