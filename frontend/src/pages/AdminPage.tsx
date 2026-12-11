import clsx from 'clsx'
import { Bot, CloudDownload, Crown, Moon, PlayCircle, Radio, Server, Users } from 'lucide-react'
import { useState, type ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { ErrorBox, Spinner } from '../components/ui'
import { useMarket } from '../context/MarketContext'
import { useToast } from '../context/ToastContext'
import { api } from '../lib/api'
import { money, pct, shares, timeAgo } from '../lib/format'
import type { AdminStatus, MatchdayResult, Mover } from '../lib/types'
import { useFetch } from '../lib/useFetch'

export function AdminPage() {
  const toast = useToast()
  const { tape, players } = useMarket()
  const status = useFetch(() => api.get<AdminStatus>('/api/admin/status'), [])
  const [result, setResult] = useState<MatchdayResult | null>(null)
  const [busy, setBusy] = useState<string | null>(null)
  const [seed, setSeed] = useState('')
  const [days, setDays] = useState('1')

  async function run(name: string, fn: () => Promise<void>) {
    setBusy(name)
    try { await fn() } catch (e) { toast('error', `${name} failed`, e instanceof Error ? e.message : String(e)) } finally {
      setBusy(null)
      status.reload(true)
    }
  }

  const simulate = () => run('Simulate matchday', async () => {
    const r = await api.post<MatchdayResult>('/api/admin/simulate-matchday', undefined, { seed: seed || undefined })
    setResult(r)
  })
  const sync = () => run('API sync', async () => {
    const r = await api.post<MatchdayResult>('/api/admin/sync', undefined, { days_back: days })
    setResult(r)
    toast('success', 'API sync complete', `${r.players_updated} player performances applied`)
  })
  const close = () => run('Daily close', async () => {
    await api.post('/api/admin/daily-close')
    toast('success', 'New trading day started', 'Every price is now its own previous close.')
  })
  const toggleBots = (enabled: boolean) => run('Demo bots', async () => {
    await api.post('/api/admin/bots', undefined, { enabled })
    toast('info', enabled ? 'Demo bots resumed' : 'Demo bots paused')
  })

  const s = status.data
  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight sm:text-3xl">Match control room</h1>
        <p className="mt-1 text-sm text-muted">Developer tools for demos: simulate matchdays, pull real results and run market jobs.</p>
      </div>

      {status.error && <ErrorBox message={status.error} onRetry={() => status.reload()} />}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Info icon={<Server className="h-4 w-4" />} label="Data provider" value={s?.data_provider === 'api_football' ? 'API-Football' : 'Match simulator'}
          sub={s?.api_key_configured ? 'API key configured' : 'No API key (simulator mode)'} />
        <Info icon={<Radio className="h-4 w-4" />} label="Live connections" value={String(s?.websocket_clients ?? '—')} sub="open WebSocket clients" />
        <Info icon={<Users className="h-4 w-4" />} label="In-memory engines" value={`${s?.players_in_price_map ?? '—'} / ${s?.users_in_leaderboard ?? '—'}`} sub="players in price map / users in heap" />
        <Info icon={<Bot className="h-4 w-4" />} label="Demo bots" value={s?.demo_bots_running ? 'Trading' : 'Paused'}
          sub={<button className="font-semibold text-sky-deep hover:underline" disabled={!!busy} onClick={() => toggleBots(!s?.demo_bots_running)}>{s?.demo_bots_running ? 'Pause bots' : 'Resume bots'}</button>} />
      </div>

      <div className="grid gap-4 lg:grid-cols-3">
        <div className="card p-5 lg:col-span-1">
          <div className="flex items-center gap-2"><PlayCircle className="h-5 w-5 text-sky" /><h2 className="font-semibold">Simulate a full matchday</h2></div>
          <p className="mt-2 text-sm text-muted">Plays one round of fixtures for every club with randomized, realistic stats, reprices all {players.size || 60} players and re-ranks the leaderboard.</p>
          <label className="label mt-4 block" htmlFor="seed">Random seed (optional)</label>
          <input id="seed" className="input mt-1.5" placeholder="e.g. 42 for a repeatable demo" value={seed} onChange={(e) => setSeed(e.target.value.replace(/\D/g, ''))} />
          <button className="btn-primary mt-4 w-full py-2.5" onClick={simulate} disabled={!!busy}>
            {busy === 'Simulate matchday' ? <Spinner className="h-4 w-4 text-white" /> : <>Kick off matchday</>}
          </button>
        </div>

        <div className="card p-5">
          <div className="flex items-center gap-2"><CloudDownload className="h-5 w-5 text-sky" /><h2 className="font-semibold">Sync real match data</h2></div>
          <p className="mt-2 text-sm text-muted">Pulls finished fixtures and player ratings from API-Football. Needs <code className="rounded bg-ice-2 px-1">API_FOOTBALL_KEY</code> in the backend's .env.</p>
          <label className="label mt-4 block" htmlFor="days">Days back</label>
          <select id="days" className="input mt-1.5" value={days} onChange={(e) => setDays(e.target.value)}>
            {[0, 1, 2, 3, 7].map((d) => <option key={d} value={d}>{d === 0 ? 'Today only' : `Last ${d} day${d > 1 ? 's' : ''}`}</option>)}
          </select>
          <button className="btn-outline mt-4 w-full py-2.5" onClick={sync} disabled={!!busy}>
            {busy === 'API sync' ? <Spinner className="h-4 w-4" /> : 'Run API sync'}
          </button>
        </div>

        <div className="card p-5">
          <div className="flex items-center gap-2"><Moon className="h-5 w-5 text-sky" /><h2 className="font-semibold">Close the trading day</h2></div>
          <p className="mt-2 text-sm text-muted">Runs automatically at midnight UTC. Sets every player's previous close to the current price, resetting 24h change and volume.</p>
          <button className="btn-outline mt-4 w-full py-2.5" onClick={close} disabled={!!busy}>
            {busy === 'Daily close' ? <Spinner className="h-4 w-4" /> : 'Run daily close'}
          </button>
        </div>
      </div>

      {result && (
        <div className="card p-5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <h2 className="font-semibold">Matchday results <span className="text-muted">· {result.players_updated} players repriced</span></h2>
            {result.leader_after && (
              <p className="flex items-center gap-2 text-sm">
                <Crown className="h-4 w-4 text-amber-500" />
                {result.leader_before !== result.leader_after
                  ? <>New leader: <b>{result.leader_after}</b> (was {result.leader_before})</>
                  : <><b>{result.leader_after}</b> keeps first place</>}
                <Link to="/leaderboard" className="font-semibold text-sky-deep hover:underline">View</Link>
              </p>
            )}
          </div>
          <div className="mt-4 grid gap-6 md:grid-cols-2">
            <MoverList title="Biggest surges" movers={result.biggest_gainers} />
            <MoverList title="Biggest dips" movers={result.biggest_losers} />
          </div>
        </div>
      )}

      <div className="card p-5">
        <h2 className="font-semibold">Live order tape</h2>
        {tape.length === 0 ? <p className="mt-2 text-sm text-muted">Waiting for trades…</p> : (
          <ul className="mt-3 divide-y divide-line text-sm">
            {tape.slice(0, 12).map((t, i) => (
              <li key={`${t.at}-${i}`} className="flex items-center justify-between py-2">
                <span><b>{t.username}</b> <span className={t.side === 'BUY' ? 'text-gain' : 'text-loss-strong'}>{t.side}</span> {shares(t.quantity)} × {players.get(t.player_id)?.name ?? `#${t.player_id}`}</span>
                <span className="num text-muted">{money(t.price)} · {timeAgo(t.at)}</span>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  )
}

function Info({ icon, label, value, sub }: { icon: ReactNode; label: string; value: string; sub?: ReactNode }) {
  return (
    <div className="card p-4">
      <p className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-muted"><span className="text-sky">{icon}</span>{label}</p>
      <p className="mt-1.5 font-bold">{value}</p>
      {sub && <div className="mt-0.5 text-xs text-muted">{sub}</div>}
    </div>
  )
}

function MoverList({ title, movers }: { title: string; movers: Mover[] }) {
  return (
    <div>
      <p className="label">{title}</p>
      {movers.length === 0 ? <p className="mt-2 text-sm text-muted">None this round.</p> : (
        <ul className="mt-2 space-y-1.5">
          {movers.map((m) => (
            <li key={m.player_id}>
              <Link to={`/players/${m.player_id}`} className="flex items-center justify-between rounded-xl px-2 py-1.5 text-sm hover:bg-ice">
                <span className="min-w-0">
                  <span className="block truncate font-semibold">{m.name}</span>
                  <span className="block truncate text-xs text-muted">vs {m.opponent} {m.result} · {m.goals}G {m.assists}A · {m.rating ? m.rating.toFixed(1) : 'DNP'}</span>
                </span>
                <span className="text-right">
                  <span className={clsx('num block font-bold', m.impact_pct >= 0 ? 'text-gain' : 'text-loss-strong')}>{pct(m.impact_pct)}</span>
                  <span className="num text-xs text-muted">{money(m.old_price)} → {money(m.new_price)}</span>
                </span>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
