import { useEffect, useState } from 'react'
import { ExternalLink, MapPin, Pencil } from 'lucide-react'
import { api, errorMessage } from '../../api/client'
import { useAuth } from '../../auth/AuthContext'
import { useApi } from '../../hooks/useApi'
import { explainGeoError, useGeolocation } from '../../hooks/useGeolocation'
import { useToast } from '../../components/Toast'
import { Alert, Button, Card, Field, Loadable, Modal, PageHead, StatusChip } from '../../components/ui'
import MapPreview from '../../components/MapPreview'
import { todayISO } from '../../utils/format'

export default function Settings() {
  const { isSuperAdmin } = useAuth()
  const toast = useToast()
  const settings = useApi('/settings')
  const offices = useApi('/offices', { enabled: isSuperAdmin })
  const holidays = useApi('/holidays')
  const audit = useApi('/audit-logs')
  const geo = useGeolocation()
  const [settingsForm, setSettingsForm] = useState(null)
  const [locationInterval, setLocationInterval] = useState('2')
  const [officeModal, setOfficeModal] = useState(false)
  const [office, setOffice] = useState({ name: '', address: '', latitude: '', longitude: '', radius_m: 100, is_active: true })
  const [holiday, setHoliday] = useState({ date: todayISO(), name: '' })
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)
  const data = settingsForm || settings.data
  const setSetting = (key) => (event) => setSettingsForm((old) => ({ ...(old || settings.data), [key]: event.target.value }))

  useEffect(() => {
    if (settings.data?.location_check_interval_hours) {
      setLocationInterval(String(settings.data.location_check_interval_hours))
    }
  }, [settings.data?.location_check_interval_hours])

  const openOffice = (item) => {
    setError(null)
    if (!item) {
      setOffice({ name: '', address: '', latitude: '', longitude: '', radius_m: 100, is_active: true })
    } else {
      setOffice({ ...item, address: item.address || '' })
    }
    setOfficeModal(true)
  }

  const saveSettings = async (event) => {
    event.preventDefault(); setBusy(true); setError(null)
    try {
      await api.put('/settings', {
        ...data,
        email_domain: data.email_domain?.trim() || null,
        max_gps_accuracy_m: Number(data.max_gps_accuracy_m),
      })
      settings.reload(); setSettingsForm(null); toast('Company settings updated')
    } catch (e) { setError(errorMessage(e)) } finally { setBusy(false) }
  }

  const saveLocationInterval = async (event) => {
    event.preventDefault()
    setBusy(true); setError(null)
    try {
      await api.put('/settings/location-monitoring', {
        location_check_interval_hours: Number(locationInterval),
      })
      settings.reload()
      toast('Location check interval updated')
    } catch (e) { setError(errorMessage(e)) } finally { setBusy(false) }
  }

  const useLocation = async () => {
    setError(null)
    try {
      const fix = await geo.locate()
      setOffice((old) => ({ ...old, latitude: fix.latitude, longitude: fix.longitude }))
    } catch (e) { setError(explainGeoError(e.code)) }
  }

  const saveOffice = async (event) => {
    event.preventDefault(); setBusy(true); setError(null)
    try {
      const body = { ...office, latitude: Number(office.latitude), longitude: Number(office.longitude), radius_m: Number(office.radius_m) }
      if (office.id) await api.put(`/offices/${office.id}`, body)
      else await api.post('/offices', body)
      offices.reload(); setOfficeModal(false); setOffice({ name: '', address: '', latitude: '', longitude: '', radius_m: 100, is_active: true }); toast(office.id ? 'Office updated' : 'Office added')
    } catch (e) { setError(errorMessage(e)) } finally { setBusy(false) }
  }

  const addHoliday = async (event) => {
    event.preventDefault(); setBusy(true); setError(null)
    try { await api.post('/holidays', holiday); holidays.reload(); setHoliday({ date: todayISO(), name: '' }); toast('Holiday added') }
    catch (e) { setError(errorMessage(e)) } finally { setBusy(false) }
  }

  const deleteHoliday = async (id) => {
    try { await api.delete(`/holidays/${id}`); holidays.reload(); toast('Holiday removed') } catch (e) { toast(errorMessage(e), 'error') }
  }

  return (
    <div className="stack">
      <PageHead title={isSuperAdmin ? 'Offices & settings' : 'Holidays & audit'} />
      {error && <Alert tone="danger">{error}</Alert>}
      <Card title="Scheduled location checks">
        <form className="row wrap" onSubmit={saveLocationInterval}>
          <Field label="Check interval (hours)" hint="Between 1 and 8 hours. Checks are foreground-only and require each employee's consent.">
            <input className="input" type="number" min="1" max="8" step="1"
              value={locationInterval} onChange={(event) => setLocationInterval(event.target.value)} required />
          </Field>
          <Button type="submit" loading={busy} disabled={!locationInterval || Number(locationInterval) < 1 || Number(locationInterval) > 8}>
            Save interval
          </Button>
        </form>
      </Card>
      {isSuperAdmin && (
        <>
          <Card title="Company settings">
            <Loadable {...settings}>
              {data && <form className="grid-two" onSubmit={saveSettings}>
                <Field label="Company name"><input className="input" value={data.company_name} onChange={setSetting('company_name')} /></Field>
                <Field label="Work email domain" hint="New account requests are matched to this organization by email domain.">
                  <input className="input" type="text" autoComplete="off" placeholder="company.com"
                    value={data.email_domain || ''} onChange={setSetting('email_domain')} />
                </Field>
                <Field label="Timezone"><input className="input" value={data.timezone} onChange={setSetting('timezone')} /></Field>
                <Field label="Maximum GPS accuracy (metres)"><input className="input" type="number" min="10" max="1000" value={data.max_gps_accuracy_m} onChange={setSetting('max_gps_accuracy_m')} /></Field>
                <Field label="Weekend days" hint="ISO weekdays, 1=Mon through 7=Sun"><input className="input" value={data.weekend_days} onChange={setSetting('weekend_days')} /></Field>
                <div><Button type="submit" loading={busy}>Save settings</Button></div>
              </form>}
            </Loadable>
          </Card>
          <Card title="Office geofences" action={<Button onClick={() => openOffice()}><MapPin size={18} /> Add office</Button>}>
            <Loadable {...offices}>
              <div className="list">{(offices.data || []).map((item) => (
                <div className="list-item" key={item.id}>
                  <div className="grow"><div className="bold">{item.name}</div><div className="tiny muted">{item.address || 'No address'} · {item.radius_m} m · {item.latitude}, {item.longitude}</div></div>
                  <StatusChip status={item.is_active ? 'APPROVED' : 'CANCELLED'} />
                  <button type="button" className="icon-btn" aria-label={`Edit ${item.name}`} onClick={() => openOffice(item)}><Pencil size={16} /></button>
                  <a className="icon-btn" href={`https://www.google.com/maps?q=${item.latitude},${item.longitude}`} target="_blank" rel="noreferrer" aria-label="Open office in Google Maps"><ExternalLink size={18} /></a>
                </div>
              ))}</div>
            </Loadable>
          </Card>
        </>
      )}

      <Card title="Holidays">
        <form className="row wrap" onSubmit={addHoliday}>
          <Field label="Date"><input className="input" type="date" value={holiday.date} onChange={(e) => setHoliday((old) => ({ ...old, date: e.target.value }))} /></Field>
          <Field label="Holiday name"><input className="input" value={holiday.name} onChange={(e) => setHoliday((old) => ({ ...old, name: e.target.value }))} required /></Field>
          <Button type="submit" loading={busy} disabled={holiday.name.length < 2}>Add holiday</Button>
        </form>
        <Loadable {...holidays}>
          <div className="list">{(holidays.data || []).map((item) => <div className="list-item" key={item.id}><div className="grow"><div className="bold small">{item.name}</div><div className="tiny muted">{item.date}</div></div><Button size="sm" variant="danger" onClick={() => deleteHoliday(item.id)}>Delete</Button></div>)}</div>
        </Loadable>
      </Card>

      <Card title="Audit log">
        <Loadable {...audit}>
          <div className="list">{(audit.data || []).map((item) => <div className="list-item" key={item.id}><div className="grow"><div className="bold small">{item.action}</div><div className="tiny muted">{item.actor || 'System'} · {item.entity_type} · {item.created_at}</div></div></div>)}</div>
        </Loadable>
      </Card>

      <Modal open={officeModal} onClose={() => setOfficeModal(false)} title="Add office">
        <form className="stack" onSubmit={saveOffice}>
          {error && <Alert tone="danger">{error}</Alert>}
          <Field label="Office name"><input className="input" value={office.name} onChange={(e) => setOffice((old) => ({ ...old, name: e.target.value }))} required /></Field>
          <Field label="Address"><input className="input" value={office.address} onChange={(e) => setOffice((old) => ({ ...old, address: e.target.value }))} /></Field>
          <div className="grid-two">
            <Field label="Latitude"><input className="input" type="number" step="any" value={office.latitude} onChange={(e) => setOffice((old) => ({ ...old, latitude: e.target.value }))} required /></Field>
            <Field label="Longitude"><input className="input" type="number" step="any" value={office.longitude} onChange={(e) => setOffice((old) => ({ ...old, longitude: e.target.value }))} required /></Field>
          </div>
          <Field label="Check-in radius (metres)"><input className="input" type="number" min="20" max="5000" value={office.radius_m} onChange={(e) => setOffice((old) => ({ ...old, radius_m: e.target.value }))} /></Field>
          <div className="stack-sm">
            <span className="label">Office map and geofence radius</span>
            <MapPreview latitude={office.latitude} longitude={office.longitude} radius_m={office.radius_m} />
            <span className="tiny muted">The circle updates as you change the coordinates or radius.</span>
          </div>
          <Field label="Status"><select className="input" value={String(office.is_active)} onChange={(e) => setOffice((old) => ({ ...old, is_active: e.target.value === 'true' }))}><option value="true">Active</option><option value="false">Inactive</option></select></Field>
          <Button type="button" variant="secondary" onClick={useLocation} loading={geo.status === 'locating'}><MapPin size={18} /> Use my current location</Button>
          {geo.accuracy && <div className="tiny muted">Fix accuracy: {geo.accuracy} m</div>}
          <Button type="submit" block loading={busy}>{office.id ? 'Save office' : 'Add office'}</Button>
        </form>
      </Modal>
    </div>
  )
}
