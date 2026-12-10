import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Plus, Star } from 'lucide-react'
import { api, errorMessage } from '../api/client'
import { useAuth } from '../auth/AuthContext'
import { BadgeIcon } from '../components/icons.jsx'
import { useApi } from '../hooks/useApi'
import { Alert, Button, Card, Empty, Field, Loadable, Modal, PageHead, StatusChip, Tabs } from '../components/ui'
import { useToast } from '../components/Toast'
import { formatDate } from '../utils/format'

function Rating({ max, value, onChange }) {
  return (
    <div className="row wrap" role="radiogroup" aria-label="Rating">
      {Array.from({ length: max }, (_, i) => i + 1).map((n) => (
        <button key={n} type="button" role="radio" aria-checked={value === n} onClick={() => onChange(n)}
                className={`btn btn-sm ${value === n ? 'btn-primary' : 'btn-secondary'}`} style={{ minWidth: 44 }}>{n}</button>
      ))}
    </div>
  )
}

function AppraisalDetail({ id, onClose, onDone }) {
  const toast = useToast()
  const detail = useApi(`/appraisals/${id}`)
  const [text, setText] = useState('')
  const [rating, setRating] = useState(null)
  const [error, setError] = useState(null)
  const a = detail.data

  const submit = async (kind) => {
    setError(null)
    try {
      const body = kind === 'self' ? { self_review: text, self_rating: rating } : { manager_review: text, manager_rating: rating }
      await api.post(`/appraisals/${id}/${kind === 'self' ? 'self-review' : 'manager-review'}`, body)
      toast('Submitted')
      onDone()
    } catch (e) { setError(errorMessage(e)) }
  }

  return (
    <Modal open onClose={onClose} title={a ? `${a.employee.full_name} · ${a.cycle.name}` : 'Appraisal'}>
      <Loadable {...detail}>
        {a && (
          <div className="stack">
            <div className="row-between"><span className="small muted">{formatDate(a.cycle.period_start, { year: 'numeric' })} – {formatDate(a.cycle.period_end, { year: 'numeric' })}</span><StatusChip status={a.status} /></div>
            {a.goals.length > 0 && (
              <div><span className="label">Goals in this period</span>
                {a.goals.map((g) => <div key={g.id} className="row-between small mt1"><span>{g.title} ({g.weightage}%)</span><span className="mono bold">{g.progress_pct}%</span></div>)}
              </div>
            )}
            {a.badges.length > 0 && (
              <div><span className="label">Recognition</span>
                {a.badges.map((b, i) => <div key={i} className="row small mt1"><BadgeIcon name={b.icon} size={16} /> {b.name} — {b.citation}</div>)}
              </div>
            )}
            {a.self_review && <div><span className="label">Self-review · {a.self_rating}/{a.cycle.rating_scale_max}</span><p className="small" style={{ whiteSpace: 'pre-wrap' }}>{a.self_review}</p></div>}
            {a.manager_review && <div><span className="label">Manager review · {a.manager_rating}/{a.cycle.rating_scale_max}</span><p className="small" style={{ whiteSpace: 'pre-wrap' }}>{a.manager_review}</p></div>}
            {a.status === 'COMPLETED' && !a.manager_review && <Alert>Your manager has submitted their review. You'll see it when HR closes the cycle.</Alert>}
            {(a.can_self_review || a.can_manager_review) && (
              <>
                <Field label={a.can_self_review ? 'Your self-review' : 'Your review'} htmlFor="rv" hint="At least 20 characters.">
                  <textarea id="rv" className="textarea" style={{ minHeight: 140 }} value={text} onChange={(e) => setText(e.target.value)} />
                </Field>
                <div><span className="label">Rating (1 – {a.cycle.rating_scale_max})</span><div className="mt1"><Rating max={a.cycle.rating_scale_max} value={rating} onChange={setRating} /></div></div>
                {error && <Alert tone="danger">{error}</Alert>}
                <Button block disabled={text.trim().length < 20 || !rating} onClick={() => submit(a.can_self_review ? 'self' : 'manager')}>Submit</Button>
              </>
            )}
          </div>
        )}
      </Loadable>
    </Modal>
  )
}

function AppraisalList({ items, onOpen, showName }) {
  if (!items?.length) return <Empty icon={Star} title="Nothing here" />
  return (
    <div className="list">
      {items.map((a) => (
        <button key={a.id} type="button" className="list-item list-item-link" onClick={() => onOpen(a.id)}
                style={{ border: 'none', borderBottom: '1px solid var(--line)', background: 'none', width: '100%', textAlign: 'left', cursor: 'pointer' }}>
          <div className="grow">
            <div className="bold">{showName ? a.employee.full_name : a.cycle.name}</div>
            <div className="small muted">{showName ? a.cycle.name : `${formatDate(a.cycle.period_start, { year: 'numeric' })} – ${formatDate(a.cycle.period_end, { year: 'numeric' })}`}</div>
          </div>
          {(a.can_self_review || a.can_manager_review) ? <span className="chip chip-warning">Your turn</span> : <StatusChip status={a.status} />}
        </button>
      ))}
    </div>
  )
}

function CycleAdmin() {
  const toast = useToast()
  const cycles = useApi('/appraisals/cycles')
  const [creating, setCreating] = useState(false)
  const [form, setForm] = useState({ name: '', period_start: '', period_end: '', rating_scale_max: 5 })
  const [selected, setSelected] = useState(null)
  const participants = useApi(selected ? `/appraisals/cycles/${selected}` : null, { enabled: Boolean(selected) })

  const act = async (url, msg) => { try { await api.post(url); toast(msg); cycles.reload() } catch (e) { toast(errorMessage(e), 'error') } }
  const create = async () => {
    try { await api.post('/appraisals/cycles', { ...form, rating_scale_max: Number(form.rating_scale_max) }); toast('Cycle created as draft'); setCreating(false); cycles.reload() } catch (e) { toast(errorMessage(e), 'error') }
  }

  return (
    <div className="stack">
      <div><Button onClick={() => setCreating(true)}><Plus size={18} /> New cycle</Button></div>
      <Loadable {...cycles}>
        {cycles.data?.length ? cycles.data.map((c) => (
          <Card key={c.id}>
            <div className="row-between wrap">
              <div>
                <div className="bold">{c.name}</div>
                <div className="small muted">{formatDate(c.period_start, { year: 'numeric' })} – {formatDate(c.period_end, { year: 'numeric' })} · scale 1–{c.rating_scale_max} · {c.completed}/{c.participants} completed</div>
              </div>
              <div className="row">
                <StatusChip status={c.status} />
                {c.status === 'DRAFT' && <Button size="sm" onClick={() => act(`/appraisals/cycles/${c.id}/open`, 'Cycle opened — employees notified')}>Open</Button>}
                {c.status === 'OPEN' && <Button size="sm" variant="secondary" onClick={() => window.confirm('Close this cycle? Reviews become read-only and employees see their ratings.') && act(`/appraisals/cycles/${c.id}/close`, 'Cycle closed')}>Close</Button>}
                <Button size="sm" variant="ghost" onClick={() => setSelected(selected === c.id ? null : c.id)}>{selected === c.id ? 'Hide' : 'Progress'}</Button>
              </div>
            </div>
            {selected === c.id && (
              <Loadable {...participants}>
                <div className="table-wrap mt2"><table className="table"><thead><tr><th>Employee</th><th>Reviewer</th><th>Status</th><th>Self</th><th>Manager</th></tr></thead>
                  <tbody>{participants.data?.map((a) => (
                    <tr key={a.id}><td>{a.employee.full_name}</td><td>{a.reviewer?.full_name || '—'}</td><td><StatusChip status={a.status} /></td>
                      <td className="mono">{a.self_rating ?? '—'}</td><td className="mono">{a.manager_rating ?? '—'}</td></tr>
                  ))}</tbody></table></div>
              </Loadable>
            )}
          </Card>
        )) : <Empty icon={Star} title="No appraisal cycles yet" />}
      </Loadable>
      <Modal open={creating} onClose={() => setCreating(false)} title="New appraisal cycle">
        <div className="stack">
          <Field label="Name" htmlFor="cn"><input id="cn" className="input" placeholder="e.g. H1 2026" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} /></Field>
          <div className="grid-2">
            <Field label="Period start" htmlFor="cs"><input id="cs" className="input" type="date" value={form.period_start} onChange={(e) => setForm({ ...form, period_start: e.target.value })} /></Field>
            <Field label="Period end" htmlFor="ce"><input id="ce" className="input" type="date" value={form.period_end} onChange={(e) => setForm({ ...form, period_end: e.target.value })} /></Field>
          </div>
          <Field label="Rating scale (1 to …)" htmlFor="cr"><input id="cr" className="input" type="number" min="3" max="10" value={form.rating_scale_max} onChange={(e) => setForm({ ...form, rating_scale_max: e.target.value })} /></Field>
          <p className="small muted">All active employees are added as participants. Reviewers are their current managers.</p>
          <Button block disabled={!form.name || !form.period_start || !form.period_end} onClick={create}>Create draft</Button>
        </div>
      </Modal>
    </div>
  )
}

