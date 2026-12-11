import { useRef, useState } from 'react'
import { Download, Pencil, RefreshCw, Trash2, UserPlus, Upload } from 'lucide-react'
import { api, downloadFile, errorMessage } from '../../api/client'
import { useAuth } from '../../auth/AuthContext'
import { useApi } from '../../hooks/useApi'
import { useToast } from '../../components/Toast'
import Avatar from '../../components/Avatar'
import { formatDate } from '../../utils/format'
import { Alert, Button, Card, Field, Loadable, Modal, PageHead, StatusChip } from '../../components/ui'

const emptyPerson = {
  email: '', full_name: '', role: 'EMPLOYEE', designation: '', department_id: '', manager_id: '',
  joining_date: '', birth_date: '', phone: '',
}

export default function Employees() {
  const { isSuperAdmin } = useAuth()
  const toast = useToast()
  const people = useApi('/employees', { params: { include_inactive: true } })
  const departments = useApi('/departments')
  const registrations = useApi('/auth/registrations/pending')
  const [creating, setCreating] = useState(false)
  const [editing, setEditing] = useState(null)
  const [departmentModal, setDepartmentModal] = useState(false)
  const [departmentEditing, setDepartmentEditing] = useState(null)
  const [departmentName, setDepartmentName] = useState('')
  const [rejecting, setRejecting] = useState(null)
  const [rejectionReason, setRejectionReason] = useState('')
  const [form, setForm] = useState(emptyPerson)
  const [created, setCreated] = useState(null)
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)
  const importRef = useRef(null)
  const set = (key) => (event) => setForm((old) => ({ ...old, [key]: event.target.value }))

  const reload = () => { people.reload(); departments.reload(); registrations.reload() }
  const openCreate = () => { setForm(emptyPerson); setCreated(null); setError(null); setCreating(true) }
  const openEdit = async (person) => {
    setError(null)
    try {
      const { data } = await api.get(`/employees/${person.id}`)
      const details = data.details
      setForm({
        full_name: person.full_name || '', role: person.role, designation: person.designation || '',
        department_id: details?.department_id || '', manager_id: person.manager_id || '',
        joining_date: details?.joining_date || '', birth_date: details?.birth_date || '',
        phone: details?.phone || '', is_active: person.is_active,
      })
      setEditing(person)
    } catch (e) { setError(errorMessage(e)) }
  }

  const submitCreate = async (event) => {
    event.preventDefault()
    setBusy(true); setError(null)
    try {
      const body = { ...form, department_id: form.department_id ? Number(form.department_id) : null,
        manager_id: form.manager_id ? Number(form.manager_id) : null,
        designation: form.designation || null, joining_date: form.joining_date || null,
        birth_date: form.birth_date || null, phone: form.phone || null }
      const { data } = await api.post('/employees', body)
      setCreated(data)
      if (data.email_sent === false) toast(`Employee created, but the welcome email was not sent: ${data.email_error}`, 'error')
      else if (data.email_sent) toast('Employee created and welcome email sent')
      else toast('Employee created')
      reload()
    } catch (e) { setError(errorMessage(e)) } finally { setBusy(false) }
  }

  const submitEdit = async (event) => {
    event.preventDefault()
    setBusy(true); setError(null)
    try {
      const body = { ...form,
        department_id: form.department_id === '' ? null : Number(form.department_id),
        manager_id: form.manager_id === '' ? null : Number(form.manager_id),
        designation: form.designation || null, joining_date: form.joining_date || null,
        birth_date: form.birth_date || null, phone: form.phone || null }
      await api.put(`/employees/${editing.id}`, body)
      toast('Employee updated')
      setEditing(null)
      reload()
    } catch (e) { setError(errorMessage(e)) } finally { setBusy(false) }
  }

  const resetPassword = async (person) => {
    try {
      const { data } = await api.post(`/employees/${person.id}/reset-password`)
      setCreated({ ...data, email: person.email, reset: true })
      setEditing(null)
      setCreating(true)
    } catch (e) { toast(errorMessage(e), 'error') }
  }

  const importCsv = async (event) => {
    const file = event.target.files[0]
    if (!file) return
    const fd = new FormData(); fd.append('file', file)
    setBusy(true); setError(null)
    try {
      const { data } = await api.post('/employees/import', fd)
      toast(`${data.created} created, ${data.updated} updated, ${data.errors} errors`)
      setCreated({ import: true, rows: data.rows })
      reload()
    } catch (e) { setError(errorMessage(e)) } finally { setBusy(false); event.target.value = '' }
  }

  const saveDepartment = async () => {
    setBusy(true); setError(null)
    try {
      if (departmentEditing) await api.put(`/departments/${departmentEditing.id}`, { name: departmentName })
      else await api.post('/departments', { name: departmentName })
      setDepartmentName(''); setDepartmentEditing(null); setDepartmentModal(false)
      departments.reload(); toast(departmentEditing ? 'Department updated' : 'Department added')
    }
    catch (e) { setError(errorMessage(e)) } finally { setBusy(false) }
  }

  const deleteDepartment = async (department) => {
    if (!window.confirm(`Delete the ${department.name} department?`)) return
    try { await api.delete(`/departments/${department.id}`); departments.reload(); toast('Department deleted') }
    catch (e) { toast(errorMessage(e), 'error') }
  }

  const approveRegistration = async (registration) => {
    setBusy(true); setError(null)
    try {
      await api.post(`/auth/registrations/${registration.id}/approve`)
      registrations.reload()
      people.reload()
      toast(`Approved ${registration.email}`)
    } catch (e) { setError(errorMessage(e)) } finally { setBusy(false) }
  }

  const rejectRegistration = async (event) => {
    event.preventDefault()
    if (!rejecting) return
    setBusy(true); setError(null)
    try {
      await api.post(`/auth/registrations/${rejecting.id}/reject`, { reason: rejectionReason.trim() })
      registrations.reload()
      setRejecting(null)
      setRejectionReason('')
      toast(`Rejected ${rejecting.email}`)
    } catch (e) { setError(errorMessage(e)) } finally { setBusy(false) }
  }

  const downloadImportPasswords = (rows) => {
    const csvCell = (value) => `"${String(value ?? '').replace(/"/g, '""')}"`
    const lines = [['email', 'temporary_password'], ...rows.filter((row) => row.temporary_password)
      .map((row) => [row.email, row.temporary_password])]
    const blob = new Blob([lines.map((line) => line.map(csvCell).join(',')).join('\r\n')], { type: 'text/csv;charset=utf-8' })
    const href = URL.createObjectURL(blob)
    const anchor = document.createElement('a')
    anchor.href = href
    anchor.download = 'employee_temporary_passwords.csv'
    document.body.appendChild(anchor)
    anchor.click()
    anchor.remove()
    setTimeout(() => URL.revokeObjectURL(href), 10_000)
  }

  return (
    <div className="stack">
      <PageHead title="Employees" subtitle="Create people, maintain reporting lines and manage access.">
        <Button variant="secondary" onClick={() => downloadFile('/employees/import/template', null, 'employees_template.csv')}><Download size={18} /> CSV template</Button>
        <input ref={importRef} type="file" accept=".csv,text/csv" hidden onChange={importCsv} />
        <Button variant="secondary" onClick={() => importRef.current.click()}><Upload size={18} /> Import CSV</Button>
        <Button onClick={openCreate}><UserPlus size={18} /> Add employee</Button>
      </PageHead>
      {error && <Alert tone="danger">{error}</Alert>}
      <Card title="Registration requests" action={registrations.data?.length ? <span className="count">{registrations.data.length}</span> : null}>
        <Loadable {...registrations}>
          {registrations.data?.length ? (
            <div className="list">
              {registrations.data.map((registration) => (
                <div className="list-item" key={registration.id}>
                  <Avatar person={{ id: registration.id, full_name: registration.full_name, has_photo: registration.has_photo }} size="lg" />
                  <div className="grow">
                    <div className="bold">{registration.full_name}</div>
                    <div className="tiny muted">{registration.email} · {registration.requested_role.replace('_', ' ')}</div>
                    <div className="registration-details small">
                      <span><span className="muted">Birth date:</span> {formatDate(registration.birth_date, { year: 'numeric' })}</span>
                      <span><span className="muted">Phone:</span> {registration.phone ? <a href={`tel:${registration.phone}`}>{registration.phone}</a> : '—'}</span>
                      <span><span className="muted">Photo:</span> {registration.has_photo ? 'Uploaded' : 'Not provided'}</span>
                      <span><span className="muted">Requested:</span> {formatDate(registration.created_at, { year: 'numeric' })}</span>
                    </div>
                  </div>
                  <div className="row wrap">
                    <Button size="sm" onClick={() => approveRegistration(registration)} loading={busy}>Approve</Button>
                    <Button size="sm" variant="danger" onClick={() => { setRejecting(registration); setRejectionReason('') }}>Reject</Button>
                  </div>
                </div>
              ))}
            </div>
          ) : <p className="small muted">No registrations are waiting for approval.</p>}
        </Loadable>
      </Card>
      {created?.import && (
        <Card title="Import results" action={created.rows.some((row) => row.temporary_password) &&
          <Button size="sm" variant="secondary" onClick={() => downloadImportPasswords(created.rows)}><Download size={16} /> Download temp passwords</Button>}>
          <div className="list">{created.rows.map((row) => <div className="list-item" key={row.row}>
            <div className="grow"><div className="bold small">{row.email}</div>{row.message && <div className="tiny muted">{row.message}</div>}</div>
            {row.status === 'created' && <span className="tiny">{row.email_sent ? 'Welcome email sent' : 'Welcome email not sent'}</span>}
            <StatusChip status={row.status === 'error' ? 'REJECTED' : row.status === 'created' ? 'APPROVED' : 'COMPLETED'} />
            {row.temporary_password && <code>{row.temporary_password}</code>}
          </div>)}</div>
        </Card>
      )}
      <div className="grid-two">
        <Card title="People">
          <Loadable {...people}>
            <div className="list">
              {(people.data || []).map((person) => (
                <button type="button" key={person.id} className="list-item list-item-link" onClick={() => openEdit(person)}
                        style={{ width: '100%', border: 'none', background: 'none', textAlign: 'left', cursor: 'pointer' }}>
                  <div className="grow"><div className="bold">{person.full_name}</div><div className="tiny muted">{person.email} · {person.role}</div></div>
                  <StatusChip status={person.is_active ? 'APPROVED' : 'CANCELLED'} />
                </button>
              ))}
            </div>
          </Loadable>
        </Card>
        <Card title="Departments" action={<Button size="sm" variant="secondary" onClick={() => setDepartmentModal(true)}>Add</Button>}>
          <Loadable {...departments}><div className="list">{(departments.data || []).map((dept) =>
            <div className="list-item" key={dept.id}>
              <div className="grow"><div className="bold">{dept.name}</div><span className="tiny muted">{dept.headcount} people</span></div>
              <button type="button" className="icon-btn" aria-label={`Edit ${dept.name}`} onClick={() => { setDepartmentEditing(dept); setDepartmentName(dept.name); setDepartmentModal(true) }}><Pencil size={16} /></button>
              <button type="button" className="icon-btn" aria-label={`Delete ${dept.name}`} onClick={() => deleteDepartment(dept)}><Trash2 size={16} /></button>
            </div>)}</div></Loadable>
        </Card>
      </div>

      <Modal open={creating} onClose={() => setCreating(false)} title="Add employee">
        {created && !created.import ? (
          <div className="stack">
            {created.email_sent
              ? <Alert tone="success">{created.reset ? 'Password reset and welcome email sent.' : 'Employee created and welcome email sent.'}</Alert>
              : <Alert tone="warning">{created.email_error || 'The account is ready, but the welcome email was not sent. Share this temporary password securely.'}</Alert>}
            <Card><div className="small muted">{created.email}</div><code style={{ fontSize: 18 }}>{created.temporary_password}</code></Card>
            <Button onClick={() => setCreating(false)}>Done</Button></div>
        ) : (
          <form className="stack" onSubmit={submitCreate}>
            {error && <Alert tone="danger">{error}</Alert>}
            <Field label="Full name"><input className="input" value={form.full_name} onChange={set('full_name')} required /></Field>
            <Field label="Work email"><input className="input" type="email" value={form.email} onChange={set('email')} required /></Field>
            <div className="grid-two">
              <Field label="Role"><select className="input" value={form.role} onChange={set('role')}><option>EMPLOYEE</option><option>MANAGER</option>{isSuperAdmin && <><option>HR_ADMIN</option><option>SUPER_ADMIN</option></>}</select></Field>
              <Field label="Designation"><input className="input" value={form.designation} onChange={set('designation')} /></Field>
              <Field label="Department"><select className="input" value={form.department_id} onChange={set('department_id')}><option value="">No department</option>{(departments.data || []).map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}</select></Field>
              <Field label="Manager"><select className="input" value={form.manager_id} onChange={set('manager_id')}><option value="">No manager</option>{(people.data || []).filter((p) => p.is_active).map((p) => <option key={p.id} value={p.id}>{p.full_name}</option>)}</select></Field>
              <Field label="Joining date"><input className="input" type="date" value={form.joining_date} onChange={set('joining_date')} /></Field>
              <Field label="Birth date (optional)"><input className="input" type="date" value={form.birth_date} onChange={set('birth_date')} /></Field>
              <Field label="Phone"><input className="input" value={form.phone} onChange={set('phone')} /></Field>
            </div>
            <Button type="submit" block loading={busy}>Create employee</Button>
          </form>
        )}
      </Modal>

      <Modal open={Boolean(editing)} onClose={() => setEditing(null)} title={editing?.full_name || 'Edit employee'}>
        {editing && <form className="stack" onSubmit={submitEdit}>
          {error && <Alert tone="danger">{error}</Alert>}
          <Field label="Full name"><input className="input" value={form.full_name} onChange={set('full_name')} required /></Field>
          <div className="grid-two">
            <Field label="Role"><select className="input" value={form.role} onChange={set('role')}><option>EMPLOYEE</option><option>MANAGER</option>{isSuperAdmin && <><option>HR_ADMIN</option><option>SUPER_ADMIN</option></>}</select></Field>
            <Field label="Designation"><input className="input" value={form.designation} onChange={set('designation')} /></Field>
            <Field label="Department"><select className="input" value={form.department_id || ''} onChange={set('department_id')}><option value="">No department</option>{(departments.data || []).map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}</select></Field>
            <Field label="Manager"><select className="input" value={form.manager_id || ''} onChange={set('manager_id')}><option value="">No manager</option>{(people.data || []).filter((p) => p.id !== editing.id && p.is_active).map((p) => <option key={p.id} value={p.id}>{p.full_name}</option>)}</select></Field>
            <Field label="Joining date"><input className="input" type="date" value={form.joining_date || ''} onChange={set('joining_date')} /></Field>
            <Field label="Birth date (optional)"><input className="input" type="date" value={form.birth_date || ''} onChange={set('birth_date')} /></Field>
            <Field label="Phone"><input className="input" value={form.phone || ''} onChange={set('phone')} /></Field>
          </div>
          <Field label="Active"><select className="input" value={String(form.is_active)} onChange={(e) => setForm((old) => ({ ...old, is_active: e.target.value === 'true' }))}><option value="true">Active</option><option value="false">Inactive</option></select></Field>
          <div className="row wrap"><Button type="submit" loading={busy}>Save changes</Button><Button type="button" variant="secondary" onClick={() => resetPassword(editing)}><RefreshCw size={18} /> Reset password</Button></div>
        </form>}
      </Modal>

      <Modal open={departmentModal} onClose={() => { setDepartmentModal(false); setDepartmentEditing(null); setDepartmentName('') }} title={departmentEditing ? 'Edit department' : 'Add department'}>
        <div className="stack"><Field label="Department name"><input className="input" value={departmentName} onChange={(e) => setDepartmentName(e.target.value)} /></Field><Button onClick={saveDepartment} loading={busy} disabled={departmentName.length < 2}>{departmentEditing ? 'Save department' : 'Add department'}</Button></div>
      </Modal>

      <Modal open={Boolean(rejecting)} onClose={() => { setRejecting(null); setRejectionReason('') }} title="Reject registration">
        <form className="stack" onSubmit={rejectRegistration}>
          <p className="small muted">Add a brief reason for rejecting {rejecting?.email}.</p>
          <Field label="Reason">
            <textarea className="input" rows="3" value={rejectionReason}
              onChange={(event) => setRejectionReason(event.target.value)} required minLength={2} maxLength={500} />
          </Field>
          <Button type="submit" variant="danger" loading={busy} disabled={rejectionReason.trim().length < 2}>Reject registration</Button>
        </form>
      </Modal>
    </div>
  )
}
