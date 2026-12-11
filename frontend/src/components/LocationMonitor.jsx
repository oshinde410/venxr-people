import { useEffect, useRef } from 'react'
import { API_BASE_URL, api } from '../api/client'
import { useAuth } from '../auth/AuthContext'
import { useGeolocation } from '../hooks/useGeolocation'
import { useOnline } from '../hooks/useApi'
import { isNativeAndroid, OfficeWifi } from '../native/officeWifi'
import { useToast } from './Toast'

const POLL_MS = 60_000
export const PRESENCE_EVENT = 'venxr:presence'

/**
 * The PWA samples only while visible. Android delegates consented office sessions to a native
 * foreground service, which sends scoped Wi-Fi samples until check-out or consent withdrawal.
 */
export default function LocationMonitor() {
  const { user } = useAuth()
  const online = useOnline()
  const geo = useGeolocation()
  const toast = useToast()
  const busy = useRef(false)
  const lastErrorAt = useRef(0)
  const lastPresence = useRef(null)
  const nativeSession = useRef(null)
  const nativeTokenExpiresAt = useRef(0)
  const nativeFailedSession = useRef(null)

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

        if (isNativeAndroid()) {
          const shouldMonitor = monitor.active && monitor.mode === 'OFFICE'
            && monitor.presence_active && monitor.session_id
          if (shouldMonitor) {
            const sessionId = monitor.session_id
            if (nativeSession.current !== sessionId) {
              nativeSession.current = null
              nativeTokenExpiresAt.current = 0
              nativeFailedSession.current = null
            }
            if (nativeFailedSession.current !== sessionId) {
              try {
                const service = await OfficeWifi.getMonitorStatus()
                const tokenNeedsRefresh = nativeTokenExpiresAt.current < Date.now() + 60 * 60_000
                if (!service.running || service.sessionId !== sessionId
                    || service.intervalMinutes !== monitor.presence_interval_minutes || tokenNeedsRefresh) {
                  const { data: token } = await api.post('/attendance/location-monitor/background-token')
                  await OfficeWifi.startMonitoring({
                    apiBaseUrl: API_BASE_URL,
                    monitorToken: token.access_token,
                    sessionId,
                    intervalMinutes: monitor.presence_interval_minutes,
                  })
                  nativeSession.current = sessionId
                  nativeTokenExpiresAt.current = Date.parse(token.expires_at)
                }
              } catch (error) {
                nativeFailedSession.current = sessionId
                toast('Background Wi-Fi monitoring could not start. GPS checks will run only while the app is open.')
                console.warn('Native office Wi-Fi monitoring could not start.', {
                  status: error.response?.status || null,
                  code: error.code || null,
                })
              }
            }
            if (nativeSession.current === sessionId) {
              schedule()
              return
            }
          }
          try {
            const service = await OfficeWifi.getMonitorStatus()
            if (service.running) await OfficeWifi.stopMonitoring()
          } catch (error) {
            console.warn('Could not stop native Wi-Fi monitoring after the office session ended.', error)
          }
          nativeSession.current = null
          nativeTokenExpiresAt.current = 0
          nativeFailedSession.current = null
        }

        if (!monitor.active || !monitor.next_check_at) {
          lastPresence.current = null
          schedule()
          return
        }

        const serverOffset = Date.parse(monitor.server_time) - Date.now()
        const serverNow = Date.now() + serverOffset
        const scheduledDueIn = Date.parse(monitor.next_check_at) - serverNow
        const presenceDueIn = monitor.presence_active && monitor.presence_next_at
          ? Date.parse(monitor.presence_next_at) - serverNow
          : Infinity
        if (scheduledDueIn > 0 && presenceDueIn > 0) {
          schedule(Math.min(scheduledDueIn, presenceDueIn))
          return
        }
        const scheduledDue = scheduledDueIn <= 0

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

        if (scheduledDue) {
          // The scheduled check also records a presence sample on the server.
          const { data: result } = await api.post('/attendance/location-monitor/check', body)
          if (result.hr_notified) {
            toast('HR was notified after three consecutive scheduled checks found you outside the office.')
          }
          if (monitor.presence_active) notifyPresence(result.result)
        } else {
          const { data: result } = await api.post('/attendance/location-monitor/presence', body)
          notifyPresence(result.result, result.presence)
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

    const notifyPresence = (result, presence = null) => {
      const previous = lastPresence.current
      if (result === 'OUTSIDE' && previous !== 'OUTSIDE') {
        toast('You appear to be outside the office. Time outside is being recorded until you are back.')
      } else if (result === 'INSIDE' && previous === 'OUTSIDE') {
        toast('Welcome back. You are inside the office again.')
      }
      if (result !== 'UNKNOWN') lastPresence.current = result
      window.dispatchEvent(new CustomEvent(PRESENCE_EVENT, { detail: { result, presence } }))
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
  }, [geo.locate, geo.reset, online, toast, user?.id, user?.location_monitoring_consent_at,
    user?.presence_tracking_consent])

  return null
}
