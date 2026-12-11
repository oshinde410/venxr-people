import { useMemo, useState } from 'react'
import { ChevronLeft, ChevronRight, Download, Users } from 'lucide-react'
import { downloadFile, errorMessage } from '../api/client'
import { useAuth } from '../auth/AuthContext'
import Avatar from '../components/Avatar'
import { useApi } from '../hooks/useApi'
import { Button, Card, Chip, Empty, Field, Loadable, Modal, PageHead, Tabs } from '../components/ui'
import { useToast } from '../components/Toast'
import { formatDate, formatDateLong, formatMinutes, formatTime, formatWorkDuration, humanMinutes, parseLocalDate, todayISO, toISODate } from '../utils/format'

const STATUS = {
  IN_OFFICE: { label: 'In office', tone: 'success' },
  WFH: { label: 'WFH', tone: undefined },
  CHECKED_OUT: { label: 'Checked out', tone: 'neutral' },
  ON_LEAVE: { label: 'On leave', tone: 'danger' },
  WFH_NOT_CHECKED_IN: { label: 'WFH · not checked in', tone: 'warning' },
  MISSED_CHECKOUT: { label: 'Missed check-out', tone: 'warning' },
  NOT_CHECKED_IN: { label: 'Not checked in', tone: 'neutral' },
}

function MemberHistory({ person, onClose }) {
  const history = useApi(`/attendance/users/${person.id}/history`)
  return (
    <Modal open onClose={onClose} title={person.full_name}>
      <Loadable {...history}>
        {history.data?.length ? history.data.map((d) => (
          <div className="day-row" key={d.date}>
            <div>
              <div className="bold">{formatDateLong(d.date)}</div>
              <div className="small muted">{formatTime(d.first_in)} – {d.last_out ? formatTime(d.last_out) : d.has_missed_checkout ? 'missed' : 'in progress'}</div>
              {d.outside_minutes != null && <div className="tiny muted">Outside office: {humanMinutes(d.outside_minutes)}</div>}
            </div>
            <div style={{ textAlign: 'right' }}>
              <div className="mono bold">{formatWorkDuration(d.minutes)}</div>
              {d.modes.includes('WFH') && <Chip>WFH</Chip>}
            </div>
          </div>
        )) : <Empty>No attendance in the last 30 days.</Empty>}
      </Loadable>
    </Modal>
  )
}

