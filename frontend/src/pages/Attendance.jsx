import { useEffect, useState } from 'react'
import { useLocation } from 'react-router-dom'
import { History, ShieldCheck } from 'lucide-react'
import { api, errorMessage } from '../api/client'
import { useAuth } from '../auth/AuthContext'
import AttendanceCard from '../components/AttendanceCard'
import { useApi } from '../hooks/useApi'
import { Alert, Button, Card, Chip, Empty, Field, Loadable, Modal, PageHead, StatusChip } from '../components/ui'
import { useToast } from '../components/Toast'
import { formatDate, formatDateLong, formatMinutes, formatTime, formatWorkDuration, humanMinutes, todayISO } from '../utils/format'

function localInputValue(dateISO, hhmm) { return `${dateISO}T${hhmm}` }

function RegularisationModal({ target, onClose, onDone }) {
  const toast = useToast()
  const isSession = Boolean(target?.session)
  const [date, setDate] = useState(target?.session?.work_date || todayISO())
  const [inTime, setInTime] = useState('09:30')
  const [outValue, setOutValue] = useState(localInputValue(target?.session?.work_date || todayISO(), '18:30'))
  const [outTime, setOutTime] = useState('18:30')
  const [reason, setReason] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)

  const submit = async () => {
    setBusy(true)
    setError(null)
    try {
      const body = isSession
        ? { session_id: target.session.id, requested_check_out: new Date(outValue).toISOString(), reason }
        : {
            work_date: date,
            requested_check_in: new Date(`${date}T${inTime}`).toISOString(),
            requested_check_out: new Date(`${date}T${outTime}`).toISOString(),
            reason,
          }
      await api.post('/attendance/regularisations', body)
      toast('Request sent to your manager')
      onDone()
    } catch (e) {
      setError(errorMessage(e))
    } finally {
      setBusy(false)
    }
  }

  return (
    <Modal open onClose={onClose} title={isSession ? 'Fix a missed check-out' : 'Add a missed day'}>
      <div className="stack">
        {isSession ? (
          <>
            <p className="small">You checked in on <strong>{formatDateLong(target.session.work_date)}</strong> at{' '}
              <strong>{formatTime(target.session.check_in_at)}</strong> but did not check out.</p>
            <Field label="When did you actually leave?" htmlFor="out">
              <input id="out" className="input" type="datetime-local" value={outValue} onChange={(e) => setOutValue(e.target.value)} />
            </Field>
          </>
        ) : (
          <>
            <Field label="Date" htmlFor="d"><input id="d" className="input" type="date" max={todayISO()} value={date} onChange={(e) => setDate(e.target.value)} /></Field>
            <div className="grid-2">
              <Field label="Arrived" htmlFor="in"><input id="in" className="input" type="time" value={inTime} onChange={(e) => setInTime(e.target.value)} /></Field>
              <Field label="Left" htmlFor="o"><input id="o" className="input" type="time" value={outTime} onChange={(e) => setOutTime(e.target.value)} /></Field>
            </div>
          </>
        )}
        <Field label="Reason" htmlFor="r" hint="Your manager sees this.">
          <textarea id="r" className="textarea" value={reason} onChange={(e) => setReason(e.target.value)} placeholder="e.g. Phone battery died before I could check out" />
        </Field>
        {error && <Alert tone="danger">{error}</Alert>}
        <Button block loading={busy} disabled={reason.trim().length < 5} onClick={submit}>Send for approval</Button>
      </div>
    </Modal>
  )
}

