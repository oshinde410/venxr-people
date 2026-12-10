import { useState } from 'react'
import { Goal as GoalIcon, Plus } from 'lucide-react'
import { api, errorMessage } from '../api/client'
import { useAuth } from '../auth/AuthContext'
import { useApi } from '../hooks/useApi'
import { Alert, Button, Card, Empty, Field, Loadable, Modal, PageHead, StatusChip, Tabs } from '../components/ui'
import { useToast } from '../components/Toast'
import { formatDate } from '../utils/format'

function GoalForm({ forUser, onClose, onDone }) {
  const toast = useToast()
  const [form, setForm] = useState({ title: '', description: '', weightage: 20, target_date: '' })
  const [error, setError] = useState(null)
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value })
  const submit = async () => {
    try {
      await api.post('/goals', { ...form, weightage: Number(form.weightage), target_date: form.target_date || null, user_id: forUser?.id })
      toast(forUser ? `Goal proposed to ${forUser.full_name}` : 'Goal proposed to your manager')
      onDone()
    } catch (e) { setError(errorMessage(e)) }
  }
  return (
    <Modal open onClose={onClose} title={forUser ? `New goal for ${forUser.full_name}` : 'Propose a goal'}>
      <div className="stack">
        <Field label="Goal / KRA" htmlFor="gt"><input id="gt" className="input" value={form.title} onChange={set('title')} /></Field>
        <Field label="Details & how it will be measured" htmlFor="gd"><textarea id="gd" className="textarea" value={form.description} onChange={set('description')} /></Field>
        <div className="grid-2">
          <Field label="Weightage (%)" htmlFor="gw" hint="All goals together can't exceed 100%."><input id="gw" className="input" type="number" min="1" max="100" value={form.weightage} onChange={set('weightage')} /></Field>
          <Field label="Target date" htmlFor="gdt"><input id="gdt" className="input" type="date" value={form.target_date} onChange={set('target_date')} /></Field>
        </div>
        <Alert>{forUser ? 'They agree to it before it counts.' : 'Your manager agrees to it before it counts.'}</Alert>
        {error && <Alert tone="danger">{error}</Alert>}
        <Button block onClick={submit} disabled={form.title.trim().length < 3}>Propose goal</Button>
      </div>
    </Modal>
  )
}

function GoalCard({ g, showOwner, reload }) {
  const toast = useToast()
  const { user } = useAuth()
  const [progress, setProgress] = useState(g.progress_pct)
  const [note, setNote] = useState('')
  const canUpdate = ['AGREED', 'COMPLETED'].includes(g.status)
  const act = async (url, body, msg) => { try { await api.post(url, body); toast(msg); reload() } catch (e) { toast(errorMessage(e), 'error') } }
  return (
    <Card>
      <div className="row-between" style={{ alignItems: 'flex-start' }}>
        <div className="grow">
          {showOwner && <div className="tiny muted">{g.user.full_name}</div>}
          <div className="bold">{g.title}</div>
          {g.description && <div className="small muted">{g.description}</div>}
          <div className="tiny muted mt1">Weightage {g.weightage}%{g.target_date ? ` · due ${formatDate(g.target_date, { year: 'numeric' })}` : ''}</div>
        </div>
        <StatusChip status={g.status} />
      </div>
      <div className="mt2" aria-label={`Progress ${g.progress_pct}%`}>
        <div style={{ height: 8, background: 'var(--lavender)', borderRadius: 4 }}>
          <div style={{ width: `${g.progress_pct}%`, height: '100%', background: g.progress_pct === 100 ? 'var(--emerald)' : 'var(--navy)', borderRadius: 4 }} />
        </div>
        <div className="tiny muted mt1">{g.progress_pct}% complete</div>
      </div>
      {g.can_agree && <div className="row mt2"><Button size="sm" onClick={() => act(`/goals/${g.id}/agree`, undefined, 'Goal agreed')}>Agree to this goal</Button></div>}
      {canUpdate && g.user.id === user.id && (
        <div className="row wrap mt2">
          <input type="range" min="0" max="100" step="5" value={progress} onChange={(e) => setProgress(Number(e.target.value))} aria-label="Progress" className="grow" />
          <span className="mono bold">{progress}%</span>
          <input className="input" placeholder="Update note (optional)" value={note} onChange={(e) => setNote(e.target.value)} />
          <Button size="sm" variant="secondary" onClick={() => act(`/goals/${g.id}/progress`, { progress_pct: progress, note: note || null }, 'Progress saved')}>Save progress</Button>
        </div>
      )}
      {g.updates?.length > 0 && <div className="tiny muted mt1">Last update: {g.updates[0].note || `${g.updates[0].progress_pct}%`} — {g.updates[0].author}</div>}
    </Card>
  )
}

export default function Goals() {
  const { isManager } = useAuth()
  const [tab, setTab] = useState('mine')
  const [creating, setCreating] = useState(null)
  const mine = useApi('/goals/me')
  const team = useApi('/goals/team', { enabled: isManager })
  const reports = useApi('/org/my-team', { enabled: isManager })
  const active = (mine.data || []).filter((g) => g.status !== 'DROPPED')
  const used = active.reduce((s, g) => s + g.weightage, 0)

  return (
    <div className="stack">
      <PageHead title="Goals" subtitle="Agree goals with your manager and track progress. They feed your appraisal.">
        <Button onClick={() => setCreating({})}><Plus size={18} /> Propose goal</Button>
      </PageHead>
      {isManager && <Tabs value={tab} onChange={setTab} tabs={[{ value: 'mine', label: 'My goals' }, { value: 'team', label: 'My team' }]} />}
      {tab === 'mine' ? (
        <Loadable {...mine}>
          <p className="small muted">{used}% of weightage allocated.</p>
          {active.length ? active.map((g) => <GoalCard key={g.id} g={g} reload={mine.reload} />) : <Empty icon={GoalIcon} title="No goals yet" />}
        </Loadable>
      ) : (
        <Loadable {...team}>
          <div className="row wrap">
            <select className="select" style={{ width: 240 }} defaultValue="" onChange={(e) => { const r = reports.data?.find((x) => x.id === Number(e.target.value)); if (r) setCreating({ forUser: r }); e.target.value = '' }} aria-label="Set a goal for">
              <option value="">Set a goal for…</option>
              {reports.data?.map((r) => <option key={r.id} value={r.id}>{r.full_name}</option>)}
            </select>
          </div>
          {team.data?.length ? team.data.map((g) => <GoalCard key={g.id} g={g} showOwner reload={team.reload} />) : <Empty icon={GoalIcon} title="Your team has no goals yet" />}
        </Loadable>
      )}
      {creating && <GoalForm forUser={creating.forUser} onClose={() => setCreating(null)} onDone={() => { setCreating(null); mine.reload(); team.reload() }} />}
    </div>
  )
}
