import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'
import { api, tokenStore } from '../lib/api'
import type { User } from '../lib/types'

interface AuthState {
  user: User | null
  loading: boolean
  login: (username: string, password: string) => Promise<void>
  signup: (username: string, email: string, password: string) => Promise<void>
  logout: () => void
  refresh: () => Promise<void>
  setCash: (cash: number) => void
}

const AuthContext = createContext<AuthState | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null)
  const [loading, setLoading] = useState(true)

  const refresh = useCallback(async () => {
    if (!tokenStore.get()) { setUser(null); return }
    try { setUser(await api.get<User>('/api/auth/me')) } catch { setUser(null) }
  }, [])

  // Session persistence: a stored token is validated against /me on page load.
  useEffect(() => { refresh().finally(() => setLoading(false)) }, [refresh])
  useEffect(() => {
    const onLogout = () => setUser(null)
    window.addEventListener('stocca:logout', onLogout)
    return () => window.removeEventListener('stocca:logout', onLogout)
  }, [])

  const login = useCallback(async (username: string, password: string) => {
    const res = await api.post<{ access_token: string; user: User }>('/api/auth/login', { username, password })
    tokenStore.set(res.access_token)
    setUser(res.user)
  }, [])

  const signup = useCallback(async (username: string, email: string, password: string) => {
    const res = await api.post<{ access_token: string; user: User }>('/api/auth/signup', { username, email, password })
    tokenStore.set(res.access_token)
    setUser(res.user)
  }, [])

  const logout = useCallback(() => { tokenStore.clear(); setUser(null) }, [])
  const setCash = useCallback((cash: number) => setUser((u) => (u ? { ...u, cash_balance: cash } : u)), [])

  const value = useMemo(() => ({ user, loading, login, signup, logout, refresh, setCash }), [user, loading, login, signup, logout, refresh, setCash])
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used inside AuthProvider')
  return ctx
}