function ManualAttendanceForm({ employees }) {
  const toast = useToast()
  const [employeeId, setEmployeeId] = useState('')
  const [workDate, setWorkDate] = useState(todayISO())
  const [checkInTime, setCheckInTime] = useState('09:00')
  const [checkOutTime, setCheckOutTime] = useState('18:00')
  const [mode, setMode] = useState('OFFICE')
  const [reason, setReason] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  const [created, setCreated] = useState(null)

  const submit = async (event) => {
    event.preventDefault()
    setBusy(true)
    setError(null)
    setCreated(null)
    try {
      const { data } = await api.post('/attendance/admin/manual-entries', {
        employee_id: Number(employeeId),
        work_date: workDate,
        check_in_time: checkInTime,
        check_out_time: checkOutTime,
        mode,
        reason: reason.trim(),
      })
      const employee = employees.find((item) => item.id === Number(employeeId))
      setCreated({ employeeName: employee?.full_name || 'Employee', session: data })
      setReason('')
      toast('Manual attendance added to employee history')
    } catch (e) {
      setError(errorMessage(e))
    } finally {
      setBusy(false)
    }
  }

  return (
    <Card title="Add missed attendance">
      <p className="small muted" style={{ marginBottom: 12 }}>
        Add a completed attendance session directly to an employee's history. The entry is marked as HR-entered and recorded in the audit log.
      </p>
      {error && <Alert tone="danger">{error}</Alert>}
      {created && <Alert tone="success">
        Added {created.employeeName}'s {formatDateLong(created.session.work_date)} attendance:
        {' '}{formatTime(created.session.check_in_at)} – {formatTime(created.session.check_out_at)}.
      </Alert>}
      <form className="grid-two" onSubmit={submit}>
        <Field label="Employee" htmlFor="manual-employee">
          <select id="manual-employee" className="input" value={employeeId}
            onChange={(event) => setEmployeeId(event.target.value)} required>
            <option value="">Select an employee</option>
            {employees.map((employee) => (
              <option key={employee.id} value={employee.id}>
                {employee.full_name} ({employee.email}){employee.is_active ? '' : ' — inactive'}
              </option>
            ))}
          </select>
        </Field>
        <Field label="Work date" htmlFor="manual-date">
          <input id="manual-date" className="input" type="date" max={todayISO()}
            value={workDate} onChange={(event) => setWorkDate(event.target.value)} required />
        </Field>
        <Field label="Check-in time" htmlFor="manual-check-in">
          <input id="manual-check-in" className="input" type="time" value={checkInTime}
            onChange={(event) => setCheckInTime(event.target.value)} required />
        </Field>
        <Field label="Check-out time" htmlFor="manual-check-out">
          <input id="manual-check-out" className="input" type="time" value={checkOutTime}
            onChange={(event) => setCheckOutTime(event.target.value)} required />
        </Field>
        <Field label="Attendance mode" htmlFor="manual-mode">
          <select id="manual-mode" className="input" value={mode} onChange={(event) => setMode(event.target.value)}>
            <option value="OFFICE">Office</option>
            <option value="WFH">Work from home</option>
          </select>
        </Field>
        <Field label="Reason (saved to audit log)" htmlFor="manual-reason">
          <input id="manual-reason" className="input" value={reason}
            onChange={(event) => setReason(event.target.value)} minLength={5} maxLength={1000} required />
        </Field>
        <div><Button type="submit" loading={busy}
          disabled={!employeeId || !workDate || !checkInTime || !checkOutTime || checkOutTime <= checkInTime || reason.trim().length < 5}>
          Add attendance
        </Button></div>
      </form>
    </Card>
  )
}

