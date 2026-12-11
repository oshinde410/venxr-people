import { useEffect, useState } from 'react'
import {
  ArrowLeft, Building2, CalendarDays, CheckCircle2, ChevronRight, ExternalLink, Eye, MapPin, Palette, Pencil,
  ShieldCheck, Users, BriefcaseBusiness,
} from 'lucide-react'
import { Link } from 'react-router-dom'
import { api, errorMessage } from '../../api/client'
import { useAuth } from '../../auth/AuthContext'
import { useApi } from '../../hooks/useApi'
import { explainGeoError, useGeolocation } from '../../hooks/useGeolocation'
import { useToast } from '../../components/Toast'
import { Alert, Button, Card, Field, Loadable, Modal, PageHead, StatusChip } from '../../components/ui'
import MapPreview from '../../components/MapPreview'
import { todayISO } from '../../utils/format'

function BrandingCard({ branding, onPreview, onPublished }) {
  const toast = useToast()
  const [busyAsset, setBusyAsset] = useState(null)
  const [error, setError] = useState(null)

  const upload = async (asset, file) => {
    if (!file) return
    const form = new FormData()
    form.append('file', file)
    setBusyAsset(asset)
    setError(null)
    let saved = false
    try {
      const { data } = await api.post(`/settings/branding/${asset}`, form)
      branding.setData(data)
      toast(asset === 'logo' ? 'Company logo updated' : 'Login background updated')
      saved = true
    } catch (e) {
      setError(errorMessage(e))
    } finally {
      setBusyAsset(null)
    }
    if (saved) onPublished?.()
  }

  const remove = async (asset) => {
    setBusyAsset(asset)
    setError(null)
    let saved = false
    try {
      const { data } = await api.delete(`/settings/branding/${asset}`)
      branding.setData(data)
      toast(asset === 'logo' ? 'Company logo removed' : 'Login background removed')
      saved = true
    } catch (e) {
      setError(errorMessage(e))
    } finally {
      setBusyAsset(null)
    }
    if (saved) onPublished?.()
  }

  return (
    <Card title="Branding" action={onPreview && <Button size="sm" variant="secondary" onClick={onPreview}><Eye size={16} /> Preview</Button>}>
      <p className="small muted" style={{ marginBottom: 12 }}>
        Your logo and sign-in background are shown to employees using your organisation’s sign-in. Changes are saved immediately.
      </p>
      {error && <Alert tone="danger">{error}</Alert>}
      <Loadable {...branding}>
        {branding.data && <div className="grid-two">
          <div className="stack-sm">
            <strong>Company logo</strong>
            {branding.data.logo_url
              ? <img src={branding.data.logo_url} alt="Company logo preview" style={{ width: 140, height: 72, objectFit: 'contain' }} />
              : <span className="tiny muted">Venxr logo will be used until you upload one.</span>}
            <Field label="Upload logo">
              <input className="input" type="file" accept="image/jpeg,image/png,image/webp"
                disabled={Boolean(busyAsset)} onChange={(event) => {
                  upload('logo', event.target.files?.[0])
                  event.target.value = ''
                }} />
            </Field>
            {branding.data.logo_url && <Button size="sm" variant="danger" loading={busyAsset === 'logo'}
              disabled={Boolean(busyAsset)} onClick={() => remove('logo')}>Remove logo</Button>}
          </div>
          <div className="stack-sm">
            <strong>Login background</strong>
            {branding.data.login_background_url
              ? <img src={branding.data.login_background_url} alt="Login background preview" style={{ width: '100%', height: 120, objectFit: 'cover', borderRadius: 8 }} />
              : <span className="tiny muted">The default login background will be used.</span>}
            <Field label="Upload background image">
              <input className="input" type="file" accept="image/jpeg,image/png,image/webp"
                disabled={Boolean(busyAsset)} onChange={(event) => {
                  upload('login-background', event.target.files?.[0])
                  event.target.value = ''
                }} />
            </Field>
            {branding.data.login_background_url && <Button size="sm" variant="danger" loading={busyAsset === 'login-background'}
              disabled={Boolean(busyAsset)} onClick={() => remove('login-background')}>Remove background</Button>}
          </div>
        </div>}
      </Loadable>
    </Card>
  )
}

function OrgSectionLink({ icon: Icon, title, description, onClick }) {
  return (
    <button type="button" className="org-section-link" onClick={onClick}>
      <span className="org-section-icon"><Icon size={20} /></span>
      <span><strong>{title}</strong><small>{description}</small></span>
      <ChevronRight size={19} />
    </button>
  )
}

