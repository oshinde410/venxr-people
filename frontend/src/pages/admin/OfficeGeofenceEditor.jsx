import { useEffect, useState } from 'react'
import { MapPin } from 'lucide-react'
import { api, errorMessage } from '../../api/client'
import { useGeolocation, explainGeoError } from '../../hooks/useGeolocation'
import { useToast } from '../../components/Toast'
import { Alert, Button, Field, Modal } from '../../components/ui'
import MapPreview from '../../components/MapPreview'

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
  const location = useGeolocation()
  const [form, setForm] = useState(() => officeForm(office))
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    if (open) {
      setForm(officeForm(office))
      setError(null)
    }
  }, [open, office])

  const updateCorner = (index, coordinateIndex, value) => {
    setForm((current) => ({
      ...current,
      boundary: current.boundary.map((corner, cornerIndex) => (
        cornerIndex === index
          ? corner.map((coordinate, itemIndex) => itemIndex === coordinateIndex ? value : coordinate)
          : corner
      )),
    }))
  }

  const setCurrentLocation = async (index) => {
    setError(null)
    try {
      const position = await location.locate()
      setForm((current) => ({
        ...current,
        boundary: current.boundary.map((corner, cornerIndex) => (
          cornerIndex === index
            ? [String(position.latitude), String(position.longitude)]
            : corner
        )),
      }))
    } catch (geoError) {
      setError(explainGeoError(geoError.code))
    }
  }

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

  return (
    <Modal open={open} onClose={onClose} title={office ? 'Edit office boundary' : 'Add office boundary'}>
      <form className="stack" onSubmit={save}>
        {error && <Alert tone="danger">{error}</Alert>}
        {office && office.geofence_type !== 'POLYGON' && (
          <Alert tone="info">This office currently uses a circular boundary. Enter all four corners to replace it with a rectangle.</Alert>
        )}
        <Field label="Office name" htmlFor="office-name">
          <input id="office-name" className="input" value={form.name} onChange={(event) => setForm((current) => ({ ...current, name: event.target.value }))} minLength={2} maxLength={120} required />
        </Field>
        <Field label="Address" htmlFor="office-address">
          <input id="office-address" className="input" value={form.address} onChange={(event) => setForm((current) => ({ ...current, address: event.target.value }))} maxLength={255} />
        </Field>
        <div className="stack-sm">
          <strong>Four boundary corners</strong>
          <p className="tiny muted">Enter corners clockwise: top-left, top-right, bottom-right, then bottom-left.</p>
          {form.boundary.map(([latitude, longitude], index) => (
            <div className="card card-tint stack-sm" key={index}>
              <strong>Corner {index + 1}</strong>
              <div className="grid-two">
                <Field label={`Corner ${index + 1} latitude`} htmlFor={`corner-${index}-latitude`}>
                  <input id={`corner-${index}-latitude`} className="input" type="number" step="any" min="-90" max="90" value={latitude}
                    onChange={(event) => updateCorner(index, 0, event.target.value)} required />
                </Field>
                <Field label={`Corner ${index + 1} longitude`} htmlFor={`corner-${index}-longitude`}>
                  <input id={`corner-${index}-longitude`} className="input" type="number" step="any" min="-180" max="180" value={longitude}
                    onChange={(event) => updateCorner(index, 1, event.target.value)} required />
                </Field>
              </div>
              <Button size="sm" variant="secondary" onClick={() => setCurrentLocation(index)} loading={location.status === 'locating'}>
                <MapPin size={15} /> Use this device’s location
              </Button>
            </div>
          ))}
        </div>
        <Field label="GPS tolerance buffer (metres)" htmlFor="geofence-buffer" hint="A small tolerance helps account for indoor GPS drift.">
          <input id="geofence-buffer" className="input" type="number" min="0" max="200" step="1" value={form.boundary_buffer_m}
            onChange={(event) => setForm((current) => ({ ...current, boundary_buffer_m: event.target.value }))} required />
        </Field>
        <label className="row">
          <input type="checkbox" checked={form.is_active} onChange={(event) => setForm((current) => ({ ...current, is_active: event.target.checked }))} />
          <span>Active office</span>
        </label>
        <MapPreview boundary={hasAllCorners ? form.boundary : undefined} height={220} />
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
