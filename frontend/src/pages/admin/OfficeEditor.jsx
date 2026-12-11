import { useEffect, useState } from 'react'
import { LocateFixed, MapPin, Trash2, Wifi } from 'lucide-react'
import { api, errorMessage } from '../../api/client'
import { explainGeoError, useGeolocation } from '../../hooks/useGeolocation'
import { useToast } from '../../components/Toast'
import { Alert, Button, Field, Modal } from '../../components/ui'
import MapPreview from '../../components/MapPreview'

const EMPTY_CORNERS = [['', ''], ['', ''], ['', ''], ['', '']]

function emptyOffice() {
  return {
    name: '', address: '', geofence_type: 'CIRCLE', latitude: '', longitude: '', radius_m: 100,
    boundary: EMPTY_CORNERS, boundary_buffer_m: 20, wifi_min_rssi: -70, is_active: true,
  }
}

function fromOffice(item) {
  if (!item) return emptyOffice()
  return {
    ...emptyOffice(),
    ...item,
    address: item.address || '',
    boundary: item.boundary?.length === 4
      ? item.boundary.map(([lat, lng]) => [String(lat), String(lng)])
      : EMPTY_CORNERS,
  }
}

/** "18.5204, 73.8567" pasted from Google Maps -> [lat, lng]; otherwise null. */
function parsePair(text) {
  const match = String(text).trim().match(/^(-?\d+(?:\.\d+)?)\s*[,\s]\s*(-?\d+(?:\.\d+)?)$/)
  return match ? [match[1], match[2]] : null
}

