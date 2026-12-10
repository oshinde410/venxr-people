import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Award, Plus } from 'lucide-react'
import { api, errorMessage } from '../api/client'
import { useAuth } from '../auth/AuthContext'
import { BADGE_ICONS, BadgeIcon } from '../components/icons.jsx'
import { useApi } from '../hooks/useApi'
import { Alert, Button, Card, Empty, Field, Loadable, Modal, PageHead, Tabs } from '../components/ui'
import { useToast } from '../components/Toast'
import { formatDate } from '../utils/format'

function GiveBadge({ badges, onClose, onDone }) {
  const { user } = useAuth()
  const toast = useToast()
  const people = useApi('/employees')
  const [form, setForm] = useState({ badge_id: badges[0]?.id || '', recipient_id: '', citation: '' })
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  const nominating = user.role === 'EMPLOYEE'

  const submit = async () => {
    setBusy(true)
    setError(null)
    try {
      await api.post('/badges/award', { badge_id: Number(form.badge_id), recipient_id: Number(form.recipient_id), citation: form.citation })
      toast(nominating ? 'Nomination sent for approval' : 'Badge awarded')
      onDone()
    } catch (e) { setError(errorMessage(e)) } finally { setBusy(false) }
  }

  return (
    <Modal open onClose={onClose} title={nominating ? 'Nominate a colleague' : 'Give a badge'}>
      <div className="stack">
        <Field label="Who" htmlFor="who">
          <select id="who" className="select" value={form.recipient_id} onChange={(e) => setForm({ ...form, recipient_id: e.target.value })}>
            <option value="">Choose a person</option>
            {people.data?.filter((p) => p.id !== user.id).map((p) => <option key={p.id} value={p.id}>{p.full_name}{p.department_name ? ` — ${p.department_name}` : ''}</option>)}
          </select>
        </Field>
        <div>
          <span className="label">Badge</span>
          <div className="grid-3 mt1" style={{ gridTemplateColumns: 'repeat(auto-fill, minmax(140px, 1fr))' }}>
            {badges.map((b) => (
              <button type="button" key={b.id} onClick={() => setForm({ ...form, badge_id: b.id })} aria-pressed={form.badge_id === b.id}
                      className="card" style={{ cursor: 'pointer', border: `2px solid ${form.badge_id === b.id ? 'var(--navy)' : 'transparent'}`, textAlign: 'center' }}>
                <span className="avatar" style={{ background: 'var(--lilac-tint)', margin: '0 auto' }}><BadgeIcon name={b.icon} /></span>
                <div className="small bold mt1">{b.name}</div>
              </button>
            ))}
          </div>
        </div>
        <Field label="Why? (citation)" htmlFor="cit" hint="Everyone will see this in the recognition feed.">
          <textarea id="cit" className="textarea" value={form.citation} onChange={(e) => setForm({ ...form, citation: e.target.value })} />
        </Field>
        {nominating && <Alert>Nominations are approved by the person's manager before they appear in the feed.</Alert>}
        {error && <Alert tone="danger">{error}</Alert>}
        <Button block size="lg" loading={busy} disabled={!form.recipient_id || !form.badge_id || form.citation.trim().length < 10} onClick={submit}>
          {nominating ? 'Send nomination' : 'Award badge'}
        </Button>
      </div>
    </Modal>
  )
}

function ManageBadges({ badges, reload }) {
  const toast = useToast()
  const [editing, setEditing] = useState(null)
  const save = async () => {
    try {
      const body = { name: editing.name, icon: editing.icon, description: editing.description, is_active: editing.is_active }
      if (editing.id) await api.put(`/badges/${editing.id}`, body)
      else await api.post('/badges', body)
      toast('Badge saved'); setEditing(null); reload()
    } catch (e) { toast(errorMessage(e), 'error') }
  }
  return (
    <Card title="Badge catalogue" action={<Button size="sm" variant="secondary" onClick={() => setEditing({ name: '', icon: 'award', description: '', is_active: true })}><Plus size={16} /> New</Button>}>
      <div className="list">
        {badges.map((b) => (
          <div className="list-item" key={b.id}>
            <span className="avatar avatar-sm" style={{ background: 'var(--lilac-tint)' }}><BadgeIcon name={b.icon} size={18} /></span>
            <div className="grow"><div className="bold small">{b.name}{!b.is_active && ' (inactive)'}</div><div className="tiny muted">{b.description}</div></div>
            <Button size="sm" variant="ghost" onClick={() => setEditing(b)}>Edit</Button>
          </div>
        ))}
      </div>
      <Modal open={Boolean(editing)} onClose={() => setEditing(null)} title={editing?.id ? 'Edit badge' : 'New badge'}>
        {editing && (
          <div className="stack">
            <Field label="Name" htmlFor="bn"><input id="bn" className="input" value={editing.name} onChange={(e) => setEditing({ ...editing, name: e.target.value })} /></Field>
            <div>
              <span className="label">Icon</span>
              <div className="row wrap mt1">
                {Object.keys(BADGE_ICONS).map((k) => (
                  <button key={k} type="button" className={`icon-btn ${editing.icon === k ? 'btn-primary' : ''}`} aria-label={k} aria-pressed={editing.icon === k}
                          style={editing.icon === k ? { background: 'var(--navy)', color: 'white' } : { background: 'var(--lavender)' }}
                          onClick={() => setEditing({ ...editing, icon: k })}><BadgeIcon name={k} size={20} /></button>
                ))}
              </div>
            </div>
            <Field label="Description" htmlFor="bd"><textarea id="bd" className="textarea" value={editing.description} onChange={(e) => setEditing({ ...editing, description: e.target.value })} /></Field>
            <label className="checkbox"><input type="checkbox" checked={editing.is_active} onChange={(e) => setEditing({ ...editing, is_active: e.target.checked })} /> Active</label>
            <Button block onClick={save}>Save</Button>
          </div>
        )}
      </Modal>
    </Card>
  )
}

function AwardList({ awards }) {
  if (!awards?.length) return <Empty icon={Award} title="Nothing here yet" />
  return (
    <div className="list">
      {awards.map((a) => (
        <div key={a.id} className="list-item" style={{ alignItems: 'flex-start' }}>
          <span className="avatar" style={{ background: 'var(--lilac-tint)' }}><BadgeIcon name={a.badge.icon} /></span>
          <div className="grow">
            <div><Link to={`/people/${a.recipient.id}`} className="bold">{a.recipient.full_name}</Link> received <strong>{a.badge.name}</strong></div>
            <div className="small">“{a.citation}”</div>
            <div className="tiny muted">{a.given_by ? `From ${a.given_by.full_name} · ` : ''}{formatDate(a.created_at, { year: 'numeric' })}</div>
          </div>
        </div>
      ))}
    </div>
  )
}

export default function Badges() {
  const { isAdmin, user } = useAuth()
  const [tab, setTab] = useState('feed')
  const [giving, setGiving] = useState(false)
  const badges = useApi('/badges')
  const feed = useApi('/badges/feed', { params: { limit: 50 } })
  const mine = useApi('/badges/me')
  const board = useApi('/badges/leaderboard')
  const active = (badges.data || []).filter((b) => b.is_active)

  return (
    <div className="stack">
      <PageHead title="Badges" subtitle="Recognise great work. Everyone can see the feed.">
        <Button onClick={() => setGiving(true)} disabled={!active.length}><Award size={18} /> {user.role === 'EMPLOYEE' ? 'Nominate' : 'Give a badge'}</Button>
      </PageHead>
      <Tabs value={tab} onChange={setTab} tabs={[{ value: 'feed', label: 'Company feed' }, { value: 'mine', label: 'My badges' },
        { value: 'board', label: 'This month' }, ...(isAdmin ? [{ value: 'manage', label: 'Manage' }] : [])]} />
      {tab === 'feed' && <Card><Loadable {...feed}><AwardList awards={feed.data} /></Loadable></Card>}
      {tab === 'mine' && <Card><Loadable {...mine}><AwardList awards={mine.data} /></Loadable></Card>}
      {tab === 'board' && (
        <Card title="Most recognised this month">
          <Loadable {...board}>
            {board.data?.length ? board.data.map((row, i) => (
              <div key={row.user.id} className="list-item">
                <span className="stat-value" style={{ width: 32 }}>{i + 1}</span>
                <Link to={`/people/${row.user.id}`} className="grow bold">{row.user.full_name}</Link>
                <span className="chip chip-badge">{row.count} badge{row.count > 1 ? 's' : ''}</span>
              </div>
            )) : <Empty>No badges awarded this month yet.</Empty>}
          </Loadable>
        </Card>
      )}
      {tab === 'manage' && isAdmin && <ManageBadges badges={badges.data || []} reload={badges.reload} />}
      {giving && <GiveBadge badges={active} onClose={() => setGiving(false)} onDone={() => { setGiving(false); feed.reload(); board.reload() }} />}
    </div>
  )
}
