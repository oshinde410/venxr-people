import { useEffect } from 'react'
import { api } from '../api/client'
import { useAuth } from '../auth/AuthContext'
import { useGeolocation } from '../hooks/useGeolocation'
import { useOnline } from '../hooks/useApi'
import { useToast } from './Toast'

const SAMPLE_INTERVAL_MS = 60_000

/** Automatic GPS attendance runs only for opted-in users while the app is visible. */
export default function AutoAttendanceMonitor() {
  const { user } = useAuth()
  const online = useOnline()
  const geo = useGeolocation()
  const toast = useToast()
  const enabled = Boolean(user?.auto_attendance_consent_at && user?.location_consent_at)

  useEffect(() => {
    if (!enabled || !online) return undefined

    let stopped = false
    let busy = false
    let timer = null
    let lastWarningAt = 0

    const schedule = () => {
      if (stopped || document.visibilityState !== 'visible') return
      clearTimeout(timer)
      timer = setTimeout(sample, SAMPLE_INTERVAL_MS)
    }

    const sample = async () => {
      timer = null
      if (stopped || busy || document.visibilityState !== 'visible') return
      busy = true
      try {
        let body
        try {
          const position = await geo.locate()
          if (stopped || document.visibilityState !== 'visible') return
          body = { position, location_status: 'CAPTURED' }
        } catch (error) {
          if (stopped || document.visibilityState !== 'visible') return
          body = {
            position: null,
            location_status: error.code === 'DENIED' ? 'DENIED' : 'UNAVAILABLE',
          }
        }

        const { data } = await api.post('/attendance/auto-attendance/sample', body)
        if (data.action === 'CHECKED_IN' || data.action === 'CHECKED_OUT') {
          window.dispatchEvent(new Event('venxr:attendance-change'))
          toast(data.action === 'CHECKED_IN'
            ? 'Automatically checked in inside the office boundary.'
            : 'Automatically checked out after remaining outside the boundary.')
        }
      } catch (error) {
        if (error.response?.status !== 401 && error.response?.status !== 403
            && Date.now() - lastWarningAt > 10 * 60_000) {
          lastWarningAt = Date.now()
          console.warn('Automatic attendance location sample failed; it will retry while the app is open.', {
            status: error.response?.status || null,
            code: error.code || null,
          })
        }
      } finally {
        geo.reset()
        busy = false
        schedule()
      }
    }

    const onVisibilityChange = () => {
      if (document.visibilityState === 'visible') sample()
      else {
        clearTimeout(timer)
        geo.reset()
      }
    }

    sample()
    document.addEventListener('visibilitychange', onVisibilityChange)
    return () => {
      stopped = true
      clearTimeout(timer)
      document.removeEventListener('visibilitychange', onVisibilityChange)
      geo.reset()
    }
  }, [enabled, geo.locate, geo.reset, online, toast, user?.id])

  return null
}
