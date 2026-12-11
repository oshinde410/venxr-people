import { useRef, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { Camera, ChevronRight, Mail, Phone } from 'lucide-react'
import { api, errorMessage } from '../api/client'
import { useAuth, ROLE_LABELS } from '../auth/AuthContext'
import { isNativeAndroid, OfficeWifi } from '../native/officeWifi'
import Avatar, { clearAvatarCache } from '../components/Avatar'
import { BadgeIcon } from '../components/icons.jsx'
import { useApi } from '../hooks/useApi'
import { Alert, Button, Card, Chip, Empty, Field, Loadable } from '../components/ui'
import { useToast } from '../components/Toast'
import { formatDate } from '../utils/format'

function MyPrivacy() {
  const { user, setUser } = useAuth()
  const toast = useToast()
  const [phone, setPhone] = useState(user.phone || '')
  const [birthDate, setBirthDate] = useState(user.birth_date || '')
  const fileRef = useRef(null)

  const saveProfile = async () => {
    try {
      const { data } = await api.put('/employees/me', { phone: phone || null, birth_date: birthDate || null })
      setUser(data)
      toast('Profile details saved')
    } catch (e) { toast(errorMessage(e), 'error') }
  }
  const setMonitoringConsent = async (enabled) => {
    try {
      const { data } = enabled
        ? await api.post('/auth/location-monitoring-consent')
        : await api.delete('/auth/location-monitoring-consent')
      setUser(data)
    } catch (e) { toast(errorMessage(e), 'error'); return }
    if (!enabled && isNativeAndroid()) {
      try { await OfficeWifi.stopMonitoring() } catch (e) { console.warn('Could not stop native Wi-Fi monitoring.', e) }
    }
    toast(enabled ? 'Office location checks enabled' : 'Office location checks withdrawn')
  }
  const uploadPhoto = async (file) => {
    const fd = new FormData()
    fd.append('file', file)
    try {
      const { data } = await api.post('/employees/me/photo', fd)
      clearAvatarCache(user.id)
      setUser({ ...data })
      toast('Photo updated')
      window.location.reload()
    } catch (e) { toast(errorMessage(e), 'error') }
  }
  const withdraw = async () => {
    if (!window.confirm('Withdraw attendance location consent? This also stops scheduled office checks. You will not be able to check in at the office until you agree again.')) return
    try {
      const { data } = await api.delete('/auth/location-consent')
      setUser(data)
    } catch (e) { toast(errorMessage(e), 'error'); return }
    if (isNativeAndroid()) {
      try { await OfficeWifi.stopMonitoring() } catch (e) { console.warn('Could not stop native Wi-Fi monitoring.', e) }
    }
    toast('Consent withdrawn')
  }

  return (
    <Card title="My settings">
      <div className="stack">
        <div className="grid-two">
          <Field label="Phone" htmlFor="ph">
            <input id="ph" className="input" value={phone} onChange={(e) => setPhone(e.target.value)} inputMode="tel" />
          </Field>
          <Field label="Birth date (optional)" htmlFor="birth-date">
            <input id="birth-date" className="input" type="date" value={birthDate}
              onChange={(e) => setBirthDate(e.target.value)} />
          </Field>
        </div>
        <Button variant="secondary" onClick={saveProfile}>Save profile details</Button>
        <div>
          <input ref={fileRef} type="file" accept="image/jpeg,image/png,image/webp" hidden onChange={(e) => e.target.files[0] && uploadPhoto(e.target.files[0])} />
          <Button variant="secondary" onClick={() => fileRef.current.click()}><Camera size={18} /> Change photo</Button>
        </div>
        <p className="small muted">Name, title, department and manager are managed by HR. Ask HR if something is wrong.</p>
        <div className="row-between wrap">
          <span className="small">Location consent: {user.location_consent_at ? `given ${formatDate(user.location_consent_at, { year: 'numeric' })}` : 'not given'}</span>
          {user.location_consent_at && <Button size="sm" variant="ghost" onClick={withdraw}>Withdraw</Button>}
        </div>
        <div className="row-between wrap">
          <span className="small">Office location checks: {!user.location_monitoring_consent_at ? 'off'
            : user.presence_tracking_consent ? 'enabled' : 'scheduled checks only (update needed for time-outside tracking)'}</span>
          {user.location_consent_at && (
            <div className="row">
              {user.location_monitoring_consent_at && !user.presence_tracking_consent && (
                <Button size="sm" variant="secondary" onClick={() => setMonitoringConsent(true)}>Agree to update</Button>
              )}
              <Button size="sm" variant="ghost" onClick={() => setMonitoringConsent(!user.location_monitoring_consent_at)}>
                {user.location_monitoring_consent_at ? 'Withdraw' : 'Enable office checks'}
              </Button>
            </div>
          )}
        </div>
        <p className="tiny muted">
          During active office attendance, the Android app checks office Wi-Fi in the background with an ongoing
          notification. The browser PWA checks while visible. Only inside/outside/unknown results are stored; checks
          stop at check-out or when consent is withdrawn.
        </p>
      </div>
    </Card>
  )
}

export default function Profile() {
  const { id } = useParams()
  const { user } = useAuth()
  const profile = useApi(`/employees/${id}`)
  const p = profile.data
  const isMe = Number(id) === user.id

  return (
    <Loadable {...profile}>
      {p && (
        <div className="stack">
          <Card className="card-lg">
            <div className="row" style={{ gap: 16 }}>
              <Avatar person={p.person} size="lg" />
              <div className="grow">
                <h1>{p.person.full_name}</h1>
                <p className="muted">{p.person.designation || '—'}{p.person.department_name ? ` · ${p.person.department_name}` : ''}</p>
                <div className="row wrap mt1">
                  <Chip>{ROLE_LABELS[p.person.role]}</Chip>
                  {!p.person.is_active && <Chip tone="danger">Inactive</Chip>}
                </div>
              </div>
            </div>
            <div className="stack-sm mt2 small">
              <a href={`mailto:${p.person.email}`} className="row" style={{ textDecoration: 'none' }}><Mail size={16} /> {p.person.email}</a>
              {p.details?.phone && <a href={`tel:${p.details.phone}`} className="row" style={{ textDecoration: 'none' }}><Phone size={16} /> {p.details.phone}</a>}
              {p.details?.joining_date && <span className="muted">Joined {formatDate(p.details.joining_date, { year: 'numeric' })}</span>}
              {isMe && p.details?.birth_date && <span className="muted">Birth date {formatDate(p.details.birth_date, { year: 'numeric' })}</span>}
            </div>
          </Card>

          <div className="grid-2">
            <Card title="Reports to">
              {p.manager ? (
                <Link to={`/people/${p.manager.id}`} className="list-item list-item-link">
                  <Avatar person={p.manager} size="sm" />
                  <div className="grow"><div className="bold small">{p.manager.full_name}</div><div className="tiny muted">{p.manager.designation}</div></div>
                  <ChevronRight size={18} />
                </Link>
              ) : <p className="small muted">No manager (top of the org chart).</p>}
            </Card>
            <Card title={`Direct reports (${p.direct_reports.length})`}>
              {p.direct_reports.length ? (
                <div className="list">
                  {p.direct_reports.map((r) => (
                    <Link key={r.id} to={`/people/${r.id}`} className="list-item list-item-link">
                      <Avatar person={r} size="sm" />
                      <div className="grow"><div className="bold small">{r.full_name}</div><div className="tiny muted">{r.designation}</div></div>
                    </Link>
                  ))}
                </div>
              ) : <p className="small muted">None.</p>}
            </Card>
          </div>

          <Card title="Badges">
            {p.badges.length ? (
              <div className="list">
                {p.badges.map((b) => (
                  <div key={b.id} className="list-item" style={{ alignItems: 'flex-start' }}>
                    <span className="avatar" style={{ background: 'var(--lilac-tint)' }}><BadgeIcon name={b.icon} /></span>
                    <div className="grow">
                      <div className="bold">{b.badge_name}</div>
                      <div className="small">{b.citation}</div>
                      <div className="tiny muted">{b.given_by ? `From ${b.given_by} · ` : ''}{formatDate(b.created_at, { year: 'numeric' })}</div>
                    </div>
                  </div>
                ))}
              </div>
            ) : <Empty>No badges yet.</Empty>}
          </Card>

          {isMe && <MyPrivacy />}
          {!p.details && !isMe && <Alert>Contact details beyond work email are visible to this person's managers and HR only.</Alert>}
        </div>
      )}
    </Loadable>
  )
}
