import { Navigate, Route, Routes, useLocation } from 'react-router-dom'
import { lazy, Suspense, type ReactNode } from 'react'
import { Layout } from './components/Layout'
import { Spinner } from './components/ui'
import { useAuth } from './context/AuthContext'
import { AuthPage } from './pages/AuthPage'
import { MarketPage } from './pages/MarketPage'

// Pages other than the market load on demand, which keeps the first download small.
const AdminPage = lazy(() => import('./pages/AdminPage').then((m) => ({ default: m.AdminPage })))
const LeaderboardPage = lazy(() => import('./pages/LeaderboardPage').then((m) => ({ default: m.LeaderboardPage })))
const PlayerPage = lazy(() => import('./pages/PlayerPage').then((m) => ({ default: m.PlayerPage })))
const PortfolioPage = lazy(() => import('./pages/PortfolioPage').then((m) => ({ default: m.PortfolioPage })))
const TradesPage = lazy(() => import('./pages/TradesPage').then((m) => ({ default: m.TradesPage })))

const pageFallback = <div className="grid h-64 place-items-center"><Spinner className="h-8 w-8" /></div>

function RequireAuth({ children, admin = false }: { children: ReactNode; admin?: boolean }) {
  const { user, loading } = useAuth()
  const location = useLocation()
  if (loading) return <div className="grid h-full place-items-center"><Spinner className="h-8 w-8" /></div>
  if (!user) return <Navigate to="/login" replace state={{ from: location.pathname }} />
  if (admin && !user.is_admin) return <Navigate to="/" replace />
  return <>{children}</>
}

export default function App() {
  return (
    <Suspense fallback={pageFallback}>
    <Routes>
      <Route path="/login" element={<AuthPage mode="login" />} />
      <Route path="/signup" element={<AuthPage mode="signup" />} />
      <Route element={<RequireAuth><Layout /></RequireAuth>}>
        <Route index element={<MarketPage />} />
        <Route path="players/:id" element={<PlayerPage />} />
        <Route path="portfolio" element={<PortfolioPage />} />
        <Route path="trades" element={<TradesPage />} />
        <Route path="leaderboard" element={<LeaderboardPage />} />
        <Route path="admin" element={<RequireAuth admin><AdminPage /></RequireAuth>} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
    </Suspense>
  )
}
