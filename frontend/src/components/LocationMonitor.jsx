import { useEffect, useRef } from 'react'
import { api } from '../api/client'
import { useAuth } from '../auth/AuthContext'
import { useGeolocation } from '../hooks/useGeolocation'
import { useOnline } from '../hooks/useApi'
import { useToast } from './Toast'

const POLL_MS = 60_000

/** Samples office location only while the signed-in PWA is visible and consent is active. */
export default function LocationMonitor() {
  const { user } = useAuth()
  const online = useOnline()
  const geo = useGeolocation()
  const toast = useToast()
  const busy = useRef(false)
  const lastErrorAt = useRef(0)

  useEffect(() => {
    let stopped = false
    let timer = null

    const schedule = (delay = POLL_MS) => {
      if (stopped || document.visibilityState !== 'visible') return
      clearTimeout(timer)
      timer = setTimeout(run, Math.max(1000, Math.min(delay, POLL_MS)))
    }

    const run = async () => {
      timer = null
      if (stopped || !online || document.visibilityState !== 'visible') return
      if (busy.current) {
        schedule()
        return
      }
      busy.current = true
      try {
        const { data: monitor } = await api.get('/attendance/location-monitor/status')
        if (stopped || document.visibilityState !== 'visible') return
        if (!monitor.active || !monitor.next_check_at) {
          schedule()
          return
        }

        const serverOffset = Date.parse(monitor.server_time) - Date.now()
        const dueIn = Date.parse(monitor.next_check_at) - (Date.now() + serverOffset)
        if (dueIn > 0) {
          schedule(dueIn)
          return
        }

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
          console.warn('Scheduled location check could not get a GPS fix.', error.code || 'UNKNOWN')
        } finally {
          geo.reset()
        }

        const { data: result } = await api.post('/attendance/location-monitor/check', body)
        if (result.hr_notified) {
          toast('HR was notified after three consecutive scheduled checks found you outside the office geofence.')
        }
        schedule()
      } catch (error) {
        if (error.response?.status !== 409 && error.response?.status !== 429
            && Date.now() - lastErrorAt.current > 10 * 60_000) {
          lastErrorAt.current = Date.now()
          console.warn('Scheduled location check could not be completed; it will retry while the app is open.', {
            status: error.response?.status || null,
            code: error.code || null,
          })
        }
        schedule()
      } finally {
        busy.current = false
        if (!stopped && document.visibilityState === 'visible' && !timer) schedule()
      }
    }

    const onVisibilityChange = () => {
      if (document.visibilityState === 'visible') run()
      else {
        clearTimeout(timer)
        geo.reset()
      }
    }

    if (user?.id && online && document.visibilityState === 'visible') run()
    document.addEventListener('visibilitychange', onVisibilityChange)
    return () => {
      stopped = true
      clearTimeout(timer)
      document.removeEventListener('visibilitychange', onVisibilityChange)
      geo.reset()
    }
  }, [geo.locate, geo.reset, online, toast, user?.id, user?.location_monitoring_consent_at])

  return null
}
