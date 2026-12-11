import { useCallback, useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { Building2, Laptop, Loader2, LocateFixed, MapPin, ShieldCheck } from 'lucide-react'
import { api, errorCode, errorMessage } from '../api/client'
import { useAuth } from '../auth/AuthContext'
import { explainGeoError, useGeolocation } from '../hooks/useGeolocation'
import { useApi, useNow, useOnline } from '../hooks/useApi'
import { formatTime, formatWorkDuration } from '../utils/format'
import { Alert, Button, Modal } from './ui'
import MapPreview from './MapPreview'
import { useToast } from './Toast'

const NO_GEOFENCES = []
const NO_LOCATIONS = []

/**
 * The daily check-in / check-out card. Success is only shown after the server confirms;
 * the live counter is derived from the server's check-in timestamp, so it survives refreshes.
 */
export default function AttendanceCard({ onChange, compact = false }) {
  const { user, setUser } = useAuth()
  const toast = useToast()
  const online = useOnline()
  const geo = useGeolocation()
  const [today, setToday] = useState(null)
  const [loadError, setLoadError] = useState(null)
  const [busy, setBusy] = useState(null)          // 'in' | 'out' | null
  const [problem, setProblem] = useState(null)    // { message, retry }
  const [consentOpen, setConsentOpen] = useState(false)
  const [monitoringConsentOpen, setMonitoringConsentOpen] = useState(false)
  const [monitoringDismissedFor, setMonitoringDismissedFor] = useState(null)
  const [confirmIn, setConfirmIn] = useState(false)
  const [confirmOut, setConfirmOut] = useState(false)
  const offsetRef = useRef(0)                     // server clock - device clock (ms)
  const pendingAction = useRef(null)
  const now = useNow(1000)
  const officeGeofences = useApi('/offices/geofences')

  // Keep the latest callback in a ref so an inline `onChange` prop doesn't re-trigger loading.
  const onChangeRef = useRef(onChange)
  onChangeRef.current = onChange

  const apply = useCallback((data) => {
    offsetRef.current = Date.parse(data.server_time) - Date.now()
    setToday(data)
    onChangeRef.current?.(data)
  }, [])

  const load = useCallback(async () => {
    try {
      const { data } = await api.get('/attendance/me/today')
      apply(data)
      setLoadError(null)
    } catch (e) {
      setLoadError(errorMessage(e))
    }
  }, [apply])

  useEffect(() => {
    load()
    // Re-sync when the app comes back to the foreground (phones pause timers in the background).
    const onVisible = () => document.visibilityState === 'visible' && load()
    const onAutoAttendanceChange = () => load()
    document.addEventListener('visibilitychange', onVisible)
    window.addEventListener('venxr:attendance-change', onAutoAttendanceChange)
    return () => {
      document.removeEventListener('visibilitychange', onVisible)
      window.removeEventListener('venxr:attendance-change', onAutoAttendanceChange)
    }
  }, [load])

  const active = today?.active_session
  const hasMonitoringConsent = Boolean(user?.location_monitoring_consent_at)
  const hasConsent = Boolean(user?.location_consent_at || today?.location_consent_given)
  const hadMonitoringConsent = useRef(hasMonitoringConsent)

  useEffect(() => {
    if (hasMonitoringConsent) hadMonitoringConsent.current = true
    else if (hadMonitoringConsent.current && active?.id) setMonitoringDismissedFor(active.id)
  }, [active?.id, hasMonitoringConsent])

  useEffect(() => {
    if (active?.mode === 'OFFICE' && hasConsent && !hasMonitoringConsent
        && monitoringDismissedFor !== active.id) {
      setMonitoringConsentOpen(true)
    } else {
      setMonitoringConsentOpen(false)
    }
  }, [active?.id, active?.mode, hasConsent, hasMonitoringConsent, monitoringDismissedFor])

  const liveMinutes = today
    ? today.completed_minutes + (active ? Math.floor((now + offsetRef.current - Date.parse(active.check_in_at)) / 60000) : 0)
    : 0

  const doCheckIn = async ({ useGps }) => {
    setProblem(null)
    if (!online) return setProblem({ message: 'You are offline. Connect to the internet to check in.' })
    setBusy('in')
    let position = null
    try {
      if (useGps) {
        try {
          position = await geo.locate()
        } catch (e) {
          setProblem({ message: explainGeoError(e.code), retry: () => doCheckIn({ useGps }) })
          return
        }
      }
      const { data } = await api.post('/attendance/check-in', { position, location_consent: true })
      apply(data)
      const mode = data.active_session?.mode === 'WFH' ? 'working from home' : `at ${data.active_session?.office_name}`
      toast(`Checked in ${mode} at ${formatTime(data.active_session?.check_in_at)}`)
    } catch (e) {
      const code = errorCode(e)
      const retryable = ['LOW_ACCURACY', 'OUTSIDE_GEOFENCE', 'LOCATION_REQUIRED'].includes(code) || !e.response
      setProblem({ message: errorMessage(e), retry: retryable ? () => doCheckIn({ useGps: true }) : null })
      if (code === 'ALREADY_CHECKED_IN') load()
    } finally {
      setBusy(null)
      geo.reset()
    }
  }

  const startCheckIn = (opts) => {
    pendingAction.current = opts
    if (!hasConsent) {
      setConsentOpen(true)
      return
    }
    setConfirmIn(true)
  }

  const confirmCheckIn = () => {
    setConfirmIn(false)
    doCheckIn(pendingAction.current || { useGps: true })
  }

  const giveConsent = async () => {
    try {
      const { data } = await api.post('/auth/location-consent')
      setUser(data)
      setConsentOpen(false)
      doCheckIn(pendingAction.current || { useGps: true })
    } catch (e) {
      toast(errorMessage(e), 'error')
    }
  }

  const giveMonitoringConsent = async () => {
    try {
      const { data } = await api.post('/auth/location-monitoring-consent')
      setUser(data)
      setMonitoringConsentOpen(false)
      toast('Scheduled office location checks enabled')
    } catch (e) {
      toast(errorMessage(e), 'error')
    }
  }

  const declineMonitoringConsent = () => {
    setMonitoringDismissedFor(active?.id || null)
    setMonitoringConsentOpen(false)
  }

  const doCheckOut = async () => {
    setConfirmOut(false)
    setProblem(null)
    if (!online) return setProblem({ message: 'You are offline. Connect to the internet to check out.' })
    setBusy('out')
    let position = null
    let locationStatus = 'UNAVAILABLE'
    // Location at check-out is recorded if available, but never blocks checking out.
    if (active?.mode === 'OFFICE') {
      try { position = await geo.locate() } catch (e) { locationStatus = e.code === 'DENIED' ? 'DENIED' : 'UNAVAILABLE' }
    }
    try {
      const { data } = await api.post('/attendance/check-out', { position, location_status: locationStatus })
      apply(data)
      toast(`Checked out. ${formatWorkDuration(data.total_minutes)} today.`)
    } catch (e) {
      setProblem({ message: errorMessage(e), retry: e.response ? null : doCheckOut })
      if (errorCode(e)) load()
    } finally {
      setBusy(null)
      geo.reset()
    }
  }

  if (loadError && !today) {
    return <Alert tone="danger" action={<Button size="sm" variant="secondary" onClick={load}>Retry</Button>}>{loadError}</Alert>
  }

  const onLeaveFullDay = today?.leave && !/half/.test(today.leave)
  const geofences = officeGeofences.data || NO_GEOFENCES
  const locationPoints = today?.location_points || NO_LOCATIONS
  const mapStatus = officeGeofences.loading
    ? <p className="tiny muted" role="status">Loading office map…</p>
    : officeGeofences.error
      ? <Alert tone="danger" action={<Button size="sm" variant="secondary" onClick={officeGeofences.reload}>Retry map</Button>}>
          Could not load office locations. Attendance is still checked against the server geofence.
        </Alert>
      : officeGeofences.data && !officeGeofences.data.length
        ? <Alert tone="warning">No active office geofences are configured.</Alert>
        : null

  return (
    <section className="punch-card" aria-label="Attendance">
      <div className="row-between">
        <span className={`status-pill ${active ? 'live' : ''}`}>
          {!today ? 'Loading…' : active ? (active.mode === 'WFH' ? 'Working from home' : `In office · ${active.office_name}`)
            : today.status === 'CHECKED_OUT' ? 'Checked out' : 'Not checked in'}
        </span>
        {today?.wfh_approved && !active && <span className="status-pill"><Laptop size={14} /> WFH approved today</span>}
      </div>

      <div className="attendance-map">
        <MapPreview offices={geofences} locations={locationPoints} height={compact ? 180 : 230} />
        <div className="map-legend" aria-label="Map legend">
          <span><i className="map-legend-geofence" /> Office geofence</span>
          <span><i className="map-legend-office" /> Office</span>
          {locationPoints.some((point) => point.action === 'CHECK_IN') &&
            <span><i className="map-legend-check-in" /> Your check-in</span>}
          {locationPoints.some((point) => point.action === 'CHECK_OUT') &&
            <span><i className="map-legend-check-out" /> Your check-out</span>}
        </div>
        <p className="tiny muted">OpenStreetMap tile requests reveal the approximate map area.</p>
        {mapStatus}
      </div>

      <div style={{ marginTop: 16 }}>
        <div className="timer" aria-live="off">{formatWorkDuration(liveMinutes)}</div>
        <div className="timer-label">worked today</div>
      </div>

      {!compact && today && (
        <div className="punch-meta">
          <div><span>First in</span><span>{formatTime(today.sessions[0]?.check_in_at)}</span></div>
          <div><span>Last out</span><span>{active ? '—' : formatTime(today.sessions[today.sessions.length - 1]?.check_out_at)}</span></div>
          <div><span>Sessions</span><span>{today.sessions.length}</span></div>
        </div>
      )}

      {today?.leave && <p className="muted-dark" style={{ marginTop: 12 }}>On approved leave today: {today.leave}</p>}

      {active?.mode === 'OFFICE' && (
        <p className="tiny muted" style={{ marginTop: 12 }}>
          {hasMonitoringConsent
            ? `Scheduled location checks run every ${today.location_check_interval_hours || 2} hours only while this app is open and visible. They stop at check-out.`
            : 'Scheduled location checks are off. You can enable them from your profile settings.'}
        </p>
      )}

      {geo.status === 'locating' && (
        <div className="locating" style={{ marginTop: 16 }} role="status">
          <Loader2 size={18} className="spinner" /> Getting your location{geo.accuracy ? ` (±${Math.round(geo.accuracy)} m)` : '…'}
        </div>
      )}

      {problem && (
        <div style={{ marginTop: 16 }}>
          <Alert tone="danger" action={problem.retry && <Button size="sm" variant="secondary" onClick={problem.retry}>Try again</Button>}>
            {problem.message}
          </Alert>
        </div>
      )}

      {today && (
        <div className="stack-sm" style={{ marginTop: 24 }}>
          {active ? (
            <Button size="lg" block loading={busy === 'out'} disabled={Boolean(busy)} onClick={() => setConfirmOut(true)}>
              Check out
            </Button>
          ) : today.wfh_approved ? (
            <>
              <Button size="lg" block loading={busy === 'in'} disabled={Boolean(busy)} onClick={() => startCheckIn({ useGps: false })}>
                <Laptop size={20} /> Check in (WFH)
              </Button>
              <Button variant="secondary" size="sm" disabled={Boolean(busy)} onClick={() => startCheckIn({ useGps: true })}>
                <Building2 size={16} /> I'm at the office instead
              </Button>
            </>
          ) : (
            <Button size="lg" block loading={busy === 'in'} disabled={Boolean(busy) || onLeaveFullDay} onClick={() => startCheckIn({ useGps: true })}>
              <LocateFixed size={20} /> {today.status === 'CHECKED_OUT' ? 'Check in again' : 'Check in'}
            </Button>
          )}
          {!compact && !active && !today.wfh_approved && (
            <p className="muted-dark center"><MapPin size={12} style={{ verticalAlign: -1 }} /> You need to be inside the office to check in.
              Working remotely? <Link to="/wfh" style={{ color: 'var(--sky)' }}>Request WFH</Link></p>
          )}
        </div>
      )}

      {today?.missed_checkouts?.length > 0 && (
        <div style={{ marginTop: 16 }}>
          <Alert tone="warning" action={<Link className="btn btn-sm btn-secondary" to="/attendance#missed">Fix</Link>}>
            You forgot to check out on {today.missed_checkouts.length === 1 ? 'one day' : `${today.missed_checkouts.length} days`}.
          </Alert>
        </div>
      )}

      <Modal open={confirmIn} onClose={() => setConfirmIn(false)} title="Check in">
        <div className="stack">
          <p className="small muted">
            {pendingAction.current?.useGps
              ? 'The attendance map shows active office check-in areas.'
              : 'WFH check-in does not use GPS. Office check-in areas are shown for reference.'}
          </p>
          <Button size="lg" block loading={busy === 'in'} disabled={Boolean(busy)} onClick={confirmCheckIn}>
            Continue to check in
          </Button>
        </div>
      </Modal>

      <Modal open={consentOpen} onClose={() => setConsentOpen(false)} title="Location for attendance">
        <div className="stack">
          <div className="row" style={{ alignItems: 'flex-start' }}>
            <ShieldCheck size={28} color="var(--navy)" style={{ flexShrink: 0 }} />
            <p>Venxr People checks that you are inside the office when you check in. To do that it needs your phone's location.</p>
          </div>
          <ul className="small" style={{ margin: 0, paddingLeft: 20, display: 'grid', gap: 6 }}>
            <li><strong>Only for attendance.</strong> Location is read at check-in and, if available, at check-out. Separate consent is required for scheduled checks during an office session.</li>
            <li><strong>Your pins are private.</strong> Only you can see your recorded office check-in/out pins. Managers and HR see attendance status, times and distance from the office, not your map pins or raw coordinates.</li>
            <li><strong>Map provider.</strong> OpenStreetMap receives requests for map tiles around the areas shown, which reveals their approximate locations. It does not receive your GPS coordinates directly.</li>
            <li><strong>Not stored for WFH days.</strong> On approved WFH you can check in without sharing location.</li>
            <li><strong>You control consent.</strong> You can withdraw location consent from your profile. Without it, you cannot check in at the office.</li>
          </ul>
          <Button size="lg" block onClick={giveConsent}>I agree — continue</Button>
          <Button variant="ghost" onClick={() => setConsentOpen(false)}>Not now</Button>
        </div>
      </Modal>

      <Modal open={monitoringConsentOpen} onClose={declineMonitoringConsent} title="Scheduled office location checks">
        <div className="stack">
          <p>
            While you are checked in at the office, Venxr People can request one location sample every
            {' '}{today?.location_check_interval_hours || 2} hours.
          </p>
          <ul className="small" style={{ margin: 0, paddingLeft: 20, display: 'grid', gap: 6 }}>
            <li>Checks happen only while this app is open and visible. They pause when hidden or closed and stop at check-out; this PWA cannot track location in the background.</li>
            <li>Only the check time and inside/outside/unknown result are stored, not the periodic GPS coordinates. HR is alerted after three consecutive valid outside results.</li>
            <li>Unavailable, denied, or imprecise GPS results are marked unknown and do not count as outside. Browser scheduling can be delayed; samples do not prove continuous presence.</li>
            <li>You can withdraw this separate consent in your profile at any time. Check-in/out location consent remains separate.</li>
          </ul>
          <Button size="lg" block onClick={giveMonitoringConsent}>I agree to scheduled checks</Button>
          <Button variant="ghost" onClick={declineMonitoringConsent}>Not now</Button>
        </div>
      </Modal>

      <Modal open={confirmOut} onClose={() => setConfirmOut(false)} title="Check out now?">
        <div className="stack">
          <p className="small muted">Office check-in areas are shown for reference. You can check out from anywhere.</p>
          <p>You have worked <strong>{formatWorkDuration(liveMinutes)}</strong> today. You can check out from anywhere.</p>
          <div className="row">
            <Button variant="secondary" className="grow" onClick={() => setConfirmOut(false)}>Cancel</Button>
            <Button className="grow" onClick={doCheckOut}>Check out</Button>
          </div>
        </div>
      </Modal>
    </section>
  )
}
