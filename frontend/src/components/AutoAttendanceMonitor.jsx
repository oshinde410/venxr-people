import { useEffect, useRef, useState } from 'react'
import { api } from '../api/client'
import { useAuth } from '../auth/AuthContext'
import { useGeolocation } from '../hooks/useGeolocation'
import { useOnline } from '../hooks/useApi'
import { Alert } from './ui'
import { useToast } from './Toast'

const SAMPLE_INTERVAL_MS = 60_000

function formatCountdown(seconds) {
  const minutes = Math.floor(seconds / 60)
  const remainingSeconds = seconds % 60
  return `${String(minutes).padStart(2, '0')}:${String(remainingSeconds).padStart(2, '0')}`
}

/** Automatic GPS attendance runs only for opted-in users while the app is visible. */
export default function AutoAttendanceMonitor() {
  const { user } = useAuth()
  const online = useOnline()
  const geo = useGeolocation()
  const toast = useToast()
  const enabled = Boolean(user?.auto_attendance_consent_at && user?.location_consent_at)
  const [checkoutSeconds, setCheckoutSeconds] = useState(null)
  const checkoutDeadline = useRef(null)
  const countdownActive = checkoutSeconds !== null

  useEffect(() => {
    if (!countdownActive) return undefined
    const interval = setInterval(() => {
      if (document.visibilityState !== 'visible') return
      const remaining = Math.max(0, Math.ceil((checkoutDeadline.current - Date.now()) / 1000))
      setCheckoutSeconds(remaining)
      if (remaining === 0) clearInterval(interval)
    }, 1000)
    return () => clearInterval(interval)
  }, [countdownActive])

  useEffect(() => {
    if (!enabled || !online) {
      checkoutDeadline.current = null
      setCheckoutSeconds(null)
      return undefined
    }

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
        if (typeof data.checkout_in_seconds === 'number') {
          checkoutDeadline.current = Date.now() + data.checkout_in_seconds * 1000
          setCheckoutSeconds(data.checkout_in_seconds)
        } else {
          checkoutDeadline.current = null
          setCheckoutSeconds(null)
        }
        if (data.action === 'CHECKED_IN' || data.action === 'CHECKED_OUT') {
          window.dispatchEvent(new Event('venxr:attendance-change'))
          toast(data.action === 'CHECKED_IN'
            ? 'Automatically checked in inside the office boundary.'
            : 'Automatically checked out after remaining outside the boundary.')
        }
      } catch (error) {
        checkoutDeadline.current = null
        setCheckoutSeconds(null)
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

  if (!enabled || checkoutSeconds === null) return null
  return (
    <div style={{ marginBottom: 16 }}>
      <Alert tone="warning">
        <strong>Outside the office boundary.</strong>{' '}
        {checkoutSeconds > 0
          ? <>Automatic check-out in <strong aria-label={`${checkoutSeconds} seconds`}>{formatCountdown(checkoutSeconds)}</strong>.</>
          : 'Confirming automatic check-out…'}
      </Alert>
    </div>
  )
}
