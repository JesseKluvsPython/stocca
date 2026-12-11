import { ArrowRight, LineChart, ShieldCheck, Trophy, Zap } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { Link, Navigate, useLocation, useNavigate } from 'react-router-dom'
import { Logo } from '../components/Logo'
import { Spinner } from '../components/ui'
import { useAuth } from '../context/AuthContext'

const FEATURES = [
  { icon: LineChart, title: 'Prices that react to real football', body: 'Goals, assists, ratings and clean sheets move share prices after every match.' },
  { icon: Zap, title: 'Live order flow', body: 'Every buy and sell nudges the price. Watch it tick in real time.' },
  { icon: Trophy, title: 'Climb the leaderboard', body: 'Start with $10,000 in virtual cash and out-trade everyone else.' },
]

export function AuthPage({ mode }: { mode: 'login' | 'signup' }) {
  const { user, login, signup } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const [username, setUsername] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const from = (location.state as { from?: string } | null)?.from ?? '/'

  if (user) return <Navigate to={from} replace />

  async function submit(e: FormEvent) {
    e.preventDefault()
    setError(null)
    setBusy(true)
    try {
      if (mode === 'login') await login(username, password)
      else await signup(username, email, password)
      navigate(from, { replace: true })
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Something went wrong')
    } finally {
      setBusy(false)
    }
  }

  async function tryDemo() {
    setBusy(true)
    setError(null)
    try { await login('demo', 'stocca123'); navigate('/', { replace: true }) } catch (err) {
      setError(err instanceof Error ? err.message : 'Demo login failed. Did you run the seed script?')
    } finally { setBusy(false) }
  }

  return (
    <div className="grid min-h-full lg:grid-cols-[1.1fr_1fr]">
      <aside className="relative hidden overflow-hidden bg-gradient-to-br from-sky-strong via-sky-deep to-[#075985] p-12 text-white lg:flex lg:flex-col">
        <Logo light />
        <div className="my-auto max-w-lg">
          <p className="text-sm font-semibold uppercase tracking-[0.2em] text-sky-100">The football stock market</p>
          <h1 className="mt-4 text-5xl font-extrabold leading-[1.05] tracking-tight">Trade the players.<br />Not the odds.</h1>
          <p className="mt-5 text-lg text-sky-100">Buy and sell virtual shares in 60 of the world's best footballers. Prices move with every match and every trade.</p>
          <ul className="mt-10 space-y-5">
            {FEATURES.map(({ icon: Icon, title, body }) => (
              <li key={title} className="flex gap-4">
                <span className="grid h-10 w-10 shrink-0 place-items-center rounded-xl bg-white/15 ring-1 ring-white/20"><Icon className="h-5 w-5" /></span>
                <span><span className="block font-semibold">{title}</span><span className="text-sm text-sky-100">{body}</span></span>
              </li>
            ))}
          </ul>
        </div>
        <svg className="pointer-events-none absolute -right-10 bottom-0 w-[110%] opacity-25" viewBox="0 0 600 160" aria-hidden>
          <path d="M0 140 L60 120 L110 128 L160 96 L220 104 L270 70 L330 82 L390 44 L450 58 L520 20 L600 30" fill="none" stroke="#fff" strokeWidth="4" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
        <p className="flex items-center gap-2 text-xs text-sky-100"><ShieldCheck className="h-4 w-4" /> Virtual money only. Nothing here has real cash value.</p>
      </aside>

      <section className="flex items-center justify-center px-6 py-12">
        <div className="w-full max-w-sm">
          <div className="mb-8 lg:hidden"><Logo /></div>
          <h2 className="text-2xl font-bold tracking-tight">{mode === 'login' ? 'Welcome back' : 'Create your account'}</h2>
          <p className="mt-1 text-sm text-muted">
            {mode === 'login' ? 'Log in to your trading terminal.' : 'You get $10,000 in virtual cash to start trading.'}
          </p>

          <form onSubmit={submit} className="mt-8 space-y-4">
            <div>
              <label className="label" htmlFor="username">{mode === 'login' ? 'Username or email' : 'Username'}</label>
              <input id="username" className="input mt-1.5" value={username} onChange={(e) => setUsername(e.target.value)} autoComplete="username" required minLength={3} />
            </div>
            {mode === 'signup' && (
              <div>
                <label className="label" htmlFor="email">Email</label>
                <input id="email" type="email" className="input mt-1.5" value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="email" required />
              </div>
            )}
            <div>
              <label className="label" htmlFor="password">Password</label>
              <input id="password" type="password" className="input mt-1.5" value={password} onChange={(e) => setPassword(e.target.value)}
                autoComplete={mode === 'login' ? 'current-password' : 'new-password'} required minLength={mode === 'signup' ? 8 : 1} />
              {mode === 'signup' && <p className="mt-1 text-xs text-muted">At least 8 characters.</p>}
            </div>
            {error && <p className="rounded-xl bg-loss-soft px-3 py-2 text-sm text-loss-strong" role="alert">{error}</p>}
            <button className="btn-primary w-full py-2.5" disabled={busy}>
              {busy ? <Spinner className="h-4 w-4 text-white" /> : <>{mode === 'login' ? 'Log in' : 'Create account'} <ArrowRight className="h-4 w-4" /></>}
            </button>
          </form>

          {mode === 'login' && (
            <>
              <div className="my-6 flex items-center gap-3 text-xs text-muted"><div className="h-px flex-1 bg-line" />or<div className="h-px flex-1 bg-line" /></div>
              <button className="btn-outline w-full py-2.5" onClick={tryDemo} disabled={busy}>Explore with the demo account</button>
            </>
          )}

          <p className="mt-8 text-center text-sm text-muted">
            {mode === 'login' ? <>New to Stocca? <Link className="font-semibold text-sky-deep hover:underline" to="/signup">Create an account</Link></>
              : <>Already trading? <Link className="font-semibold text-sky-deep hover:underline" to="/login">Log in</Link></>}
          </p>
        </div>
      </section>
    </div>
  )
}
