import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Check, ClipboardCheck, FileText, X } from 'lucide-react'
import { api, errorMessage, fetchObjectUrl } from '../api/client'
import Avatar from '../components/Avatar'
import { useApi } from '../hooks/useApi'
import { Alert, Button, Card, Chip, Empty, Field, Loadable, Modal, PageHead, Tabs } from '../components/ui'
import { useToast } from '../components/Toast'
import { formatDate, formatDays, formatMoney, formatRange, formatTime } from '../utils/format'

function DecisionModal({ decision, onClose, onDone }) {
  const toast = useToast()
  const [comment, setComment] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  const rejecting = decision.action === 'reject'

  const submit = async () => {
    setBusy(true)
    setError(null)
    try {
      const body = decision.kind === 'expense' && rejecting ? { reason: comment } : { comment: comment || null }
      await api.post(decision.url, decision.kind === 'badge' ? undefined : body)
      toast(rejecting ? 'Rejected' : 'Approved')
      onDone()
    } catch (e) {
      setError(errorMessage(e))
    } finally {
      setBusy(false)
    }
  }

  return (
    <Modal open onClose={onClose} title={rejecting ? 'Reject request' : 'Approve request'}>
      <div className="stack">
        <p className="small">{decision.summary}</p>
        {decision.kind !== 'badge' && (
          <Field label={rejecting ? 'Reason (required)' : 'Comment (optional)'} htmlFor="dc" hint="The employee will see this.">
            <textarea id="dc" className="textarea" value={comment} onChange={(e) => setComment(e.target.value)} />
          </Field>
        )}
        {error && <Alert tone="danger">{error}</Alert>}
        <Button block size="lg" variant={rejecting ? 'danger' : 'primary'} loading={busy}
                disabled={rejecting && decision.kind !== 'badge' && comment.trim().length < 3} onClick={submit}>
          {rejecting ? 'Reject' : 'Approve'}
        </Button>
      </div>
    </Modal>
  )
}

function RequestCard({ person, direct, title, lines, onApprove, onReject, extra }) {
  return (
    <Card>
      <div className="row" style={{ alignItems: 'flex-start', gap: 12 }}>
        <Avatar person={person} />
        <div className="grow">
          <div className="row-between wrap">
            <Link to={`/people/${person.id}`} className="bold" style={{ textDecoration: 'none' }}>{person.full_name}</Link>
            {direct === false && <Chip tone="neutral">Indirect report</Chip>}
          </div>
          <div className="bold mt1">{title}</div>
          {lines.filter(Boolean).map((l, i) => <div key={i} className="small muted">{l}</div>)}
          {extra}
          <div className="row mt2">
            <Button size="sm" variant="success" onClick={onApprove}><Check size={16} /> Approve</Button>
            <Button size="sm" variant="danger" onClick={onReject}><X size={16} /> Reject</Button>
          </div>
        </div>
      </div>
    </Card>
  )
}

