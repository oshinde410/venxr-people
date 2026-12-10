import { Link } from 'react-router-dom'
import { LogOut, UserRound } from 'lucide-react'
import { useAuth, ROLE_LABELS } from '../auth/AuthContext'
import { navItems } from '../components/Layout'
import { Button, Card, PageHead } from '../components/ui'

export default function More() {
  const auth = useAuth()
  const items = navItems(auth).filter((i) => !i.mobile)
  return (
    <div className="stack">
      <PageHead title="More" subtitle={`${auth.user.full_name} · ${ROLE_LABELS[auth.user.role]}`} />
      <div className="menu-grid">
        <Link to={`/people/${auth.user.id}`} className="menu-tile"><UserRound size={26} strokeWidth={1.75} />My profile</Link>
        {items.map((i) => (
          <Link key={i.to} to={i.to} className="menu-tile"><i.icon size={26} strokeWidth={1.75} />{i.label}</Link>
        ))}
      </div>
      <Card title="Install the app">
        <p className="small"><strong>Android (Chrome):</strong> menu ⋮ → <em>Add to Home screen</em> / <em>Install app</em>.</p>
        <p className="small mt1"><strong>iPhone (Safari):</strong> Share → <em>Add to Home Screen</em>.</p>
      </Card>
      <Button variant="secondary" onClick={auth.logout}><LogOut size={18} /> Log out</Button>
    </div>
  )
}
