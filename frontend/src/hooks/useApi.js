import { useCallback, useEffect, useRef, useState } from 'react'
import { api, errorMessage } from '../api/client'

/** Fetch `url` on mount (and when deps change). Returns { data, error, loading, reload, setData }. */
export function useApi(url, { params, enabled = true, initial = null } = {}) {
  const [data, setData] = useState(initial)
  const [error, setError] = useState(null)
  const [loading, setLoading] = useState(enabled)
  const paramsKey = JSON.stringify(params || {})
  const requestId = useRef(0)

  const reload = useCallback(async () => {
    if (!enabled || !url) return
    const id = ++requestId.current
    setLoading(true)
    try {
      const res = await api.get(url, { params: JSON.parse(paramsKey) })
      if (id === requestId.current) { setData(res.data); setError(null) }
    } catch (e) {
      if (id === requestId.current) setError(errorMessage(e))
    } finally {
      if (id === requestId.current) setLoading(false)
    }
  }, [url, paramsKey, enabled])

  useEffect(() => { reload() }, [reload])
  return { data, error, loading, reload, setData }
}

/** Re-render every `ms` milliseconds (for live counters). */
export function useNow(ms = 1000) {
  const [now, setNow] = useState(() => Date.now())
  useEffect(() => {
    const id = setInterval(() => setNow(Date.now()), ms)
    return () => clearInterval(id)
  }, [ms])
  return now
}

export function useOnline() {
  const [online, setOnline] = useState(typeof navigator === 'undefined' ? true : navigator.onLine)
  useEffect(() => {
    const on = () => setOnline(true)
    const off = () => setOnline(false)
    window.addEventListener('online', on)
    window.addEventListener('offline', off)
    return () => { window.removeEventListener('online', on); window.removeEventListener('offline', off) }
  }, [])
  return online
}
