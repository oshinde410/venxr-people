import { useRef, useState } from 'react'
import { Camera, Download, Plus, Receipt } from 'lucide-react'
import { api, downloadFile, errorMessage, fetchObjectUrl } from '../api/client'
import { useAuth } from '../auth/AuthContext'
import { useApi } from '../hooks/useApi'
import { Alert, Button, Card, Empty, Field, Loadable, Modal, PageHead, StatusChip, Tabs } from '../components/ui'
import { useToast } from '../components/Toast'
import { formatDate, formatMoney, todayISO } from '../utils/format'

function NewClaim({ categories, onClose, onDone }) {
  const toast = useToast()
  const fileRef = useRef(null)
  const [form, setForm] = useState({ category: categories[0]?.code || 'TRAVEL', amount: '', expense_date: todayISO(), description: '' })
  const [file, setFile] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value })

  const submit = async () => {
    setBusy(true)
    setError(null)
    const fd = new FormData()
    Object.entries(form).forEach(([k, v]) => fd.append(k, v))
    fd.append('receipt', file)
    try {
      await api.post('/expenses', fd)
      toast('Claim submitted to your manager')
      onDone()
    } catch (e) { setError(errorMessage(e)) } finally { setBusy(false) }
  }

  return (
    <Modal open onClose={onClose} title="New expense claim">
      <div className="stack">
        <div className="grid-2">
          <Field label="Category" htmlFor="cat">
            <select id="cat" className="select" value={form.category} onChange={set('category')}>
              {categories.map((c) => <option key={c.code} value={c.code}>{c.label}</option>)}
            </select>
          </Field>
          <Field label="Amount (₹)" htmlFor="amt">
            <input id="amt" className="input" type="number" inputMode="decimal" min="1" step="0.01" value={form.amount} onChange={set('amount')} />
          </Field>
        </div>
        <Field label="Date of expense" htmlFor="ed"><input id="ed" className="input" type="date" max={todayISO()} value={form.expense_date} onChange={set('expense_date')} /></Field>
        <Field label="What was it for?" htmlFor="desc"><textarea id="desc" className="textarea" value={form.description} onChange={set('description')} placeholder="e.g. Cab to client office for workshop" /></Field>
        <div>
          <input ref={fileRef} type="file" accept="image/*,application/pdf" capture="environment" hidden onChange={(e) => setFile(e.target.files[0] || null)} />
          <Button variant="secondary" block onClick={() => fileRef.current.click()}><Camera size={18} /> {file ? 'Change receipt' : 'Add receipt photo or PDF'}</Button>
          {file && <p className="small muted mt1">{file.name} · {(file.size / 1024).toFixed(0)} KB</p>}
          <p className="hint mt1">JPEG, PNG, WEBP, HEIC or PDF up to 5 MB. Only you, your managers and HR can open it.</p>
        </div>
        {error && <Alert tone="danger">{error}</Alert>}
        <Button block size="lg" loading={busy} disabled={!file || !(Number(form.amount) > 0) || form.description.trim().length < 3} onClick={submit}>Submit claim</Button>
      </div>
    </Modal>
  )
}

function Tracker({ status }) {
  const steps = ['SUBMITTED', 'APPROVED', 'PAID']
  if (status === 'REJECTED') return <StatusChip status="REJECTED" />
  const idx = steps.indexOf(status)
  return (
    <div className="row" style={{ gap: 4 }} aria-label={`Status: ${status}`}>
      {steps.map((s, i) => (
        <span key={s} className={`chip ${i <= idx ? (i === idx && s !== 'PAID' ? 'chip-warning' : 'chip-success') : 'chip-neutral'} chip-plain`}>
          {s[0] + s.slice(1).toLowerCase()}
        </span>
      ))}
    </div>
  )
}

