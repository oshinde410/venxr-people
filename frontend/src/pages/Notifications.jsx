import { Link } from 'react-router-dom'
import { Bell } from 'lucide-react'
import { api } from '../api/client'
import { useApi } from '../hooks/useApi'
import { Button, Card, Empty, Loadable, PageHead } from '../components/ui'
import { formatDateTime } from '../utils/format'

export default function Notifications() {
  const notes = useApi('/notifications')
  const markAll = async () => { await api.post('/notifications/read-all'); notes.reload() }
  const open = (n) => { if (!n.is_read) api.post(`/notifications/${n.id}/read`).catch(() => {}) }
  return (
    <div className="stack">
      <PageHead title="Notifications">
        {notes.data?.unread > 0 && <Button variant="secondary" size="sm" onClick={markAll}>Mark all read</Button>}
      </PageHead>
      <Card>
        <Loadable {...notes}>
          {notes.data?.items.length ? (
            <div className="list">
              {notes.data.items.map((n) => (
                <Link key={n.id} to={n.link || '#'} onClick={() => open(n)} className="list-item list-item-link" style={{ alignItems: 'flex-start' }}>
                  <span style={{ width: 8, height: 8, borderRadius: 4, marginTop: 8, flexShrink: 0, background: n.is_read ? 'transparent' : 'var(--coral)' }} />
                  <div className="grow">
                    <div className={n.is_read ? '' : 'bold'}>{n.title}</div>
                    {n.body && <div className="small muted">{n.body}</div>}
                    <div className="tiny muted">{formatDateTime(n.created_at)}</div>
                  </div>
                </Link>
              ))}
            </div>
          ) : <Empty icon={Bell} title="No notifications" />}
        </Loadable>
      </Card>
    </div>
  )
}