export default function Approvals() {
  const [tab, setTab] = useState('leave')
  const [decision, setDecision] = useState(null)
  const [receipt, setReceipt] = useState(null)
  const toast = useToast()
  const leave = useApi('/leave/pending')
  const wfh = useApi('/wfh/pending')
  const expenses = useApi('/expenses/pending')
  const regs = useApi('/attendance/regularisations/pending')
  const noms = useApi('/badges/nominations/pending')
  const reloadAll = () => [leave, wfh, expenses, regs, noms].forEach((x) => x.reload())

  const decide = (kind, url, action, summary) => setDecision({ kind, url: `${url}/${action}`, action, summary })

  const openReceipt = async (id) => {
    try {
      setReceipt({ loading: true })
      const url = await fetchObjectUrl(`/expenses/${id}/receipt`)
      setReceipt({ url })
    } catch (e) { setReceipt(null); toast(errorMessage(e), 'error') }
  }

  const tabs = [
    { value: 'leave', label: 'Leave', count: leave.data?.length },
    { value: 'wfh', label: 'WFH', count: wfh.data?.length },
    { value: 'expenses', label: 'Expenses', count: expenses.data?.length },
    { value: 'regs', label: 'Attendance fixes', count: regs.data?.length },
    { value: 'badges', label: 'Nominations', count: noms.data?.length },
  ]
  const empty = <Empty icon={ClipboardCheck} title="Nothing waiting">You are all caught up.</Empty>

  return (
    <div className="stack">
      <PageHead title="Approvals" subtitle="Requests from your direct and indirect reports." />
      <Tabs tabs={tabs} value={tab} onChange={setTab} />

      {tab === 'leave' && (
        <Loadable {...leave}>
          <div className="stack">
            {leave.data?.length ? leave.data.map((r) => (
              <RequestCard key={r.id} person={r.user} direct={r.is_direct_report}
                title={`${r.leave_type.name} · ${formatDays(r.days)}`}
                lines={[`${formatRange(r.start_date, r.end_date)}${r.half_day ? ` (${r.half_day_session === 'FIRST_HALF' ? 'first' : 'second'} half)` : ''}`,
                  `“${r.reason}”`, `Balance after approval: ${Number(r.available_balance) - Number(r.days)} days`]}
                onApprove={() => decide('leave', `/leave/requests/${r.id}`, 'approve', `${r.user.full_name}: ${r.leave_type.name}, ${formatRange(r.start_date, r.end_date)}`)}
                onReject={() => decide('leave', `/leave/requests/${r.id}`, 'reject', `${r.user.full_name}: ${r.leave_type.name}, ${formatRange(r.start_date, r.end_date)}`)} />
            )) : empty}
          </div>
        </Loadable>
      )}

      {tab === 'wfh' && (
        <Loadable {...wfh}>
          <div className="stack">
            {wfh.data?.length ? wfh.data.map((r) => (
              <RequestCard key={r.id} person={r.user} direct={r.is_direct_report}
                title={`WFH · ${r.dates.length} day${r.dates.length > 1 ? 's' : ''}`}
                lines={[r.dates.map((d) => formatDate(d, { weekday: 'short' })).join(', '), `“${r.reason}”`]}
                onApprove={() => decide('wfh', `/wfh/requests/${r.id}`, 'approve', `${r.user.full_name}: WFH on ${r.dates.map((d) => formatDate(d)).join(', ')}`)}
                onReject={() => decide('wfh', `/wfh/requests/${r.id}`, 'reject', `${r.user.full_name}: WFH on ${r.dates.map((d) => formatDate(d)).join(', ')}`)} />
            )) : empty}
          </div>
        </Loadable>
      )}

      {tab === 'expenses' && (
        <Loadable {...expenses}>
          <div className="stack">
            {expenses.data?.length ? expenses.data.map((e) => (
              <RequestCard key={e.id} person={e.user} direct={e.is_direct_report}
                title={`${formatMoney(e.amount)} · ${e.category_label}`}
                lines={[formatDate(e.expense_date), `“${e.description}”`]}
                extra={e.has_receipt && <Button size="sm" variant="ghost" className="mt1" onClick={() => openReceipt(e.id)}><FileText size={16} /> View receipt</Button>}
                onApprove={() => decide('expense', `/expenses/${e.id}`, 'approve', `${e.user.full_name}: ${formatMoney(e.amount)} for ${e.category_label}`)}
                onReject={() => decide('expense', `/expenses/${e.id}`, 'reject', `${e.user.full_name}: ${formatMoney(e.amount)} for ${e.category_label}`)} />
            )) : empty}
          </div>
        </Loadable>
      )}

      {tab === 'regs' && (
        <Loadable {...regs}>
          <div className="stack">
            {regs.data?.length ? regs.data.map((r) => (
              <RequestCard key={r.id} person={r.user} direct={r.is_direct_report}
                title={`${r.session_id ? 'Missed check-out' : 'Missed day'} · ${formatDate(r.work_date, { weekday: 'short' })}`}
                lines={[`${formatTime(r.requested_check_in)} – ${formatTime(r.requested_check_out)}`, `“${r.reason}”`]}
                onApprove={() => decide('reg', `/attendance/regularisations/${r.id}`, 'approve', `${r.user.full_name}: ${formatDate(r.work_date)} ${formatTime(r.requested_check_in)} – ${formatTime(r.requested_check_out)}`)}
                onReject={() => decide('reg', `/attendance/regularisations/${r.id}`, 'reject', `${r.user.full_name}: ${formatDate(r.work_date)}`)} />
            )) : empty}
          </div>
        </Loadable>
      )}

      {tab === 'badges' && (
        <Loadable {...noms}>
          <div className="stack">
            {noms.data?.length ? noms.data.map((a) => (
              <RequestCard key={a.id} person={a.recipient} title={`${a.badge.name} nomination`}
                lines={[`Nominated by ${a.given_by?.full_name}`, `“${a.citation}”`]}
                onApprove={() => decide('badge', `/badges/nominations/${a.id}`, 'approve', `${a.badge.name} for ${a.recipient.full_name}`)}
                onReject={() => decide('badge', `/badges/nominations/${a.id}`, 'reject', `${a.badge.name} for ${a.recipient.full_name}`)} />
            )) : empty}
          </div>
        </Loadable>
      )}

      {decision && <DecisionModal decision={decision} onClose={() => setDecision(null)} onDone={() => { setDecision(null); reloadAll() }} />}
      <Modal open={Boolean(receipt)} onClose={() => { if (receipt?.url) URL.revokeObjectURL(receipt.url); setReceipt(null) }} title="Receipt">
        {receipt?.url ? <iframe title="Receipt" src={receipt.url} style={{ width: '100%', height: '60vh', border: 0 }} /> : <p>Loading…</p>}
        {receipt?.url && <a className="btn btn-secondary btn-block mt2" href={receipt.url} target="_blank" rel="noreferrer">Open in new tab</a>}
      </Modal>
    </div>
  )
}
