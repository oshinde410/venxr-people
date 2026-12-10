import { lazy, Suspense, useRef, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { CheckCircle2, ChevronRight, Download, FileText, Search, Upload } from 'lucide-react'
import { api, downloadFile, errorMessage } from '../api/client'
import { useAuth } from '../auth/AuthContext'
import { useApi } from '../hooks/useApi'
import { Alert, Button, Card, Chip, Empty, Field, Loadable, Modal, PageHead, Spinner } from '../components/ui'
import { useToast } from '../components/Toast'
import { formatDate, todayISO } from '../utils/format'

const PdfViewer = lazy(() => import('../components/PdfViewer'))

function UploadPolicy({ policy, onClose, onDone }) {
  const toast = useToast()
  const fileRef = useRef(null)
  const [form, setForm] = useState({ title: '', category: '', description: '', effective_date: todayISO(), change_note: '' })
  const [file, setFile] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value })

  const submit = async () => {
    setBusy(true)
    setError(null)
    const fd = new FormData()
    fd.append('file', file)
    fd.append('effective_date', form.effective_date)
    if (policy) {
      if (form.change_note) fd.append('change_note', form.change_note)
    } else {
      fd.append('title', form.title)
      fd.append('category', form.category)
      if (form.description) fd.append('description', form.description)
    }
    try {
      const { data } = await api.post(policy ? `/policies/${policy.id}/versions` : '/policies', fd)
      toast(policy ? `Version ${data.current_version.version_no} published` : 'Policy published')
      onDone(data)
    } catch (e) { setError(errorMessage(e)) } finally { setBusy(false) }
  }

  return (
    <Modal open onClose={onClose} title={policy ? `New version of ${policy.title}` : 'Publish a policy'}>
      <div className="stack">
        {!policy && (
          <>
            <Field label="Title" htmlFor="pt"><input id="pt" className="input" value={form.title} onChange={set('title')} /></Field>
            <Field label="Category" htmlFor="pc" hint="e.g. Leave, WFH, Conduct, Expenses"><input id="pc" className="input" value={form.category} onChange={set('category')} /></Field>
            <Field label="Short description" htmlFor="pd"><textarea id="pd" className="textarea" value={form.description} onChange={set('description')} /></Field>
          </>
        )}
        <Field label="Effective from" htmlFor="pe"><input id="pe" className="input" type="date" value={form.effective_date} onChange={set('effective_date')} /></Field>
        {policy && <Field label="What changed?" htmlFor="pn"><textarea id="pn" className="textarea" value={form.change_note} onChange={set('change_note')} /></Field>}
        <input ref={fileRef} type="file" accept="application/pdf" hidden onChange={(e) => setFile(e.target.files[0] || null)} />
        <Button variant="secondary" onClick={() => fileRef.current.click()}><Upload size={18} /> {file ? file.name : 'Choose PDF (max 15 MB)'}</Button>
        {policy && <Alert>The current version stays in the history. Everyone will be notified.</Alert>}
        {error && <Alert tone="danger">{error}</Alert>}
        <Button block size="lg" loading={busy} disabled={!file || (!policy && (form.title.length < 2 || form.category.length < 2))} onClick={submit}>Publish</Button>
      </div>
    </Modal>
  )
}

export function PolicyList() {
  const { isAdmin } = useAuth()
  const [q, setQ] = useState('')
  const [uploading, setUploading] = useState(false)
  const policies = useApi('/policies', { params: q.trim() ? { q: q.trim() } : {} })
  const grouped = (policies.data || []).reduce((acc, p) => { (acc[p.category] ||= []).push(p); return acc }, {})

  return (
    <div className="stack">
      <PageHead title="Policies" subtitle="Leave, WFH, conduct and other HR documents.">
        {isAdmin && <Button onClick={() => setUploading(true)}><Upload size={18} /> Publish</Button>}
      </PageHead>
      <div className="row" style={{ position: 'relative' }}>
        <Search size={18} style={{ position: 'absolute', left: 14, color: 'var(--muted)' }} aria-hidden />
        <input className="input" style={{ paddingLeft: 40 }} placeholder="Search policies" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Search policies" />
      </div>
      <Loadable {...policies}>
        {Object.keys(grouped).length ? Object.entries(grouped).map(([cat, list]) => (
          <Card key={cat} title={cat}>
            <div className="list">
              {list.map((p) => (
                <Link key={p.id} to={`/policies/${p.id}`} className="list-item list-item-link">
                  <FileText size={22} color="var(--navy)" />
                  <div className="grow">
                    <div className="bold">{p.title}</div>
                    <div className="tiny muted">v{p.current_version?.version_no} · effective {formatDate(p.current_version?.effective_date, { year: 'numeric' })}</div>
                  </div>
                  {p.acknowledged ? <Chip tone="success">Read</Chip> : <Chip tone="warning">New</Chip>}
                  <ChevronRight size={18} />
                </Link>
              ))}
            </div>
          </Card>
        )) : <Empty icon={FileText} title={q ? 'No policies match' : 'No policies published yet'} />}
      </Loadable>
      {uploading && <UploadPolicy onClose={() => setUploading(false)} onDone={() => { setUploading(false); policies.reload() }} />}
    </div>
  )
}

