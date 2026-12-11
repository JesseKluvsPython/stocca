import { useCallback, useEffect, useRef, useState, type DependencyList } from 'react'

/** Run an async loader on mount and whenever `deps` change. Ignores stale responses. */
export function useFetch<T>(loader: () => Promise<T>, deps: DependencyList) {
  const [data, setData] = useState<T | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)
  const seq = useRef(0)

  // eslint-disable-next-line react-hooks/exhaustive-deps
  const run = useCallback(loader, deps)

  const reload = useCallback(async (silent = false) => {
    const id = ++seq.current
    if (!silent) setLoading(true)
    try {
      const result = await run()
      if (id === seq.current) { setData(result); setError(null) }
    } catch (e) {
      if (id === seq.current) setError(e instanceof Error ? e.message : String(e))
    } finally {
      if (id === seq.current) setLoading(false)
    }
  }, [run])

  useEffect(() => { reload() }, [reload])
  return { data, error, loading, reload, setData }
}
