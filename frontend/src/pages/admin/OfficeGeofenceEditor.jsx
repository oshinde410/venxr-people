import { useEffect, useState } from 'react'
import { MapPin } from 'lucide-react'
import { api, errorMessage } from '../../api/client'
import { useToast } from '../../components/Toast'
import { Alert, Button, Field, Modal } from '../../components/ui'
import OfficeBoundaryMap from './OfficeBoundaryMap'

const EMPTY_BOUNDARY = Array.from({ length: 4 }, () => ['', ''])

function officeForm(office) {
  const boundary = office?.boundary?.length === 4
    ? office.boundary.map(([latitude, longitude]) => [String(latitude), String(longitude)])
    : EMPTY_BOUNDARY.map((corner) => [...corner])

  return {
    name: office?.name || '',
    address: office?.address || '',
    boundary,
    boundary_buffer_m: String(office?.boundary_buffer_m ?? 20),
    is_active: office?.is_active ?? true,
  }
}

export default function OfficeGeofenceEditor({ open, office, onClose, onChanged }) {
  const toast = useToast()
  const [form, setForm] = useState(() => officeForm(office))
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)
  const [drawing, setDrawing] = useState(false)

  useEffect(() => {
    if (open) {
      setForm(officeForm(office))
      setError(null)
      setDrawing(false)
    }
  }, [open, office])

  const save = async (event) => {
    event.preventDefault()
    setBusy(true)
    setError(null)
    const body = {
      name: form.name.trim(),
      address: form.address.trim() || null,
      geofence_type: 'POLYGON',
      boundary: form.boundary.map(([latitude, longitude]) => [Number(latitude), Number(longitude)]),
      boundary_buffer_m: Number(form.boundary_buffer_m),
      radius_m: 100,
      is_active: form.is_active,
    }

    try {
      if (office?.id) await api.put(`/offices/${office.id}`, body)
      else await api.post('/offices', body)
      toast(office?.id ? 'Office geofence updated' : 'Office geofence added')
      onChanged?.()
      onClose()
    } catch (saveError) {
      setError(errorMessage(saveError))
    } finally {
      setBusy(false)
    }
  }

  const hasAllCorners = form.boundary.every(([latitude, longitude]) => latitude !== '' && longitude !== '')
  const boundary = hasAllCorners
    ? form.boundary.map(([latitude, longitude]) => [Number(latitude), Number(longitude)])
    : undefined

  return (
    <Modal open={open} onClose={onClose} title={office ? 'Edit office boundary' : 'Add office boundary'}>
      <form className="stack" onSubmit={save}>
        {error && <Alert tone="danger">{error}</Alert>}
        {office && office.geofence_type !== 'POLYGON' && (
          <Alert tone="info">This office currently uses a circular boundary. Draw a rectangle on the map to replace it.</Alert>
        )}
        <Field label="Office name" htmlFor="office-name">
          <input id="office-name" className="input" value={form.name} onChange={(event) => setForm((current) => ({ ...current, name: event.target.value }))} minLength={2} maxLength={120} required />
        </Field>
        <Field label="Address" htmlFor="office-address">
          <input id="office-address" className="input" value={form.address} onChange={(event) => setForm((current) => ({ ...current, address: event.target.value }))} maxLength={255} />
        </Field>
        <div className="stack-sm">
          <strong>Draw the office boundary</strong>
          <p className="tiny muted">
            Select “Draw rectangle”, then drag across the map. The four coordinates are set automatically;
            drag any numbered corner marker to fine-tune the boundary.
          </p>
          <div className="map-preview-frame">
            <OfficeBoundaryMap
              key={`${office?.id || 'new'}-${open}`}
              boundary={boundary}
              drawing={drawing}
              onBoundaryChange={(corners) => {
                setForm((current) => ({
                  ...current,
                  boundary: corners.map(([latitude, longitude]) => [String(latitude), String(longitude)]),
                }))
                setDrawing(false)
              }}
              onDrawingChange={setDrawing}
              initialCenter={office ? [office.latitude, office.longitude] : undefined}
              height={300}
            />
          </div>
          <Button type="button" size="sm" variant="secondary" onClick={() => setDrawing((current) => !current)}>
            <MapPin size={15} /> {drawing ? 'Cancel drawing' : hasAllCorners ? 'Redraw rectangle' : 'Draw rectangle'}
          </Button>
          {hasAllCorners && (
            <p className="tiny muted" aria-live="polite">
              Four boundary coordinates are set. Move a corner marker or redraw to update them.
            </p>
          )}
        </div>
        <Field label="GPS tolerance buffer (metres)" htmlFor="geofence-buffer" hint="A small tolerance helps account for indoor GPS drift.">
          <input id="geofence-buffer" className="input" type="number" min="0" max="200" step="1" value={form.boundary_buffer_m}
            onChange={(event) => setForm((current) => ({ ...current, boundary_buffer_m: event.target.value }))} required />
        </Field>
        <label className="row">
          <input type="checkbox" checked={form.is_active} onChange={(event) => setForm((current) => ({ ...current, is_active: event.target.checked }))} />
          <span>Active office</span>
        </label>
        <div className="row wrap">
          <Button type="submit" loading={busy} disabled={busy || !hasAllCorners}>
            {office ? 'Save boundary' : 'Add office'}
          </Button>
          <Button variant="secondary" onClick={onClose}>Cancel</Button>
        </div>
      </form>
    </Modal>
  )
}
