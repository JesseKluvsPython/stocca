import { CheckCircle2, Info, TrendingDown, TrendingUp, X, XCircle } from 'lucide-react'
import { createContext, useCallback, useContext, useMemo, useState, type ReactNode } from 'react'

type Kind = 'success' | 'error' | 'info' | 'gain' | 'loss'
interface Toast { id: number; kind: Kind; title: string; body?: string }

const ToastContext = createContext<{ push: (kind: Kind, title: string, body?: string) => void } | null>(null)

const ICON = { success: CheckCircle2, error: XCircle, info: Info, gain: TrendingUp, loss: TrendingDown }
const TONE = {
  success: 'text-gain', error: 'text-loss-strong', info: 'text-sky-deep', gain: 'text-gain', loss: 'text-loss-strong',
}

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<Toast[]>([])
  const dismiss = useCallback((id: number) => setToasts((t) => t.filter((x) => x.id !== id)), [])
  const push = useCallback((kind: Kind, title: string, body?: string) => {
    const id = Date.now() + Math.random()
    setToasts((t) => [...t.slice(-3), { id, kind, title, body }])
    setTimeout(() => dismiss(id), 5000)
  }, [dismiss])
  const value = useMemo(() => ({ push }), [push])

  return (
    <ToastContext.Provider value={value}>
      {children}
      <div className="fixed bottom-5 right-5 z-50 flex w-[22rem] flex-col gap-2" role="status" aria-live="polite">
        {toasts.map((t) => {
          const Icon = ICON[t.kind]
          return (
            <div key={t.id} className="toast-in card flex items-start gap-3 p-4">
              <Icon className={`mt-0.5 h-5 w-5 shrink-0 ${TONE[t.kind]}`} />
              <div className="min-w-0 flex-1">
                <p className="text-sm font-semibold">{t.title}</p>
                {t.body && <p className="mt-0.5 text-sm text-muted">{t.body}</p>}
              </div>
              <button onClick={() => dismiss(t.id)} className="text-slate-400 hover:text-navy" aria-label="Dismiss"><X className="h-4 w-4" /></button>
            </div>
          )
        })}
      </div>
    </ToastContext.Provider>
  )
}

export function useToast() {
  const ctx = useContext(ToastContext)
  if (!ctx) throw new Error('useToast must be used inside ToastProvider')
  return ctx.push
}
