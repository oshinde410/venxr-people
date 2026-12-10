import { useEffect, useState } from 'react'
import { CalendarDays, Plus } from 'lucide-react'
import { api, errorMessage } from '../api/client'
import { useApi } from '../hooks/useApi'
import { Alert, Button, Card, Empty, Field, Loadable, Modal, PageHead, Segmented, Stat, StatusChip } from '../components/ui'
import { useToast } from '../components/Toast'
import { formatDays, formatRange, todayISO } from '../utils/format'

function ApplyLeave({ types, balances, onClose, onDone }) {
  const toast = useToast()
  const [form, setForm] = useState({
    leave_type_id: types[0]?.id || '', start_date: todayISO(), end_date: todayISO(),
    duration: 'FULL', half_day_session: 'FIRST_HALF', reason: '',
  })
  const [days, setDays] = useState(null)
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)
  const set = (k, v) => setForm((f) => ({ ...f, [k]: v }))
  const half = form.duration === 'HALF'
  const type = types.find((t) => t.id === Number(form.leave_type_id))
  const balance = balances.find((b) => b.leave_type.id === Number(form.leave_type_id))

  useEffect(() => {
    const end = half ? form.start_date : form.end_date
    if (!form.start_date || !end || end < form.start_date) { setDays(null); return }
    let alive = true
    api.get('/leave/days', { params: { start: form.start_date, end, half_day: half } })
      .then(({ data }) => alive && setDays(Number(data.days)))
      .catch(() => alive && setDays(null))
    return () => { alive = false }
  }, [form.start_date, form.end_date, half])

  const submit = async () => {
    setBusy(true)
    setError(null)
    try {
      await api.post('/leave/requests', {
        leave_type_id: Number(form.leave_type_id), start_date: form.start_date,
        end_date: half ? form.start_date : form.end_date, half_day: half,
        half_day_session: half ? form.half_day_session : null, reason: form.reason,
      })
      toast('Leave request sent to your manager')
      onDone()
    } catch (e) {
      setError(errorMessage(e))
    } finally {
      setBusy(false)
    }
  }

  return (
    <Modal open onClose={onClose} title="Apply for leave">
      <div className="stack">
        <Field label="Leave type" htmlFor="lt">
          <select id="lt" className="select" value={form.leave_type_id} onChange={(e) => set('leave_type_id', e.target.value)}>
            {types.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}
          </select>
        </Field>
        {balance && <p className="small muted">{Number(balance.available)} of {Number(balance.allocated)} days available{Number(balance.pending) ? ` (${Number(balance.pending)} pending)` : ''}.</p>}
        <Segmented label="Duration" value={form.duration} onChange={(v) => set('duration', v)}
                   options={[{ value: 'FULL', label: 'Full day(s)' }, ...(type?.allow_half_day ? [{ value: 'HALF', label: 'Half day' }] : [])]} />
        <div className="grid-2">
          <Field label={half ? 'Date' : 'From'} htmlFor="sd">
            <input id="sd" className="input" type="date" value={form.start_date}
                   onChange={(e) => { set('start_date', e.target.value); if (e.target.value > form.end_date) set('end_date', e.target.value) }} />
          </Field>
          {half ? (
            <Field label="Which half" htmlFor="hs">
              <select id="hs" className="select" value={form.half_day_session} onChange={(e) => set('half_day_session', e.target.value)}>
                <option value="FIRST_HALF">First half (morning)</option>
                <option value="SECOND_HALF">Second half (afternoon)</option>
              </select>
            </Field>
          ) : (
            <Field label="To" htmlFor="ed">
              <input id="ed" className="input" type="date" min={form.start_date} value={form.end_date} onChange={(e) => set('end_date', e.target.value)} />
            </Field>
          )}
        </div>
        {days !== null && (
          <Alert tone={days === 0 ? 'warning' : 'info'}>
            {days === 0 ? 'These dates are all weekends or holidays.' : `This will use ${formatDays(days)} (weekends and holidays are not counted).`}
          </Alert>
        )}
        <Field label="Reason" htmlFor="reason">
          <textarea id="reason" className="textarea" value={form.reason} onChange={(e) => set('reason', e.target.value)} placeholder="A short note for your manager" />
        </Field>
        {error && <Alert tone="danger">{error}</Alert>}
        <Button block size="lg" loading={busy} disabled={!form.reason.trim() || !days} onClick={submit}>Send request</Button>
      </div>
    </Modal>
  )
}

export default function Leave() {
  const toast = useToast()
  const [open, setOpen] = useState(false)
  const types = useApi('/leave/types')
  const balances = useApi('/leave/balances/me')
  const requests = useApi('/leave/requests/me')
  const today = todayISO()

  const cancel = async (r) => {
    if (!window.confirm('Cancel this leave request?')) return
    try {
      await api.post(`/leave/requests/${r.id}/cancel`)
      toast('Leave cancelled')
      requests.reload(); balances.reload()
    } catch (e) { toast(errorMessage(e), 'error') }
  }

  const activeTypes = (types.data || []).filter((t) => t.is_active)

  return (
    <div className="stack">
      <PageHead title="Leave" subtitle="Balances, requests and history.">
        <Button onClick={() => setOpen(true)} disabled={!activeTypes.length}><Plus size={18} /> Apply leave</Button>
      </PageHead>

      <Loadable {...balances}>
        <div className="grid-3">
          {balances.data?.map((b) => (
            <Card key={b.leave_type.id}>
              <Stat value={Number(b.available)} label={`${b.leave_type.name} available`} />
              <p className="tiny muted mt1">{Number(b.used)} used · {Number(b.pending)} pending · {Number(b.allocated)} per year</p>
            </Card>
          ))}
        </div>
      </Loadable>

      <Card title="My requests">
        <Loadable {...requests}>
          {requests.data?.length ? (
            <div className="list">
              {requests.data.map((r) => (
                <div className="list-item" key={r.id} style={{ alignItems: 'flex-start' }}>
                  <div className="grow">
                    <div className="bold">{r.leave_type.name} · {formatDays(r.days)}</div>
                    <div className="small muted">
                      {formatRange(r.start_date, r.end_date)}{r.half_day ? ` (${r.half_day_session === 'FIRST_HALF' ? 'first' : 'second'} half)` : ''}
                    </div>
                    {r.decision_comment && <div className="small mt1">“{r.decision_comment}” — {r.approver?.full_name}</div>}
                  </div>
                  <div className="stack-sm" style={{ alignItems: 'flex-end' }}>
                    <StatusChip status={r.status} />
                    {(r.status === 'PENDING' || (r.status === 'APPROVED' && r.start_date >= today)) && (
                      <Button size="sm" variant="ghost" onClick={() => cancel(r)}>Cancel</Button>
                    )}
                  </div>
                </div>
              ))}
            </div>
          ) : <Empty icon={CalendarDays} title="No leave requests yet" />}
        </Loadable>
      </Card>

      {open && (
        <ApplyLeave types={activeTypes} balances={balances.data || []} onClose={() => setOpen(false)}
                    onDone={() => { setOpen(false); requests.reload(); balances.reload() }} />
      )}
    </div>
  )
}
