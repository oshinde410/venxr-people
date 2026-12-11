import { Link } from 'react-router-dom'
import { Award, Building2, CalendarDays, ChevronRight, ClipboardCheck, Clock3, Laptop, MapPin, Receipt, ShieldCheck, Users } from 'lucide-react'
import { useAuth, ROLE_LABELS } from '../auth/AuthContext'
import AttendanceCard from '../components/AttendanceCard'
import Avatar from '../components/Avatar'
import { BadgeIcon } from '../components/icons.jsx'
import { useApi } from '../hooks/useApi'
import { Button, Card, Empty, Stat } from '../components/ui'
import { formatDate, greeting } from '../utils/format'

function PendingApprovals() {
  const leave = useApi('/leave/pending')
  const wfh = useApi('/wfh/pending')
  const exp = useApi('/expenses/pending')
  const regs = useApi('/attendance/regularisations/pending')
  const total = (leave.data?.length || 0) + (wfh.data?.length || 0) + (exp.data?.length || 0) + (regs.data?.length || 0)
  return (
    <Link to="/approvals" className="card card-link">
      <div className="row-between">
        <div className="row"><ClipboardCheck size={22} color="var(--navy)" /><h3>Waiting for you</h3></div>
        <ChevronRight size={20} />
      </div>
      <div className="grid-3 mt2" style={{ gridTemplateColumns: 'repeat(4, 1fr)' }}>
        <Stat value={leave.data?.length ?? '–'} label="Leave" />
        <Stat value={wfh.data?.length ?? '–'} label="WFH" />
        <Stat value={exp.data?.length ?? '–'} label="Expenses" />
        <Stat value={regs.data?.length ?? '–'} label="Fixes" />
      </div>
      {total === 0 && leave.data && <p className="small muted mt1">All caught up.</p>}
    </Link>
  )
}

function TeamToday() {
  const { data } = useApi('/attendance/team')
  const c = data?.counts || {}
  return (
    <Link to="/team" className="card card-link">
      <div className="row-between">
        <div className="row"><Users size={22} color="var(--navy)" /><h3>My team today</h3></div>
        <ChevronRight size={20} />
      </div>
      <div className="grid-3 mt2" style={{ gridTemplateColumns: 'repeat(4, 1fr)' }}>
        <Stat value={data ? c.IN_OFFICE || 0 : '–'} label="In office" />
        <Stat value={data ? (c.WFH || 0) + (c.WFH_NOT_CHECKED_IN || 0) : '–'} label="WFH" />
        <Stat value={data ? c.ON_LEAVE || 0 : '–'} label="On leave" />
        <Stat value={data ? c.NOT_CHECKED_IN || 0 : '–'} label="Not in yet" />
      </div>
    </Link>
  )
}

function SetupHealthRow({ icon: Icon, label, query, summary, to, ready = true }) {
  const status = query.error ? 'Unavailable' : query.loading ? 'Loading' : ready ? 'OK' : 'Review'
  const isReady = !query.loading && !query.error && ready
  return (
    <div className="setup-health-row">
      <Icon size={19} aria-hidden />
      <div className="grow">
        <strong>{label}</strong>
        <span>{query.error ? 'Could not load this information.' : query.loading ? 'Checking current setup…' : summary}</span>
      </div>
      {query.error
        ? <Button size="sm" variant="secondary" onClick={query.reload}>Retry</Button>
        : <span className={`setup-health-status ${isReady ? 'is-ready' : 'needs-review'}`}>{status}</span>}
      {to && <Link to={to} className="setup-health-link" aria-label={`Open ${label}`}><ChevronRight size={18} /></Link>}
    </div>
  )
}

