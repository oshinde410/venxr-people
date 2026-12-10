import { useMemo, useState } from 'react'
import { Laptop, Plus } from 'lucide-react'
import { api, errorMessage } from '../api/client'
import { useApi } from '../hooks/useApi'
import { Alert, Button, Card, Empty, Field, Loadable, Modal, PageHead, StatusChip } from '../components/ui'
import { useToast } from '../components/Toast'
import { formatDate, todayISO, toISODate } from '../utils/format'

function upcomingWorkdays(count, holidays) {
  const days = []
  const d = new Date()
  while (days.length < count) {
    const iso = toISODate(d)
    if (d.getDay() !== 0 && d.getDay() !== 6 && !holidays.has(iso)) days.push(iso)
    d.setDate(d.getDate() + 1)
  }
  return days
}

function RequestWfh({ onClose, onDone }) {
  const toast = useToast()
  const holidaysApi = useApi('/holidays')
  const holidays = useMemo(() => new Set((holidaysApi.data || []).map((h) => h.date)), [holidaysApi.data])
  const choices = useMemo(() => upcomingWorkdays(15, holidays), [holidays])
  const [selected, setSelected] = useState(new Set())
  const [extra, setExtra] = useState('')
  const [reason, setReason] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)

  const toggle = (iso) => setSelected((s) => {
    const next = new Set(s)
    if (next.has(iso)) next.delete(iso)
    else next.add(iso)
    return next
  })

  const submit = async () => {
    setBusy(true)
    setError(null)
    try {
      await api.post('/wfh/requests', { dates: [...selected].sort(), reason })
      toast('WFH request sent to your manager')
      onDone()
    } catch (e) {
      setError(errorMessage(e))
    } finally {
      setBusy(false)
    }
  }

  const allDates = [...new Set([...choices, ...selected])].sort()

  return (
    <Modal open onClose={onClose} title="Request work from home">
      <div className="stack">
        <div>
          <span className="label">Pick one or more days</span>
          <div className="row wrap mt1" role="group" aria-label="Dates">
            {allDates.map((iso) => (
              <button key={iso} type="button" className={`btn btn-sm ${selected.has(iso) ? 'btn-primary' : 'btn-secondary'}`}
                      aria-pressed={selected.has(iso)} onClick={() => toggle(iso)}>
                {formatDate(iso, { weekday: 'short' })}
              </button>
            ))}
          </div>
        </div>
        <Field label="Another date" htmlFor="xd">
          <div className="row">
            <input id="xd" className="input" type="date" min={todayISO()} value={extra} onChange={(e) => setExtra(e.target.value)} />
            <Button variant="secondary" disabled={!extra} onClick={() => { toggle(extra); setExtra('') }}>Add</Button>
          </div>
        </Field>
        <Field label="Reason" htmlFor="wr">
          <textarea id="wr" className="textarea" value={reason} onChange={(e) => setReason(e.target.value)} placeholder="e.g. Plumber visit in the morning" />
        </Field>
        <Alert>On approved days you can check in from anywhere. You still need to check in and out.</Alert>
        {error && <Alert tone="danger">{error}</Alert>}
        <Button size="lg" block loading={busy} disabled={!selected.size || reason.trim().length < 3} onClick={submit}>
          Request {selected.size || ''} day{selected.size === 1 ? '' : 's'}
        </Button>
      </div>
    </Modal>
  )
}

export default function Wfh() {
  const toast = useToast()
  const [open, setOpen] = useState(false)
  const requests = useApi('/wfh/requests/me')
  const today = todayISO()

  const cancel = async (r) => {
    if (!window.confirm('Cancel this WFH request?')) return
    try {
      await api.post(`/wfh/requests/${r.id}/cancel`)
      toast('WFH request cancelled')
      requests.reload()
    } catch (e) { toast(errorMessage(e), 'error') }
  }

  return (
    <div className="stack">
      <PageHead title="Work from home" subtitle="Approved WFH lets you check in from anywhere on those days.">
        <Button onClick={() => setOpen(true)}><Plus size={18} /> Request WFH</Button>
      </PageHead>
      <Card title="My WFH requests">
        <Loadable {...requests}>
          {requests.data?.length ? (
            <div className="list">
              {requests.data.map((r) => (
                <div className="list-item" key={r.id} style={{ alignItems: 'flex-start' }}>
                  <div className="grow">
                    <div className="bold">{r.dates.map((d) => formatDate(d, { weekday: 'short' })).join(', ')}</div>
                    <div className="small muted">{r.reason}</div>
                    {r.decision_comment && <div className="small mt1">“{r.decision_comment}” — {r.approver?.full_name}</div>}
                  </div>
                  <div className="stack-sm" style={{ alignItems: 'flex-end' }}>
                    <StatusChip status={r.status} />
                    {(r.status === 'PENDING' || (r.status === 'APPROVED' && r.dates.every((d) => d >= today))) && (
                      <Button size="sm" variant="ghost" onClick={() => cancel(r)}>Cancel</Button>
                    )}
                  </div>
                </div>
              ))}
            </div>
          ) : <Empty icon={Laptop} title="No WFH requests yet" />}
        </Loadable>
      </Card>
      {open && <RequestWfh onClose={() => setOpen(false)} onDone={() => { setOpen(false); requests.reload() }} />}
    </div>
  )
}
