import { NavLink, Outlet, Link, useLocation } from 'react-router-dom'
import {
  Award, Bell, CalendarDays, ChevronLeft, ClipboardCheck, FileText, Goal, House, LayoutGrid, Laptop, LogOut, MapPin, Network,
  Receipt, ScrollText, Settings, Star, Users, UserCog, WifiOff,
} from 'lucide-react'
import { useAuth } from '../auth/AuthContext'
import { useApi, useOnline } from '../hooks/useApi'
import Logo from './Logo'
import AutoAttendanceMonitor from './AutoAttendanceMonitor'
import LocationMonitor from './LocationMonitor'

/** Navigation entries, filtered by role. `mobile` puts an item in the bottom tab bar. */
export function navItems({ isManager, isAdmin, isSuperAdmin }) {
  return [
    { to: '/', label: 'Home', icon: House, mobile: true, end: true },
    { to: '/attendance', label: 'Attendance', icon: MapPin, mobile: true },
    { to: '/leave', label: 'Leave', icon: CalendarDays, mobile: true },
    { to: '/wfh', label: 'Work from home', icon: Laptop },
    isManager && { to: '/approvals', label: 'Approvals', icon: ClipboardCheck, mobile: true, section: 'Team' },
    isManager && { to: '/team', label: 'Team attendance', icon: Users },
    { to: '/expenses', label: 'Expenses', icon: Receipt, section: isManager ? undefined : 'More' },
    { to: '/badges', label: 'Badges', icon: Award },
    { to: '/policies', label: 'Policies', icon: FileText },
    { to: '/people', label: 'People & org chart', icon: Network },
    { to: '/goals', label: 'Goals', icon: Goal },
    { to: '/appraisals', label: 'Appraisals', icon: Star },
    isAdmin && { to: '/admin/employees', label: 'Employees', icon: UserCog, section: 'Admin' },
    isAdmin && { to: '/admin/leave', label: 'Leave setup', icon: ScrollText },
    isAdmin && { to: '/admin/settings', label: isSuperAdmin ? 'Offices & settings' : 'Holidays & audit', icon: Settings },
  ].filter(Boolean)
}

export default function Layout() {
  const auth = useAuth()
  const { pathname } = useLocation()
  const online = useOnline()
  const { data: notes } = useApi('/notifications')
  const emailDomain = auth.user?.email?.split('@').pop()
  const { data: branding } = useApi('/branding', {
    params: { email_domain: emailDomain || '' },
    enabled: Boolean(emailDomain),
  })
  const items = navItems(auth)
  const mobileItems = [...items.filter((i) => i.mobile), { to: '/more', label: 'More', icon: LayoutGrid }]
  const isHome = pathname === '/'
  const brandName = branding?.company_name || 'venxr'
  const headerTitle = pathname.startsWith('/admin/employees') ? 'Employees'
    : pathname.startsWith('/admin/leave') ? 'Leave setup'
      : pathname.startsWith('/admin/settings') ? (auth.isSuperAdmin ? 'Office setup' : 'Holidays & audit')
        : pathname.startsWith('/people/') ? 'Profile'
          : pathname.startsWith('/policies/') ? 'Policies'
            : ({
                '/attendance': 'Attendance',
                '/leave': 'Leave',
                '/wfh': 'Request WFH',
                '/approvals': 'Approvals',
                '/team': 'Team',
                '/people': 'People',
                '/badges': 'Badges',
                '/expenses': 'Expenses',
                '/policies': 'Policies',
                '/goals': 'Goals',
                '/appraisals': 'Appraisals',
                '/notifications': 'Notifications',
                '/more': 'More',
              }[pathname] || 'Venxr People')

  return (
    <div className="app">
      <LocationMonitor />
      <AutoAttendanceMonitor />
      <header className="topbar">
        <Link to="/" className="brand" aria-label={`${brandName} People home`}>
          {isHome ? <Logo size={24} color="#FFFFFF" src={branding?.logo_url || undefined} tint={!branding?.logo_url} /> : <ChevronLeft size={22} aria-hidden />}
          <span className="brand-name">{isHome ? <>{brandName} <span>people</span></> : headerTitle}</span>
        </Link>
        <div className="row" style={{ gap: 0 }}>
          <Link to="/notifications" className="icon-btn" aria-label={`Notifications${notes?.unread ? `, ${notes.unread} unread` : ''}`}>
            <Bell size={22} />
            {notes?.unread ? <span className="dot">{notes.unread > 9 ? '9+' : notes.unread}</span> : null}
          </Link>
          <button type="button" className="icon-btn" onClick={auth.logout} aria-label="Log out"><LogOut size={22} /></button>
        </div>
      </header>
      {!online && (
        <div className="offline-banner" role="status"><WifiOff size={14} style={{ verticalAlign: -2 }} /> You are offline. Check-in and requests need a connection.</div>
      )}

      <nav className="sidebar" aria-label="Main">
        {items.map((item) => (
          <div key={item.to}>
            {item.section && <div className="nav-section">{item.section}</div>}
            <NavLink to={item.to} end={item.end}><item.icon size={20} strokeWidth={1.75} />{item.label}</NavLink>
          </div>
        ))}
      </nav>

      <main className="content" id="main">
        <AutoAttendanceMonitor />
        <Outlet />
      </main>

      <nav className="bottomnav" aria-label="Main">
        {mobileItems.map((item) => (
          <NavLink key={item.to} to={item.to} end={item.end}>
            <item.icon size={22} strokeWidth={1.75} />
            <span>{item.label}</span>
          </NavLink>
        ))}
      </nav>
    </div>
  )
}