function SetupHealth() {
  const { isSuperAdmin } = useAuth()
  const year = new Date().getFullYear()
  const offices = useApi('/offices', { enabled: isSuperAdmin })
  const employees = useApi('/employees', { params: { include_inactive: true }, enabled: isSuperAdmin })
  const holidays = useApi('/holidays', { params: { year }, enabled: isSuperAdmin })
  const audit = useApi('/audit-logs', { enabled: isSuperAdmin })
  const people = employees.data || []
  const active = people.filter((person) => person.is_active)
  const inactive = people.length - active.length
  const admins = active.filter((person) => person.role === 'HR_ADMIN').length
  const superAdmins = active.filter((person) => person.role === 'SUPER_ADMIN').length
  const activeOffices = (offices.data || []).filter((office) => office.is_active)
  const rolesReady = superAdmins > 0 && admins > 0

  return (
    <div className="stack-sm">
      <Card
        title="Setup health"
        className="setup-health-card"
        action={<Link to="/admin/settings" className="small bold">Organisation</Link>}
      >
        <div className="setup-health-list">
          <SetupHealthRow
            icon={MapPin}
            label="Offices"
            query={offices}
            summary={`${activeOffices.length} active${activeOffices[0] ? ` · ${activeOffices[0].name}` : ''}`}
            to="/admin/settings"
            ready={activeOffices.length > 0}
          />
          <SetupHealthRow
            icon={ShieldCheck}
            label="Roles"
            query={employees}
            summary={`${superAdmins} Super-admin · ${admins} HR Admin`}
            to="/admin/employees"
            ready={rolesReady}
          />
          <SetupHealthRow
            icon={Users}
            label="Employees"
            query={employees}
            summary={`${active.length} active · ${inactive} deactivated`}
            to="/admin/employees"
            ready={active.length > 0}
          />
          <SetupHealthRow
            icon={CalendarDays}
            label={`Holidays ${year}`}
            query={holidays}
            summary={`${holidays.data?.length || 0} dates configured`}
            to="/admin/settings"
            ready={Boolean(holidays.data?.length)}
          />
          <SetupHealthRow
            icon={Clock3}
            label="Audit log"
            query={audit}
            summary={`${audit.data?.length || 0} recent actions`}
            to="/admin/settings"
          />
        </div>
      </Card>
      <div className="home-org-links">
        <Link to="/admin/settings" className="home-org-link">
          <Building2 size={20} /><span><strong>Organisation</strong><small>Branding, details, offices</small></span><ChevronRight size={18} />
        </Link>
        <Link to="/admin/employees" className="home-org-link">
          <Users size={20} /><span><strong>Company</strong><small>Employees and imports</small></span><ChevronRight size={18} />
        </Link>
        <Link to="/admin/employees" className="home-org-link">
          <ShieldCheck size={20} /><span><strong>Roles</strong><small>Review employee access</small></span><ChevronRight size={18} />
        </Link>
        <Link to="/admin/settings" className="home-org-link">
          <Clock3 size={20} /><span><strong>Auditing</strong><small>Review recent activity</small></span><ChevronRight size={18} />
        </Link>
      </div>
    </div>
  )
}

export default function Home() {
  const { user, isManager, isSuperAdmin } = useAuth()
  const balances = useApi('/leave/balances/me')
  const feed = useApi('/badges/feed', { params: { limit: 5 } })
  const firstName = user.full_name.split(' ')[0]

  return (
    <div className="stack">
      <div className="row" style={{ gap: 12 }}>
        <Avatar person={{ id: user.id, full_name: user.full_name, has_photo: user.has_photo }} />
        <div>
          <h1>{greeting()}, {firstName}</h1>
          <p className="small muted">{user.designation || ROLE_LABELS[user.role]}{user.department_name ? ` · ${user.department_name}` : ''}</p>
        </div>
      </div>

      <AttendanceCard compact />

      {isSuperAdmin && <SetupHealth />}

      <div className="grid-2">
        <Link to="/leave" className="btn btn-secondary btn-lg"><CalendarDays size={20} /> Apply leave</Link>
        <Link to="/wfh" className="btn btn-secondary btn-lg"><Laptop size={20} /> Request WFH</Link>
      </div>

      {isManager && <div className="grid-2"><PendingApprovals /><TeamToday /></div>}

      <Card title="Leave balance" action={<Link to="/leave" className="small bold">Details</Link>}>
        <div className="grid-3" style={{ gridTemplateColumns: 'repeat(auto-fit, minmax(90px, 1fr))' }}>
          {balances.data?.map((b) => (
            <Stat key={b.leave_type.id} value={Number(b.available)} label={b.leave_type.name} />
          ))}
        </div>
      </Card>

      <div className="grid-2">
        <Card title="Recognition" action={<Link to="/badges" className="small bold">All</Link>}>
          {feed.data?.length ? (
            <div className="list">
              {feed.data.slice(0, 4).map((a) => (
                <Link to={`/people/${a.recipient.id}`} className="list-item list-item-link" key={a.id}>
                  <span className="avatar avatar-sm" style={{ background: 'var(--lilac-tint)' }}><BadgeIcon name={a.badge.icon} size={18} /></span>
                  <div className="grow">
                    <div className="small"><strong>{a.recipient.full_name}</strong> · {a.badge.name}</div>
                    <div className="tiny muted ellipsis">{a.citation}</div>
                  </div>
                  <span className="tiny muted">{formatDate(a.created_at)}</span>
                </Link>
              ))}
            </div>
          ) : <Empty icon={Award}>No badges yet. Be the first to recognise someone.</Empty>}
        </Card>
        <Card title="Quick links">
          <div className="list">
            <Link to="/expenses" className="list-item list-item-link"><Receipt size={20} /><span className="grow">Claim an expense</span><ChevronRight size={18} /></Link>
            <Link to="/policies" className="list-item list-item-link"><Award size={20} /><span className="grow">Read HR policies</span><ChevronRight size={18} /></Link>
            <Link to="/people" className="list-item list-item-link"><Users size={20} /><span className="grow">Who reports to whom</span><ChevronRight size={18} /></Link>
          </div>
        </Card>
      </div>
    </div>
  )
}