export default function Appraisals() {
  const { isAdmin } = useAuth()
  const [tab, setTab] = useState('mine')
  const [openId, setOpenId] = useState(null)
  const mine = useApi('/appraisals/me')
  const reviews = useApi('/appraisals/reviews')
  const reload = () => { mine.reload(); reviews.reload() }
  return (
    <div className="stack">
      <PageHead title="Appraisals" subtitle="Self-review → manager review & rating → HR closes the cycle." />
      <Tabs value={tab} onChange={setTab} tabs={[{ value: 'mine', label: 'My appraisals' },
        { value: 'team', label: 'Team reviews', count: reviews.data?.filter((a) => a.can_manager_review).length },
        ...(isAdmin ? [{ value: 'cycles', label: 'Cycles (HR)' }] : [])]} />
      {tab === 'mine' && <Card><Loadable {...mine}><AppraisalList items={mine.data} onOpen={setOpenId} /></Loadable></Card>}
      {tab === 'team' && <Card><Loadable {...reviews}><AppraisalList items={reviews.data} onOpen={setOpenId} showName /></Loadable></Card>}
      {tab === 'cycles' && isAdmin && <CycleAdmin />}
      <p className="small muted">Goals and badges from the review period are shown inside each appraisal. <Link to="/goals">Manage goals</Link></p>
      {openId && <AppraisalDetail id={openId} onClose={() => setOpenId(null)} onDone={() => { setOpenId(null); reload() }} />}
    </div>
  )
}