function OrgPreview({ settings, branding, onBack, onEdit }) {
  const background = branding.data?.login_background_url
    ? `linear-gradient(145deg, rgba(5,5,69,.88), rgba(23,21,109,.52)), url("${branding.data.login_background_url}")`
    : undefined
  return (
    <div className="stack">
      <p className="small muted">A preview of the saved sign-in and home appearance. Branding changes are already live.</p>
      <div className="org-preview-screen">
        <div className="org-preview-hero" style={background ? { backgroundImage: background } : undefined}>
          {branding.data?.logo_url && <img src={branding.data.logo_url} alt={`${settings.data?.company_name || 'Company'} logo`} />}
          <strong>{settings.data?.company_name || 'Your organisation'} People</strong>
          <span>Attendance · Leave · WFH</span>
        </div>
        <div className="org-preview-home">
          <div className="org-preview-card"><span>Good morning</span><strong>Today</strong></div>
          <div className="org-preview-card"><span>Attendance</span><strong>Check in</strong></div>
        </div>
      </div>
      <div className="row wrap">
        <Button variant="secondary" onClick={onBack}><ArrowLeft size={17} /> Back to organisation</Button>
        <Button onClick={onEdit}><Palette size={17} /> Edit branding</Button>
      </div>
    </div>
  )
}

function PublishedScreen({ onBack }) {
  return (
    <div className="org-published">
      <div>
        <div className="org-published-icon"><CheckCircle2 size={30} /></div>
        <h2>Branding updated and live</h2>
        <p>Your saved logo and sign-in background are now visible to employees.</p>
        <Button className="mt2" onClick={onBack}>Back to organisation</Button>
      </div>
    </div>
  )
}