export default function Attendance() {
  const { user, isAdmin } = useAuth()
  const location = useLocation()
  const [today, setToday] = useState(null)
  const [regTarget, setRegTarget] = useState(null)
  const history = useApi('/attendance/me/history')
  const regs = useApi('/attendance/regularisations/me')
  const employees = useApi('/employees', {
    params: { include_inactive: true },
    enabled: isAdmin,
  })

  useEffect(() => {
    if (location.hash === '#missed') document.getElementById('missed')?.scrollIntoView({ behavior: 'smooth' })
  }, [location.hash, today])

  const refresh = () => { history.reload(); regs.reload() }

  return (
    <div className="stack">
      <PageHead title="Attendance" subtitle="Check in at the office, or from anywhere on an approved WFH day." />
      <AttendanceCard onChange={(t) => { setToday(t); history.reload() }} />
      {isAdmin && <Loadable {...employees}>
        {employees.data && <ManualAttendanceForm employees={employees.data} />}
      </Loadable>}

      {today?.missed_checkouts?.length > 0 && (
        <Card title="Missed check-outs" id="missed">
          <p className="small muted" style={{ marginBottom: 8 }}>These days count as 0 minutes until your manager approves the real check-out time.</p>
          <div className="list">
            {today.missed_checkouts.map((s) => (
              <div className="list-item" key={s.id}>
                <div className="grow">
                  <div className="bold">{formatDateLong(s.work_date)}</div>
                  <div className="small muted">Checked in {formatTime(s.check_in_at)} · no check-out</div>
                </div>
                <Button size="sm" variant="secondary" onClick={() => setRegTarget({ session: s })}>Fix</Button>
              </div>
            ))}
          </div>
        </Card>
      )}

      {today?.sessions?.length > 1 && (
        <Card title="Today's sessions">
          <div className="list">
            {today.sessions.map((s) => (
              <div className="list-item" key={s.id}>
                <div className="grow small">{formatTime(s.check_in_at)} – {s.check_out_at ? formatTime(s.check_out_at) : 'now'}</div>
                <Chip tone={s.mode === 'WFH' ? undefined : 'success'}>{s.mode === 'WFH' ? 'WFH' : s.office_name}</Chip>
                <span className="mono bold">{formatMinutes(s.minutes)}</span>
              </div>
            ))}
          </div>
        </Card>
      )}

      <Card title="Last 30 days" action={<Button size="sm" variant="ghost" onClick={() => setRegTarget({})}>Add missed day</Button>}>
        <Loadable {...history}>
          {history.data?.length ? (
            <div>
              {history.data.map((day) => (
                <div className="day-row" key={day.date}>
                  <div>
                    <div className="bold">{formatDateLong(day.date)}</div>
                    <div className="small muted">
                      {formatTime(day.first_in)} – {day.last_out ? formatTime(day.last_out) : day.has_missed_checkout ? 'missed check-out' : 'in progress'}
                    </div>
                    {day.outside_minutes != null && (
                      <div className="tiny muted">Outside office: {humanMinutes(day.outside_minutes)}</div>
                    )}
                  </div>
                  <div style={{ textAlign: 'right' }}>
                    <div className="mono bold">{formatWorkDuration(day.minutes)}</div>
                    <div className="row" style={{ justifyContent: 'flex-end', gap: 4 }}>
                      {day.modes.includes('WFH') && <Chip>WFH</Chip>}
                      {day.has_missed_checkout && <Chip tone="warning">Missed</Chip>}
                      {day.sessions?.some((session) => session.closed_by === 'ADMIN') && <Chip tone="warning">HR entered</Chip>}
                    </div>
                  </div>
                </div>
              ))}
            </div>
          ) : <Empty icon={History} title="No attendance yet">Your check-ins will show up here.</Empty>}
        </Loadable>
      </Card>

      {regs.data?.length > 0 && (
        <Card title="Attendance fix requests">
          <div className="list">
            {regs.data.map((r) => (
              <div className="list-item" key={r.id}>
                <div className="grow">
                  <div className="bold">{formatDate(r.work_date)}</div>
                  <div className="small muted">{formatTime(r.requested_check_in)} – {formatTime(r.requested_check_out)}{r.decision_comment ? ` · “${r.decision_comment}”` : ''}</div>
                </div>
                <StatusChip status={r.status} />
              </div>
            ))}
          </div>
        </Card>
      )}

      <div className="alert alert-info small">
        <ShieldCheck size={18} />
        <div>
          Location is read only when you tap check-in or check-out, never in the background.
          {user?.location_consent_at && <> You agreed to location use on {formatDate(user.location_consent_at, { year: 'numeric' })}. You can withdraw it from your profile.</>}
        </div>
      </div>

      {regTarget && <RegularisationModal target={regTarget} onClose={() => setRegTarget(null)} onDone={() => { setRegTarget(null); refresh() }} />}
    </div>
  )
}