function AckReport({ policyId }) {
  const report = useApi(`/policies/${policyId}/acknowledgements`)
  return (
    <Card title="Who has read the current version">
      <Loadable {...report}>
        {report.data && (
          <div className="stack-sm small">
            <div><strong>{report.data.acknowledged.length}</strong> read · <strong>{report.data.pending.length}</strong> not yet</div>
            {report.data.pending.length > 0 && <div className="muted">Not yet: {report.data.pending.map((u) => u.full_name).join(', ')}</div>}
          </div>
        )}
      </Loadable>
    </Card>
  )
}

export function PolicyDetail() {
  const { id } = useParams()
  const { isAdmin } = useAuth()
  const toast = useToast()
  const policy = useApi(`/policies/${id}`)
  const [versionId, setVersionId] = useState(null)
  const [uploading, setUploading] = useState(false)
  const p = policy.data
  const shown = versionId || p?.current_version?.id

  const acknowledge = async () => {
    try { const { data } = await api.post(`/policies/${id}/acknowledge`); policy.setData(data); toast('Thanks — recorded that you read it') } catch (e) { toast(errorMessage(e), 'error') }
  }

  return (
    <Loadable {...policy}>
      {p && (
        <div className="stack">
          <PageHead title={p.title} subtitle={`${p.category} · version ${p.current_version?.version_no}, effective ${formatDate(p.current_version?.effective_date, { year: 'numeric' })}`}>
            {isAdmin && <Button variant="secondary" onClick={() => setUploading(true)}><Upload size={18} /> New version</Button>}
            <Button variant="secondary" onClick={() => downloadFile(`/policies/versions/${shown}/file`, null, `${p.title}.pdf`)}><Download size={18} /> Download</Button>
          </PageHead>
          {p.description && <p>{p.description}</p>}
          {shown !== p.current_version?.id && <Alert tone="warning">You are viewing an older version. <button type="button" className="btn btn-sm btn-ghost" onClick={() => setVersionId(null)}>Show current</button></Alert>}
          <Suspense fallback={<Spinner />}>{shown && <PdfViewer url={`/policies/versions/${shown}/file`} />}</Suspense>
          {p.acknowledged ? (
            <Alert tone="success">You have confirmed reading this version.</Alert>
          ) : (
            <Button size="lg" block onClick={acknowledge}>I have read this policy</Button>
          )}
          <Card title="Version history">
            <div className="list">
              {p.versions?.map((v) => (
                <button type="button" key={v.id} onClick={() => setVersionId(v.id)} className="list-item list-item-link"
                        style={{ border: 'none', background: v.id === shown ? 'var(--lavender)' : 'none', width: '100%', textAlign: 'left', cursor: 'pointer', borderRadius: 8, padding: 8 }}>
                  <div className="grow">
                    <div className="bold small">Version {v.version_no}{v.id === p.current_version?.id ? ' (current)' : ''}</div>
                    <div className="tiny muted">Effective {formatDate(v.effective_date, { year: 'numeric' })} · uploaded by {v.uploaded_by || '—'}{v.change_note ? ` · ${v.change_note}` : ''}</div>
                  </div>
                </button>
              ))}
            </div>
          </Card>
          {isAdmin && <AckReport policyId={id} />}
          {uploading && <UploadPolicy policy={p} onClose={() => setUploading(false)} onDone={(data) => { setUploading(false); setVersionId(null); policy.setData(data) }} />}
        </div>
      )}
    </Loadable>
  )
}
