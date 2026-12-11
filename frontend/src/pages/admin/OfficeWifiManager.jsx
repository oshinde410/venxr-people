import { useEffect, useState } from 'react'
import { Trash2, Wifi } from 'lucide-react'
import { api, errorMessage } from '../../api/client'
import { Alert, Button, Card, Field, Loadable } from '../../components/ui'
import { useToast } from '../../components/Toast'

export default function OfficeWifiManager({ offices }) {
  const toast = useToast()
  const [officeId, setOfficeId] = useState('')
  const [threshold, setThreshold] = useState('-70')
  const [form, setForm] = useState({ ssid: '', bssid: '' })
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)
  const office = offices.data?.find((item) => String(item.id) === officeId)

  useEffect(() => {
    if (!offices.data?.length) return
    if (!offices.data.some((item) => String(item.id) === officeId)) {
      setOfficeId(String(offices.data[0].id))
    }
  }, [offices.data, officeId])

  useEffect(() => {
    if (office) setThreshold(String(office.wifi_min_rssi ?? -70))
  }, [office?.id, office?.wifi_min_rssi])

  const saveThreshold = async (event) => {
    event.preventDefault()
    setBusy(true); setError(null)
    try {
      const { data } = await api.put(`/offices/${office.id}/wifi-settings`, { wifi_min_rssi: Number(threshold) })
      offices.setData((items) => items.map((item) => item.id === office.id ? { ...item, ...data } : item))
      toast('Office Wi-Fi signal threshold updated')
    } catch (e) { setError(errorMessage(e)) } finally { setBusy(false) }
  }

  const addAccessPoint = async (event) => {
    event.preventDefault()
    if (!office) return
    setBusy(true); setError(null)
    try {
      const { data } = await api.post(`/offices/${office.id}/networks`, form)
      offices.setData((items) => items.map((item) => item.id === office.id
        ? { ...item, networks: [...item.networks, data] }
        : item))
      setForm({ ssid: '', bssid: '' })
      toast('Authorized Wi-Fi access point added')
    } catch (e) { setError(errorMessage(e)) } finally { setBusy(false) }
  }

  const removeAccessPoint = async (network) => {
    if (!office || !window.confirm(`Remove "${network.ssid}" (${network.bssid})?`)) return
    setError(null)
    try {
      await api.delete(`/offices/${office.id}/networks/${network.id}`)
      offices.setData((items) => items.map((item) => item.id === office.id
        ? { ...item, networks: item.networks.filter((entry) => entry.id !== network.id) }
        : item))
      toast('Authorized Wi-Fi access point removed')
    } catch (e) { setError(errorMessage(e)) }
  }

  return (
    <Card title="Office Wi-Fi">
      <p className="small muted">
        HR can register office access points and set the minimum signal strength. Android check-ins are verified
        against these values by the server; browser-only PWA check-ins continue to use GPS.
      </p>
      {error && <Alert tone="danger">{error}</Alert>}
      <Loadable {...offices}>
        {offices.data?.length ? (
          <div className="stack">
            <Field label="Office" htmlFor="wifi-office">
              <select id="wifi-office" className="input" value={officeId} onChange={(event) => setOfficeId(event.target.value)}>
                {offices.data.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
              </select>
            </Field>
            {office && (
              <>
                <form className="row wrap" onSubmit={saveThreshold}>
                  <Field label="Minimum signal (dBm)" htmlFor="wifi-threshold"
                    hint="Default −70. For example, −65 requires a stronger signal than −75.">
                    <input id="wifi-threshold" className="input" type="number" min="-90" max="-30"
                      value={threshold} onChange={(event) => setThreshold(event.target.value)} required />
                  </Field>
                  <Button type="submit" variant="secondary" loading={busy}
                    disabled={Number(threshold) < -90 || Number(threshold) > -30}>Save threshold</Button>
                </form>
                <div className="list">
                  {office.networks?.length ? office.networks.map((network) => (
                    <div className="list-item" key={network.id}>
                      <Wifi size={18} />
                      <div className="grow">
                        <div className="bold small">{network.ssid}</div>
                        <div className="tiny muted">{network.bssid}</div>
                      </div>
                      <button type="button" className="icon-btn" aria-label={`Remove ${network.ssid}`}
                        onClick={() => removeAccessPoint(network)}><Trash2 size={16} /></button>
                    </div>
                  )) : <p className="small muted">No authorized access points for this office yet.</p>}
                </div>
                <form className="grid-two" onSubmit={addAccessPoint}>
                  <Field label="Wi-Fi name (SSID)" htmlFor="hr-wifi-ssid">
                    <input id="hr-wifi-ssid" className="input" maxLength={32} value={form.ssid}
                      onChange={(event) => setForm((old) => ({ ...old, ssid: event.target.value }))} required />
                  </Field>
                  <Field label="Access point BSSID" htmlFor="hr-wifi-bssid">
                    <input id="hr-wifi-bssid" className="input" maxLength={17} value={form.bssid}
                      onChange={(event) => setForm((old) => ({ ...old, bssid: event.target.value }))} required />
                  </Field>
                  <div><Button type="submit" loading={busy} disabled={!form.ssid || !form.bssid.trim()}>Add access point</Button></div>
                </form>
              </>
            )}
          </div>
        ) : <p className="small muted">No offices are configured yet. Ask a Super-admin to add an office first.</p>}
      </Loadable>
    </Card>
  )
}