function DayView() {
  const { isAdmin } = useAuth()
  const toast = useToast()
  const [day, setDay] = useState(todayISO())
  const [dept, setDept] = useState('')
  const [filter, setFilter] = useState('ALL')
  const [member, setMember] = useState(null)
  const [exportOpen, setExportOpen] = useState(false)
  const [range, setRange] = useState({ start: todayISO().slice(0, 8) + '01', end: todayISO() })
  const depts = useApi('/departments', { enabled: isAdmin })
  const team = useApi('/attendance/team', { params: { date: day, ...(dept ? { department_id: dept } : {}) } })

  const shift = (n) => { const d = parseLocalDate(day); d.setDate(d.getDate() + n); setDay(toISODate(d)) }
  const rows = (team.data?.rows || []).filter((r) => filter === 'ALL' || r.status === filter
    || (filter === 'WFH' && r.status === 'WFH_NOT_CHECKED_IN'))
  const counts = team.data?.counts || {}

  const doExport = async () => {
    try {
      await downloadFile('/attendance/export', { start: range.start, end: range.end, ...(dept ? { department_id: dept } : {}) }, 'attendance.csv')
      setExportOpen(false)
    } catch (e) { toast(errorMessage(e), 'error') }
  }

  return (
    <div className="stack">
      <div className="row-between wrap">
        <div className="row">
          <button type="button" className="icon-btn" onClick={() => shift(-1)} aria-label="Previous day"><ChevronLeft /></button>
          <input className="input" type="date" value={day} max={todayISO()} onChange={(e) => setDay(e.target.value || todayISO())} style={{ width: 170 }} aria-label="Date" />
          <button type="button" className="icon-btn" onClick={() => shift(1)} disabled={day >= todayISO()} aria-label="Next day"><ChevronRight /></button>
        </div>
        <div className="row">
          {isAdmin && (
            <select className="select" value={dept} onChange={(e) => setDept(e.target.value)} aria-label="Department" style={{ width: 180 }}>
              <option value="">All departments</option>
              {depts.data?.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
            </select>
          )}
          <Button variant="secondary" onClick={() => setExportOpen(true)}><Download size={18} /> Export CSV</Button>
        </div>
      </div>

      <div className="row wrap">
        {[['ALL', 'All', team.data?.rows.length], ['IN_OFFICE', 'In office', counts.IN_OFFICE],
          ['WFH', 'WFH', (counts.WFH || 0) + (counts.WFH_NOT_CHECKED_IN || 0)], ['ON_LEAVE', 'On leave', counts.ON_LEAVE],
          ['CHECKED_OUT', 'Checked out', counts.CHECKED_OUT], ['NOT_CHECKED_IN', 'Not in', counts.NOT_CHECKED_IN]].map(([value, label, n]) => (
          <button key={value} type="button" className={`btn btn-sm ${filter === value ? 'btn-primary' : 'btn-secondary'}`} onClick={() => setFilter(value)}>
            {label} <span className="mono">{n || 0}</span>
          </button>
        ))}
      </div>

      <Card>
        <Loadable {...team}>
          {rows.length ? (
            <div className="list">
              {rows.map((r) => (
                <button type="button" key={r.user.id} className="list-item list-item-link" onClick={() => setMember(r.user)}
                        style={{ border: 'none', background: 'none', textAlign: 'left', width: '100%', cursor: 'pointer', borderBottom: '1px solid var(--line)' }}>
                  <Avatar person={r.user} size="sm" />
                  <div className="grow">
                    <div className="bold ellipsis">{r.user.full_name}</div>
                    <div className="tiny muted ellipsis">
                      {r.first_in ? `${formatTime(r.first_in)} – ${r.last_out ? formatTime(r.last_out) : 'now'}` : r.user.designation || ''}
                      {r.leave ? ` · ${r.leave}` : ''}
                      {r.outside_minutes > 0 ? ` · outside ${humanMinutes(r.outside_minutes)}` : ''}
                    </div>
                  </div>
                  <div className="stack-sm" style={{ alignItems: 'flex-end', gap: 4 }}>
                    <Chip tone={STATUS[r.status]?.tone}>{STATUS[r.status]?.label || r.status}</Chip>
                    {r.currently_outside && <Chip tone="warning">Outside now</Chip>}
                    {r.minutes > 0 && <span className="mono small bold">{formatMinutes(r.minutes)}</span>}
                  </div>
                </button>
              ))}
            </div>
          ) : <Empty icon={Users} title="No one here">{filter === 'ALL' ? 'You have no team members yet.' : 'No one matches this filter.'}</Empty>}
        </Loadable>
      </Card>

      {member && <MemberHistory person={member} onClose={() => setMember(null)} />}
      <Modal open={exportOpen} onClose={() => setExportOpen(false)} title="Export attendance">
        <div className="stack">
          <div className="grid-2">
            <Field label="From" htmlFor="ef"><input id="ef" className="input" type="date" value={range.start} onChange={(e) => setRange((r) => ({ ...r, start: e.target.value }))} /></Field>
            <Field label="To" htmlFor="et"><input id="et" className="input" type="date" value={range.end} max={todayISO()} onChange={(e) => setRange((r) => ({ ...r, end: e.target.value }))} /></Field>
          </div>
          <p className="small muted">One row per check-in session, times in IST. Up to 93 days at a time. No GPS coordinates are included.</p>
          <Button block onClick={doExport}><Download size={18} /> Download CSV</Button>
        </div>
      </Modal>
    </div>
  )
}

function LeaveCalendar() {
  const [month, setMonth] = useState(() => todayISO().slice(0, 7))
  const cal = useApi('/leave/calendar', { params: { month } })
  const [y, m] = month.split('-').map(Number)
  const first = new Date(y, m - 1, 1)
  const daysInMonth = new Date(y, m, 0).getDate()
  const lead = (first.getDay() + 6) % 7 // Monday-first grid
  const today = todayISO()

  const byDay = useMemo(() => {
    const map = {}
    for (const e of cal.data || []) {
      const d = parseLocalDate(e.start_date)
      const end = parseLocalDate(e.end_date)
      while (d <= end) {
        const iso = toISODate(d)
        ;(map[iso] ||= []).push(e)
        d.setDate(d.getDate() + 1)
      }
    }
    return map
  }, [cal.data])

  const shift = (n) => { const d = new Date(y, m - 1 + n, 1); setMonth(toISODate(d).slice(0, 7)) }

  return (
    <div className="stack">
      <div className="row-between">
        <button type="button" className="icon-btn" onClick={() => shift(-1)} aria-label="Previous month"><ChevronLeft /></button>
        <h2>{first.toLocaleDateString('en-IN', { month: 'long', year: 'numeric' })}</h2>
        <button type="button" className="icon-btn" onClick={() => shift(1)} aria-label="Next month"><ChevronRight /></button>
      </div>
      <div className="row wrap small">
        <span className="cal-entry cal-leave">Leave</span><span className="cal-entry cal-leave pending">Pending leave</span>
        <span className="cal-entry cal-wfh">WFH</span><span className="cal-entry cal-holiday">Holiday</span>
      </div>
      <Loadable {...cal}>
        <div className="cal">
          {['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'].map((d) => <div key={d} className="cal-head">{d}</div>)}
          {Array.from({ length: lead }).map((_, i) => <div key={`x${i}`} />)}
          {Array.from({ length: daysInMonth }).map((_, i) => {
            const iso = `${month}-${String(i + 1).padStart(2, '0')}`
            const dow = new Date(y, m - 1, i + 1).getDay()
            return (
              <div key={iso} className={`cal-day ${dow === 0 || dow === 6 ? 'off' : ''} ${iso === today ? 'today' : ''}`}>
                <div className="cal-date">{i + 1}</div>
                {(byDay[iso] || []).map((e, k) => (
                  <div key={k} title={`${e.user?.full_name || ''} ${e.label}`}
                       className={`cal-entry ${e.kind === 'LEAVE' ? `cal-leave ${e.status === 'PENDING' ? 'pending' : ''}` : e.kind === 'WFH' ? 'cal-wfh' : 'cal-holiday'}`}>
                    {e.user ? e.user.full_name.split(' ')[0] : e.label}{e.half_day ? ' ½' : ''}
                  </div>
                ))}
              </div>
            )
          })}
        </div>
      </Loadable>
    </div>
  )
}

export default function Team() {
  const [tab, setTab] = useState('day')
  return (
    <div className="stack">
      <PageHead title="Team" subtitle="Who is in the office, working from home or on leave." />
      <Tabs value={tab} onChange={setTab} tabs={[{ value: 'day', label: 'Attendance' }, { value: 'cal', label: 'Leave calendar' }]} />
      {tab === 'day' ? <DayView /> : <LeaveCalendar />}
    </div>
  )
}
