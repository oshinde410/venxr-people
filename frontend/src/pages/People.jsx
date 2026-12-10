import { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { ChevronDown, ChevronRight, Network, Search } from 'lucide-react'
import Avatar from '../components/Avatar'
import { useApi } from '../hooks/useApi'
import { Card, Empty, Loadable, PageHead, Segmented } from '../components/ui'

function buildTree(nodes) {
  const byId = new Map(nodes.map((n) => [n.id, { ...n, children: [] }]))
  const roots = []
  for (const n of byId.values()) {
    const parent = n.manager_id && byId.get(n.manager_id)
    if (parent) parent.children.push(n)
    else roots.push(n)
  }
  const sort = (list) => { list.sort((a, b) => b.children.length - a.children.length || a.full_name.localeCompare(b.full_name)); list.forEach((c) => sort(c.children)) }
  sort(roots)
  return { roots, byId }
}

function OrgNode({ node, depth, expanded, toggle, highlight }) {
  const open = expanded.has(node.id)
  return (
    <div className="org-node">
      <div className="org-row" style={highlight.has(node.id) ? { background: 'var(--lavender)' } : undefined}>
        {node.children.length ? (
          <button type="button" className="org-toggle" onClick={() => toggle(node.id)} aria-expanded={open}
                  aria-label={`${open ? 'Collapse' : 'Expand'} ${node.full_name}'s team`}>
            {open ? <ChevronDown size={16} /> : <ChevronRight size={16} />}
          </button>
        ) : <span className="org-spacer" />}
        <Link to={`/people/${node.id}`} className="row grow" style={{ textDecoration: 'none', color: 'inherit', minWidth: 0 }}>
          <Avatar person={node} size="sm" />
          <div className="grow">
            <div className="bold small ellipsis">{node.full_name}</div>
            <div className="tiny muted ellipsis">{node.designation || '—'}{node.department_name ? ` · ${node.department_name}` : ''}</div>
          </div>
          {node.direct_count > 0 && <span className="tiny muted">{node.direct_count}</span>}
        </Link>
      </div>
      {open && node.children.length > 0 && (
        <div className="org-children">
          {node.children.map((c) => <OrgNode key={c.id} node={c} depth={depth + 1} expanded={expanded} toggle={toggle} highlight={highlight} />)}
        </div>
      )}
    </div>
  )
}

export default function People() {
  const chart = useApi('/org/chart')
  const [view, setView] = useState('chart')
  const [q, setQ] = useState('')
  const [expanded, setExpanded] = useState(() => new Set())
  const tree = useMemo(() => buildTree(chart.data || []), [chart.data])

  const query = q.trim().toLowerCase()
  const matches = useMemo(() => (chart.data || []).filter((p) => !query
    || [p.full_name, p.designation, p.department_name].some((v) => v?.toLowerCase().includes(query))), [chart.data, query])

  // When searching the chart, open every manager above each match so it is visible.
  const highlight = useMemo(() => new Set(query ? matches.map((m) => m.id) : []), [matches, query])
  const effectiveExpanded = useMemo(() => {
    if (!query) return expanded.size ? expanded : new Set(tree.roots.map((r) => r.id))
    const open = new Set()
    for (const m of matches) {
      let cur = tree.byId.get(m.id)
      while (cur?.manager_id) { open.add(cur.manager_id); cur = tree.byId.get(cur.manager_id) }
    }
    return open
  }, [query, matches, expanded, tree])

  const toggle = (id) => setExpanded(() => {
    const next = new Set(effectiveExpanded)
    if (next.has(id)) next.delete(id)
    else next.add(id)
    return next
  })

  return (
    <div className="stack">
      <PageHead title="People" subtitle="Who's who, and who reports to whom.">
        <Segmented label="View" value={view} onChange={setView} options={[{ value: 'chart', label: 'Org chart' }, { value: 'list', label: 'Directory' }]} />
      </PageHead>
      <div className="row" style={{ position: 'relative' }}>
        <Search size={18} style={{ position: 'absolute', left: 14, color: 'var(--muted)' }} aria-hidden />
        <input className="input" style={{ paddingLeft: 40 }} placeholder="Search by name, title or department" value={q}
               onChange={(e) => setQ(e.target.value)} aria-label="Search people" />
      </div>
      <Card>
        <Loadable {...chart}>
          {view === 'chart' ? (
            tree.roots.length ? tree.roots.map((r) => (
              <OrgNode key={r.id} node={r} depth={0} expanded={effectiveExpanded} toggle={toggle} highlight={highlight} />
            )) : <Empty icon={Network} title="No one yet" />
          ) : (
            matches.length ? (
              <div className="list">
                {matches.map((p) => (
                  <Link key={p.id} to={`/people/${p.id}`} className="list-item list-item-link">
                    <Avatar person={p} />
                    <div className="grow">
                      <div className="bold">{p.full_name}</div>
                      <div className="small muted">{p.designation || '—'}{p.department_name ? ` · ${p.department_name}` : ''}</div>
                    </div>
                    <ChevronRight size={18} />
                  </Link>
                ))}
              </div>
            ) : <Empty icon={Search} title="No matches" />
          )}
        </Loadable>
      </Card>
    </div>
  )
}
