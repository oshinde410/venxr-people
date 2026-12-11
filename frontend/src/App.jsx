import { Navigate, Route, Routes } from 'react-router-dom'
import { useAuth } from './auth/AuthContext'
import Layout from './components/Layout'
import StatusPage from './components/StatusPage'
import { Spinner } from './components/ui'
import Logo from './components/Logo'
import Login from './pages/Login'
import ChangePassword from './pages/ChangePassword'
import Home from './pages/Home'
import Attendance from './pages/Attendance'
import Leave from './pages/Leave'
import Wfh from './pages/Wfh'
import Approvals from './pages/Approvals'
import Team from './pages/Team'
import People from './pages/People'
import Profile from './pages/Profile'
import { PolicyList, PolicyDetail } from './pages/Policies'
import Badges from './pages/Badges'
import Expenses from './pages/Expenses'
import Goals from './pages/Goals'
import Appraisals from './pages/Appraisals'
import Notifications from './pages/Notifications'
import More from './pages/More'
import Employees from './pages/admin/Employees'
import LeaveSetup from './pages/admin/LeaveSetup'
import Settings from './pages/admin/Settings'

const PROTECTED_PATHS = [
  'attendance', 'leave', 'wfh', 'approvals', 'team', 'people', 'people/:id', 'badges',
  'expenses', 'policies', 'policies/:id', 'goals', 'appraisals', 'notifications', 'more',
  'admin/employees', 'admin/leave', 'admin/settings',
]

function Guard({ allow, children }) {
  return allow ? children : <StatusPage code={403} />
}

export default function App() {
  const auth = useAuth()
  if (auth.loading) {
    return (
      <div className="splash-screen">
        <div className="splash-glow" aria-hidden="true" />
        <div className="splash-brand">
          <Logo size={60} color="#FFFFFF" />
          <strong>Venxr People</strong>
          <span>Attendance · Leave · WFH</span>
        </div>
        <Spinner label="Getting your workspace ready…" />
        <div className="splash-home-indicator" aria-hidden="true" />
      </div>
    )
  }
  if (!auth.user) {
    return (
      <Routes>
        <Route path="/" element={<Login />} />
        <Route path="/login" element={<Login />} />
        {PROTECTED_PATHS.map((path) => <Route key={path} path={path} element={<StatusPage code={401} />} />)}
        <Route path="*" element={<StatusPage code={404} />} />
      </Routes>
    )
  }
  if (auth.user.must_change_password) return <ChangePassword />

  return (
    <Routes>
      <Route element={<Layout />}>
        <Route path="login" element={<Navigate to="/" replace />} />
        <Route index element={<Home />} />
        <Route path="attendance" element={<Attendance />} />
        <Route path="leave" element={<Leave />} />
        <Route path="wfh" element={<Wfh />} />
        <Route path="approvals" element={<Guard allow={auth.isManager}><Approvals /></Guard>} />
        <Route path="team" element={<Guard allow={auth.isManager}><Team /></Guard>} />
        <Route path="people" element={<People />} />
        <Route path="people/:id" element={<Profile />} />
        <Route path="badges" element={<Badges />} />
        <Route path="expenses" element={<Expenses />} />
        <Route path="policies" element={<PolicyList />} />
        <Route path="policies/:id" element={<PolicyDetail />} />
        <Route path="goals" element={<Goals />} />
        <Route path="appraisals" element={<Appraisals />} />
        <Route path="notifications" element={<Notifications />} />
        <Route path="more" element={<More />} />
        <Route path="admin/employees" element={<Guard allow={auth.isAdmin}><Employees /></Guard>} />
        <Route path="admin/leave" element={<Guard allow={auth.isAdmin}><LeaveSetup /></Guard>} />
        <Route path="admin/settings" element={<Guard allow={auth.isAdmin}><Settings /></Guard>} />
        <Route path="*" element={<StatusPage code={404} />} />
      </Route>
    </Routes>
  )
}
