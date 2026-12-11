import clsx from 'clsx'
import { BarChart3, Briefcase, LogOut, ReceiptText, ShieldCheck, Trophy, Wallet } from 'lucide-react'
import { NavLink, Outlet, useNavigate } from 'react-router-dom'
import { useAuth } from '../context/AuthContext'
import { useMarket } from '../context/MarketContext'
import { money, pct } from '../lib/format'
import { Logo } from './Logo'
import { TickerTape } from './TickerTape'

const NAV = [
  { to: '/', label: 'Market', icon: BarChart3, end: true },
  { to: '/portfolio', label: 'Portfolio', icon: Briefcase },
  { to: '/trades', label: 'Trades', icon: ReceiptText },
  { to: '/leaderboard', label: 'Leaderboard', icon: Trophy },
]

export function Layout() {
  const { user, logout } = useAuth()
  const { leaderboard, connected } = useMarket()
  const navigate = useNavigate()
  const me = user ? leaderboard.find((r) => r.user_id === user.id) : undefined
  const nav = user?.is_admin ? [...NAV, { to: '/admin', label: 'Admin', icon: ShieldCheck }] : NAV

  return (
    <div className="flex min-h-full flex-col">
      <header className="sticky top-0 z-30 border-b border-line bg-white/85 backdrop-blur-md">
        <div className="mx-auto flex h-16 max-w-7xl items-center gap-6 px-4 sm:px-6">
          <NavLink to="/" className="shrink-0"><Logo /></NavLink>
          <nav className="scrollbar-thin flex items-center gap-1 overflow-x-auto">
            {nav.map(({ to, label, icon: Icon, end }) => (
              <NavLink
                key={to}
                to={to}
                end={end}
                className={({ isActive }) => clsx(
                  'flex items-center gap-2 rounded-xl px-3 py-2 text-sm font-semibold whitespace-nowrap transition',
                  isActive ? 'bg-ice-2 text-sky-deep' : 'text-ink-2 hover:bg-ice hover:text-navy',
                )}
              >
                <Icon className="h-4 w-4" />
                <span className="hidden md:inline">{label}</span>
              </NavLink>
            ))}
          </nav>
          <div className="ml-auto flex items-center gap-3">
            <span className="hidden items-center gap-1.5 text-xs font-medium text-muted lg:flex" title={connected ? 'Live feed connected' : 'Reconnecting…'}>
              <span className={clsx('h-2 w-2 rounded-full', connected ? 'pulse-dot bg-gain' : 'bg-slate-300')} />
              {connected ? 'Live' : 'Offline'}
            </span>
            {user && (
              <>
                <div className="hidden text-right sm:block">
                  <p className="text-[11px] font-semibold uppercase tracking-wide text-muted">Net worth</p>
                  <p className="num text-sm font-bold">
                    {me ? money(me.net_worth) : '—'}
                    {me && <span className={clsx('ml-1.5 text-xs', me.return_pct >= 0 ? 'text-gain' : 'text-loss-strong')}>{pct(me.return_pct)}</span>}
                  </p>
                </div>
                <div className="flex items-center gap-2 rounded-xl bg-ice px-3 py-1.5 ring-1 ring-ice-2">
                  <Wallet className="h-4 w-4 text-sky-deep" />
                  <span className="num text-sm font-semibold">{money(user.cash_balance)}</span>
                </div>
                <div className="flex items-center gap-2">
                  <div className="grid h-9 w-9 place-items-center rounded-full bg-navy text-sm font-bold text-white" title={user.username}>
                    {user.username[0]?.toUpperCase()}
                  </div>
                  <button
                    className="btn-ghost px-2"
                    onClick={() => { logout(); navigate('/login') }}
                    title="Log out"
                    aria-label="Log out"
                  >
                    <LogOut className="h-4 w-4" />
                  </button>
                </div>
              </>
            )}
          </div>
        </div>
        <TickerTape />
      </header>
      <main className="mx-auto w-full max-w-7xl flex-1 px-4 py-6 sm:px-6 sm:py-8">
        <Outlet />
      </main>
      <footer className="border-t border-line bg-white/60 py-5 text-center text-xs text-muted">
        Stocca is a paper-trading game. All money and shares are virtual and have no cash value.
      </footer>
    </div>
  )
}