export default function OfficeEditor({ open, office: initial, onClose, onChanged }) {
  const toast = useToast()
  const geo = useGeolocation()
  const [office, setOffice] = useState(fromOffice(initial))
  const [networks, setNetworks] = useState(initial?.networks || [])
  const [networkForm, setNetworkForm] = useState({ ssid: '', bssid: '' })
  const [locatingCorner, setLocatingCorner] = useState(null)
  const [error, setError] = useState(null)
  const [networkError, setNetworkError] = useState(null)
  const [busy, setBusy] = useState(false)
  const isRectangle = office.geofence_type === 'POLYGON'

  useEffect(() => {
    if (!open) return undefined
    setOffice(fromOffice(initial))
    setNetworks(initial?.networks || [])
    setError(null)
    setNetworkError(null)
  }, [open, initial])

  const set = (key) => (event) => setOffice((old) => ({ ...old, [key]: event.target.value }))

  const setCorner = (index, part, value) => {
    const pair = part === 0 ? parsePair(value) : null
    setOffice((old) => ({
      ...old,
      boundary: old.boundary.map((corner, i) => {
        if (i !== index) return corner
        if (pair) return pair
        return part === 0 ? [value, corner[1]] : [corner[0], value]
      }),
    }))
  }

  const locate = async (cornerIndex = null) => {
    setError(null)
    setLocatingCorner(cornerIndex)
    try {
      const fix = await geo.locate()
      if (cornerIndex === null) {
        setOffice((old) => ({ ...old, latitude: fix.latitude, longitude: fix.longitude }))
      } else {
        setOffice((old) => ({
          ...old,
          boundary: old.boundary.map((corner, i) => (i === cornerIndex ? [String(fix.latitude), String(fix.longitude)] : corner)),
        }))
      }
      if (fix.accuracy_m > 25) {
        toast(`Location is only accurate to ±${Math.round(fix.accuracy_m)} m. Stand outdoors for a better fix.`)
      }
    } catch (e) {
      setError(explainGeoError(e.code))
    } finally {
      setLocatingCorner(null)
      geo.reset()
    }
  }

  const save = async (event) => {
    event.preventDefault()
    setBusy(true); setError(null)
    try {
      const body = {
        name: office.name,
        address: office.address || null,
        geofence_type: office.geofence_type,
        is_active: office.is_active,
        radius_m: Number(office.radius_m) || 100,
        boundary_buffer_m: Number(office.boundary_buffer_m) || 0,
        wifi_min_rssi: Number(office.wifi_min_rssi),
      }
      if (isRectangle) {
        body.boundary = office.boundary.map(([lat, lng]) => [Number(lat), Number(lng)])
      } else {
        body.latitude = Number(office.latitude)
        body.longitude = Number(office.longitude)
      }
      if (initial?.id) await api.put(`/offices/${initial.id}`, body)
      else await api.post('/offices', body)
      toast(initial?.id ? 'Office updated' : 'Office added')
      onChanged?.()
      onClose()
    } catch (e) { setError(errorMessage(e)) } finally { setBusy(false) }
  }

  const addNetwork = async () => {
    setBusy(true); setNetworkError(null)
    try {
      const { data } = await api.post(`/offices/${initial.id}/networks`, networkForm)
      setNetworks((old) => [...old, data])
      setNetworkForm({ ssid: '', bssid: '' })
      toast('Office Wi-Fi access point added')
      onChanged?.()
    } catch (e) { setNetworkError(errorMessage(e)) } finally { setBusy(false) }
  }

  const removeNetwork = async (network) => {
    if (!window.confirm(`Remove "${network.ssid}" (${network.bssid})? Phones on it will no longer count as inside the office.`)) return
    setNetworkError(null)
    try {
      await api.delete(`/offices/${initial.id}/networks/${network.id}`)
      setNetworks((old) => old.filter((item) => item.id !== network.id))
      toast('Office Wi-Fi access point removed')
      onChanged?.()
    } catch (e) { setNetworkError(errorMessage(e)) }
  }

  const cornersFilled = office.boundary.every(([lat, lng]) => lat !== '' && lng !== '')
  const canSave = office.name.trim().length >= 2
    && (isRectangle ? cornersFilled : office.latitude !== '' && office.longitude !== '')

  return (
    <Modal open={open} onClose={onClose} title={initial?.id ? 'Edit office' : 'Add office'}>
      <form className="stack" onSubmit={save}>
        {error && <Alert tone="danger">{error}</Alert>}
        <Field label="Office name" htmlFor="office-name">
          <input id="office-name" className="input" value={office.name} onChange={set('name')} required />
        </Field>
        <Field label="Address" htmlFor="office-address">
          <input id="office-address" className="input" value={office.address} onChange={set('address')} />
        </Field>

        <div className="stack-sm">
          <span className="label">Geofence shape</span>
          <div className="segmented" role="group" aria-label="Geofence shape">
            {[['POLYGON', 'Rectangle (4 corners)'], ['CIRCLE', 'Circle (centre + radius)']].map(([value, label]) => (
              <button key={value} type="button" aria-pressed={office.geofence_type === value}
                onClick={() => setOffice((old) => ({ ...old, geofence_type: value }))}>{label}</button>
            ))}
          </div>
        </div>

        {isRectangle ? (
          <div className="stack-sm">
            <span className="tiny muted">
              Enter the 4 corners of the office in any order. Tip: paste "latitude, longitude" from Google Maps into a
              latitude box, or stand at each corner and tap the locate button.
            </span>
            {office.boundary.map(([lat, lng], index) => (
              <div className="office-corner" key={index}>
                <span className="office-corner-label">Corner {index + 1}</span>
                <input className="input" aria-label={`Corner ${index + 1} latitude`} placeholder="Latitude"
                  inputMode="decimal" value={lat} onChange={(e) => setCorner(index, 0, e.target.value)} />
                <input className="input" aria-label={`Corner ${index + 1} longitude`} placeholder="Longitude"
                  inputMode="decimal" value={lng} onChange={(e) => setCorner(index, 1, e.target.value)} />
                <button type="button" className="icon-btn" aria-label={`Use my location for corner ${index + 1}`}
                  onClick={() => locate(index)} disabled={geo.status === 'locating'}>
                  <LocateFixed size={18} className={locatingCorner === index ? 'spinner' : undefined} />
                </button>
              </div>
            ))}
            <Field label="Edge tolerance (metres)" htmlFor="office-buffer"
              hint="Phone GPS indoors is often off by 10–30 m. People this close to the outline still count as inside.">
              <input id="office-buffer" className="input" type="number" min="0" max="200" value={office.boundary_buffer_m}
                onChange={set('boundary_buffer_m')} />
            </Field>
          </div>
        ) : (
          <>
            <div className="grid-two">
              <Field label="Latitude" htmlFor="office-lat">
                <input id="office-lat" className="input" type="number" step="any" value={office.latitude} onChange={set('latitude')} required />
              </Field>
              <Field label="Longitude" htmlFor="office-lng">
                <input id="office-lng" className="input" type="number" step="any" value={office.longitude} onChange={set('longitude')} required />
              </Field>
            </div>
            <Field label="Check-in radius (metres)" htmlFor="office-radius">
              <input id="office-radius" className="input" type="number" min="20" max="5000" value={office.radius_m} onChange={set('radius_m')} />
            </Field>
            <Button type="button" variant="secondary" onClick={() => locate(null)} loading={geo.status === 'locating' && locatingCorner === null}>
              <MapPin size={18} /> Use my current location as the centre
            </Button>
          </>
        )}

        <div className="stack-sm">
          <span className="label">Office map and geofence</span>
          {isRectangle
            ? <MapPreview boundary={office.boundary} />
            : <MapPreview latitude={office.latitude} longitude={office.longitude} radius_m={office.radius_m} />}
          <span className="tiny muted">The shape updates as you change the coordinates.</span>
        </div>

        <Field label="Status" htmlFor="office-status">
          <select id="office-status" className="input" value={String(office.is_active)}
            onChange={(e) => setOffice((old) => ({ ...old, is_active: e.target.value === 'true' }))}>
            <option value="true">Active</option><option value="false">Inactive</option>
          </select>
        </Field>
        <Field label="Minimum Wi-Fi signal (dBm)" htmlFor="office-wifi-rssi"
          hint="Default −70 dBm. A stronger (less negative) threshold is stricter.">
          <input id="office-wifi-rssi" className="input" type="number" min="-90" max="-30"
            value={office.wifi_min_rssi} onChange={set('wifi_min_rssi')} />
        </Field>
        <Button type="submit" block loading={busy} disabled={!canSave}>{initial?.id ? 'Save office' : 'Add office'}</Button>
      </form>

      <section className="stack office-networks" aria-labelledby="office-networks-title">
        <div>
          <h3 id="office-networks-title"><Wifi size={18} /> Authorized office Wi-Fi</h3>
          <p className="tiny muted">
            The Android app checks the connected SSID, BSSID, and signal strength against this list. GPS geofencing
            remains available in the PWA. Changes here are saved immediately.
          </p>
        </div>
        {!initial?.id ? (
          <Alert tone="info">Save the office first, then open it again to add its Wi-Fi network.</Alert>
        ) : (
          <>
            {networkError && <Alert tone="danger">{networkError}</Alert>}
            <div className="list">
              {networks.length === 0 && <p className="small muted">No office networks registered yet.</p>}
              {networks.map((network) => (
                <div className="list-item" key={network.id}>
                  <Wifi size={18} />
                  <div className="grow">
                    <div className="bold small">{network.ssid}</div>
                    <div className="tiny muted">{network.bssid}</div>
                  </div>
                  <button type="button" className="icon-btn" aria-label={`Remove ${network.ssid}`} onClick={() => removeNetwork(network)}>
                    <Trash2 size={16} />
                  </button>
                </div>
              ))}
            </div>
            <form className="stack-sm" onSubmit={(event) => {
              event.preventDefault()
              addNetwork()
            }}>
              <span className="label">Add authorized access point</span>
              <div className="grid-two">
                <Field label="Wi-Fi name (SSID)" htmlFor="network-ssid">
                  <input id="network-ssid" className="input" maxLength={32} value={networkForm.ssid}
                    onChange={(e) => setNetworkForm((old) => ({ ...old, ssid: e.target.value }))} required />
                </Field>
                <Field label="Access point BSSID" htmlFor="network-bssid"
                  hint="MAC address printed on the router or shown by a Wi-Fi scanner, e.g. 10:22:33:44:55:66.">
                  <input id="network-bssid" className="input" maxLength={17} value={networkForm.bssid}
                    onChange={(e) => setNetworkForm((old) => ({ ...old, bssid: e.target.value }))} required />
                </Field>
              </div>
              <Button type="submit" variant="secondary" loading={busy}
                disabled={!networkForm.ssid || !networkForm.bssid.trim()}>Add access point</Button>
            </form>
          </>
        )}
      </section>
    </Modal>
  )
}