export default function Settings() {
  const { isSuperAdmin } = useAuth()
  const toast = useToast()
  const settings = useApi('/settings')
  const branding = useApi('/settings/branding')
  const offices = useApi('/offices', { enabled: isSuperAdmin })
  const holidays = useApi('/holidays')
  const audit = useApi('/audit-logs')
  const geo = useGeolocation()
  const [settingsForm, setSettingsForm] = useState(null)
  const [locationInterval, setLocationInterval] = useState('2')
  const [officeModal, setOfficeModal] = useState(false)
  const [office, setOffice] = useState({ name: '', address: '', latitude: '', longitude: '', radius_m: 100, is_active: true })
  const [holiday, setHoliday] = useState({ date: todayISO(), name: '' })
  const [section, setSection] = useState('hub')
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)
  const data = settingsForm || settings.data
  const setSetting = (key) => (event) => setSettingsForm((old) => ({ ...(old || settings.data), [key]: event.target.value }))
  const sectionTitles = {
    branding: 'Branding',
    details: 'Organisation details',
    work: 'Work settings',
    offices: 'Offices',
    roles: 'Roles',
    preview: 'Preview',
    published: 'Published',
  }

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
    <div className={`stack ${isSuperAdmin ? 'org-settings' : ''}`}>
      {isSuperAdmin ? (
        <PageHead
          title={section === 'hub' ? 'Organisation' : sectionTitles[section]}
          subtitle={section === 'hub'
            ? 'Manage your company profile, branding, and work settings.'
            : undefined}
        >
          {section !== 'hub' && (
            <Button size="sm" variant="secondary" onClick={() => setSection('hub')}>
              <ArrowLeft size={17} /> Organisation
            </Button>
          )}
        </PageHead>
      ) : <PageHead title="Holidays & audit" />}
      {error && <Alert tone="danger">{error}</Alert>}
      {isSuperAdmin && section === 'hub' && (
        <>
          <Loadable {...settings}>
            {settings.data && (
              <div className="org-brand-summary">
                {branding.data?.logo_url
                  ? <img src={branding.data.logo_url} alt="" />
                  : <span className="org-brand-mark">{settings.data.company_name?.charAt(0)?.toUpperCase() || 'V'}</span>}
                <div>
                  <strong>{settings.data.company_name}</strong>
                  <span>{settings.data.email_domain ? `@${settings.data.email_domain}` : 'No work email domain'} · {settings.data.timezone}</span>
                </div>
              </div>
            )}
          </Loadable>
          <div className="org-section-list">
            <OrgSectionLink icon={Palette} title="Branding" description="Logo and sign-in background" onClick={() => setSection('branding')} />
            <OrgSectionLink icon={Building2} title="Organisation details" description="Company name and sign-in domain" onClick={() => setSection('details')} />
            <OrgSectionLink icon={CalendarDays} title="Work settings" description="Timezone, working week, location checks, and holidays" onClick={() => setSection('work')} />
            <OrgSectionLink icon={MapPin} title="Offices" description={`${offices.data?.length ?? '…'} office geofence${offices.data?.length === 1 ? '' : 's'}`} onClick={() => setSection('offices')} />
            <OrgSectionLink icon={ShieldCheck} title="Roles" description="Super-admin, HR, managers, and employees" onClick={() => setSection('roles')} />
          </div>
          <Button variant="secondary" onClick={() => setSection('preview')}><Eye size={18} /> Preview as employee</Button>
        </>
      )}
      {isSuperAdmin && section === 'branding' && (
        <BrandingCard branding={branding} onPreview={() => setSection('preview')} onPublished={() => setSection('published')} />
      )}
      {isSuperAdmin && section === 'details' && (
        <Card title="Organisation details">
          <p className="small muted" style={{ marginBottom: 12 }}>Update the organisation name and the work email domain used to match new accounts.</p>
          <Loadable {...settings}>
            {data && <form className="grid-two" onSubmit={saveSettings}>
              <Field label="Company name">
                <input className="input" value={data.company_name} onChange={setSetting('company_name')} required />
              </Field>
              <Field label="Work email domain" hint={data.email_domain === 'venxr.tech'
                ? 'Venxr registrations accept @venxr.tech and @venanalytics.io; existing demo accounts are unaffected.'
                : 'New account requests are matched to this organisation by email domain.'}>
                <input className="input" type="text" autoComplete="off" placeholder="company.com"
                  disabled={data.email_domain === 'venxr.tech'}
                  value={data.email_domain || ''} onChange={setSetting('email_domain')} />
              </Field>
              <div><Button type="submit" loading={busy}>Save details</Button></div>
            </form>}
          </Loadable>
        </Card>
      )}
      {(!isSuperAdmin || section === 'work') && <Card title="Scheduled location checks">
        <form className="row wrap" onSubmit={saveLocationInterval}>
          <Field label="Check interval (hours)" hint="Between 1 and 8 hours. Checks are foreground-only and require each employee's consent.">
            <input className="input" type="number" min="1" max="8" step="1"
              value={locationInterval} onChange={(event) => setLocationInterval(event.target.value)} required />
          </Field>
          <Button type="submit" loading={busy} disabled={!locationInterval || Number(locationInterval) < 1 || Number(locationInterval) > 8}>
            Save interval
          </Button>
        </form>
      </Card>}
      {!isSuperAdmin && <BrandingCard branding={branding} />}
      {isSuperAdmin && section === 'work' && (
        <>
          <Card title="Work settings">
            <Loadable {...settings}>
              {data && <form className="grid-two" onSubmit={saveSettings}>
                <Field label="Timezone"><input className="input" value={data.timezone} onChange={setSetting('timezone')} /></Field>
                <Field label="Maximum GPS accuracy (metres)"><input className="input" type="number" min="10" max="1000" value={data.max_gps_accuracy_m} onChange={setSetting('max_gps_accuracy_m')} /></Field>
                <Field label="Weekend days" hint="ISO weekdays, 1=Mon through 7=Sun"><input className="input" value={data.weekend_days} onChange={setSetting('weekend_days')} /></Field>
                <div><Button type="submit" loading={busy}>Save work settings</Button></div>
              </form>}
            </Loadable>
          </Card>
        </>
      )}
      {isSuperAdmin && section === 'offices' && (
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
      )}

      {(!isSuperAdmin || section === 'work') && <Card title="Holidays">
        <form className="row wrap" onSubmit={addHoliday}>
          <Field label="Date"><input className="input" type="date" value={holiday.date} onChange={(e) => setHoliday((old) => ({ ...old, date: e.target.value }))} /></Field>
          <Field label="Holiday name"><input className="input" value={holiday.name} onChange={(e) => setHoliday((old) => ({ ...old, name: e.target.value }))} required /></Field>
          <Button type="submit" loading={busy} disabled={holiday.name.length < 2}>Add holiday</Button>
        </form>
        <Loadable {...holidays}>
          <div className="list">{(holidays.data || []).map((item) => <div className="list-item" key={item.id}><div className="grow"><div className="bold small">{item.name}</div><div className="tiny muted">{item.date}</div></div><Button size="sm" variant="danger" onClick={() => deleteHoliday(item.id)}>Delete</Button></div>)}</div>
        </Loadable>
      </Card>}

      {(!isSuperAdmin || section === 'work') && <Card title="Audit log">
        <Loadable {...audit}>
          <div className="list">{(audit.data || []).map((item) => <div className="list-item" key={item.id}><div className="grow"><div className="bold small">{item.action}</div><div className="tiny muted">{item.actor || 'System'} · {item.entity_type} · {item.created_at}</div></div></div>)}</div>
        </Loadable>
      </Card>}
      {isSuperAdmin && section === 'roles' && (
        <Card title="Roles and access">
          <div className="org-role-row"><ShieldCheck size={20} /><span><strong>Super-admin</strong><small>Company-wide settings, offices, and employee administration</small></span></div>
          <div className="org-role-row"><Users size={20} /><span><strong>HR Admin</strong><small>People operations, approvals, branding, holidays, and audit history</small></span></div>
          <div className="org-role-row"><BriefcaseBusiness size={20} /><span><strong>Manager</strong><small>Team attendance, approvals, and employee requests</small></span></div>
          <div className="org-role-row"><Users size={20} /><span><strong>Employee</strong><small>Attendance, leave, WFH, and profile</small></span></div>
          <div className="org-branding-actions"><Link className="btn btn-secondary" to="/admin/employees"><Users size={17} /> Manage employees</Link></div>
        </Card>
      )}
      {isSuperAdmin && section === 'preview' && (
        <OrgPreview settings={settings} branding={branding} onBack={() => setSection('hub')} onEdit={() => setSection('branding')} />
      )}
      {isSuperAdmin && section === 'published' && <PublishedScreen onBack={() => setSection('hub')} />}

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