function ClaimRow({ c, showUser, actions }) {
  const toast = useToast()
  const view = async () => {
    try { const url = await fetchObjectUrl(`/expenses/${c.id}/receipt`); window.open(url, '_blank', 'noopener') } catch (e) { toast(errorMessage(e), 'error') }
  }
  return (
    <div className="list-item" style={{ alignItems: 'flex-start', flexWrap: 'wrap' }}>
      <div className="grow">
        <div className="bold">{formatMoney(c.amount)} · {c.category_label}</div>
        <div className="small muted">{showUser ? `${c.user.full_name} · ` : ''}{formatDate(c.expense_date, { year: 'numeric' })} · {c.description}</div>
        {c.rejection_reason && <div className="small mt1">Rejected: “{c.rejection_reason}”</div>}
        <div className="row wrap mt1">
          <Tracker status={c.status} />
          {c.has_receipt && <Button size="sm" variant="ghost" onClick={view}>Receipt</Button>}
          {actions}
        </div>
      </div>
    </div>
  )
}

function AdminClaims() {
  const toast = useToast()
  const [month, setMonth] = useState(todayISO().slice(0, 7))
  const [status, setStatus] = useState('APPROVED')
  const params = { ...(month ? { month } : {}), ...(status ? { status } : {}) }
  const claims = useApi('/expenses', { params })
  const total = (claims.data || []).reduce((s, c) => s + Number(c.amount), 0)

  const act = async (url, msg, body) => {
    try { await api.post(url, body); toast(msg); claims.reload() } catch (e) { toast(errorMessage(e), 'error') }
  }

  return (
    <Card>
      <div className="row wrap" style={{ marginBottom: 16 }}>
        <input className="input" type="month" value={month} onChange={(e) => setMonth(e.target.value)} style={{ width: 170 }} aria-label="Month" />
        <select className="select" value={status} onChange={(e) => setStatus(e.target.value)} style={{ width: 160 }} aria-label="Status">
          <option value="">All statuses</option><option value="SUBMITTED">Submitted</option><option value="APPROVED">Approved</option>
          <option value="PAID">Paid</option><option value="REJECTED">Rejected</option>
        </select>
        <Button variant="secondary" onClick={() => downloadFile('/expenses/export', params, 'expenses.csv').catch((e) => toast(errorMessage(e), 'error'))}>
          <Download size={18} /> CSV
        </Button>
        <span className="grow" />
        <span className="bold">{claims.data?.length || 0} claims · {formatMoney(total)}</span>
      </div>
      <Loadable {...claims}>
        {claims.data?.length ? (
          <div className="list">
            {claims.data.map((c) => (
              <ClaimRow key={c.id} c={c} showUser actions={c.status === 'APPROVED' && (
                <>
                  <Button size="sm" variant="success" onClick={() => act(`/expenses/${c.id}/mark-paid`, 'Marked as paid')}>Mark paid</Button>
                  <Button size="sm" variant="danger" onClick={() => { const reason = window.prompt('Reason for rejecting?'); if (reason) act(`/expenses/${c.id}/reject`, 'Rejected', { reason }) }}>Reject</Button>
                </>
              )} />
            ))}
          </div>
        ) : <Empty icon={Receipt} title="No claims match" />}
      </Loadable>
    </Card>
  )
}

export default function Expenses() {
  const { isAdmin } = useAuth()
  const [tab, setTab] = useState('mine')
  const [open, setOpen] = useState(false)
  const categories = useApi('/expenses/categories')
  const mine = useApi('/expenses/me')
  return (
    <div className="stack">
      <PageHead title="Expenses" subtitle="Submitted → Approved by manager → Paid by HR/Finance.">
        <Button onClick={() => setOpen(true)}><Plus size={18} /> New claim</Button>
      </PageHead>
      {isAdmin && <Tabs value={tab} onChange={setTab} tabs={[{ value: 'mine', label: 'My claims' }, { value: 'all', label: 'All claims (HR)' }]} />}
      {tab === 'mine' ? (
        <Card>
          <Loadable {...mine}>
            {mine.data?.length ? <div className="list">{mine.data.map((c) => <ClaimRow key={c.id} c={c} />)}</div>
              : <Empty icon={Receipt} title="No claims yet">Travel, client meetings, small purchases — claim them here.</Empty>}
          </Loadable>
        </Card>
      ) : <AdminClaims />}
      {open && categories.data && <NewClaim categories={categories.data} onClose={() => setOpen(false)} onDone={() => { setOpen(false); mine.reload() }} />}
    </div>
  )
}
