import { useState } from 'react'
import { api, errorMessage } from '../../api/client'
import { useApi } from '../../hooks/useApi'
import { useToast } from '../../components/Toast'
import { Alert, Button, Card, Field, Loadable, Modal, PageHead, StatusChip } from '../../components/ui'

const emptyType = { code: '', name: '', annual_quota: 12, allow_half_day: true, is_active: true }

export default function LeaveSetup() {
  const toast = useToast()
  const types = useApi('/leave/types')
  const people = useApi('/employees', { params: { include_inactive: false } })
  const [modal, setModal] = useState(false)
  const [editing, setEditing] = useState(null)
  const [form, setForm] = useState(emptyType)
  const [selected, setSelected] = useState(null)
  const balances = useApi(selected ? `/leave/balances/${selected.id}` : null)
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)
  const set = (key) => (event) => setForm((old) => ({ ...old, [key]: event.target.value }))

  const openCreate = () => { setEditing(null); setForm(emptyType); setModal(true); setError(null) }
  const openEdit = (type) => { setEditing(type); setForm({ ...type, annual_quota: String(type.annual_quota) }); setModal(true); setError(null) }

  const saveType = async (event) => {
    event.preventDefault(); setBusy(true); setError(null)
    try {
      const body = { ...form, annual_quota: Number(form.annual_quota), allow_half_day: Boolean(form.allow_half_day), is_active: Boolean(form.is_active) }
      if (editing) await api.put(`/leave/types/${editing.id}`, body)
      else await api.post('/leave/types', body)
      toast(editing ? 'Leave type updated' : 'Leave type created')
      setModal(false); types.reload()
    } catch (e) { setError(errorMessage(e)) } finally { setBusy(false) }
  }

  const setAllocated = async (leaveType, allocated) => {
    if (!selected) return
    setBusy(true)
    try {
      await api.put(`/leave/balances/${selected.id}/${leaveType.leave_type.id}`, { allocated: Number(allocated) })
      balances.reload(); toast('Balance updated')
    } catch (e) { toast(errorMessage(e), 'error') } finally { setBusy(false) }
  }

  return (
    <div className="stack">
      <PageHead title="Leave setup" subtitle="Configure leave types and annual balances.">
        <Button onClick={openCreate}>Add leave type</Button>
      </PageHead>
      {error && <Alert tone="danger">{error}</Alert>}
      <Card title="Leave types">
        <Loadable {...types}>
          <div className="list">{(types.data || []).map((type) => (
            <button type="button" key={type.id} className="list-item list-item-link" onClick={() => openEdit(type)}
                    style={{ width: '100%', border: 'none', background: 'none', textAlign: 'left', cursor: 'pointer' }}>
              <div className="grow"><div className="bold">{type.name} <span className="tiny muted">{type.code}</span></div><div className="tiny muted">{type.annual_quota} days · {type.allow_half_day ? 'Half-days allowed' : 'Full days only'}</div></div>
              <StatusChip status={type.is_active ? 'APPROVED' : 'CANCELLED'} />
            </button>
          ))}</div>
        </Loadable>
      </Card>
      <div className="grid-two">
        <Card title="Employee">
          <Loadable {...people}>
            <div className="list">{(people.data || []).map((person) =>
              <button type="button" key={person.id} className="list-item list-item-link" onClick={() => setSelected(person)}
                      style={{ width: '100%', border: 'none', background: selected?.id === person.id ? 'var(--lavender)' : 'none', textAlign: 'left', cursor: 'pointer' }}>
                <div className="grow"><div className="bold small">{person.full_name}</div><div className="tiny muted">{person.email}</div></div>
              </button>)}</div>
          </Loadable>
        </Card>
        <Card title={selected ? `Balances · ${selected.full_name}` : 'Select an employee'}>
          {selected ? <Loadable {...balances}>
            <div className="stack">
              {(balances.data || []).map((balance) => (
                <div className="list-item" key={balance.leave_type.id}>
                  <div className="grow"><div className="bold small">{balance.leave_type.name}</div><div className="tiny muted">Used {balance.used} · Pending {balance.pending} · Available {balance.available}</div></div>
                  <input className="input" style={{ width: 90 }} type="number" min="0" step="0.5" defaultValue={balance.allocated}
                         onBlur={(event) => setAllocated(balance, event.target.value)} aria-label={`${balance.leave_type.name} allocated days`} />
                </div>
              ))}
            </div>
          </Loadable> : <p className="muted small">Choose a person to set allocations.</p>}
        </Card>
      </div>

      <Modal open={modal} onClose={() => setModal(false)} title={editing ? 'Edit leave type' : 'Add leave type'}>
        <form className="stack" onSubmit={saveType}>
          {error && <Alert tone="danger">{error}</Alert>}
          <div className="grid-two">
            <Field label="Code"><input className="input" value={form.code} onChange={set('code')} disabled={Boolean(editing)} required /></Field>
            <Field label="Name"><input className="input" value={form.name} onChange={set('name')} required /></Field>
            <Field label="Annual quota (days)"><input className="input" type="number" min="0" max="365" step="0.5" value={form.annual_quota} onChange={set('annual_quota')} required /></Field>
            <Field label="Half-day leave"><select className="input" value={String(form.allow_half_day)} onChange={(e) => setForm((old) => ({ ...old, allow_half_day: e.target.value === 'true' }))}><option value="true">Allowed</option><option value="false">Not allowed</option></select></Field>
          </div>
          <Field label="Status"><select className="input" value={String(form.is_active)} onChange={(e) => setForm((old) => ({ ...old, is_active: e.target.value === 'true' }))}><option value="true">Active</option><option value="false">Inactive</option></select></Field>
          <Button type="submit" block loading={busy}>{editing ? 'Save leave type' : 'Create leave type'}</Button>
        </form>
      </Modal>
    </div>
  )
}
