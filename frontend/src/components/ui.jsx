import { useEffect } from 'react'
import { AlertTriangle, CheckCircle2, Info, Inbox, Loader2, X, XCircle } from 'lucide-react'
import { STATUS_TONE, statusLabel } from '../utils/format'

export function Button({ variant = 'primary', size, block, loading, children, className = '', ...props }) {
  const classes = ['btn', `btn-${variant}`, size && `btn-${size}`, block && 'btn-block', className].filter(Boolean)
  return (
    <button type="button" className={classes.join(' ')} disabled={loading || props.disabled} {...props}>
      {loading && <Loader2 size={18} className="spinner" aria-hidden />}
      {children}
    </button>
  )
}

export function Card({ title, action, children, className = '', ...props }) {
  return (
    <section className={`card ${className}`} {...props}>
      {(title || action) && (
        <div className="card-head">
          {typeof title === 'string' ? <h3>{title}</h3> : title}
          {action}
        </div>
      )}
      {children}
    </section>
  )
}

export function Chip({ tone, children, plain }) {
  return <span className={`chip ${tone ? `chip-${tone}` : ''} ${plain ? 'chip-plain' : ''}`}>{children}</span>
}

export function StatusChip({ status }) {
  return <Chip tone={STATUS_TONE[status] || 'neutral'}>{statusLabel(status)}</Chip>
}

const ALERT_ICONS = { info: Info, success: CheckCircle2, warning: AlertTriangle, danger: XCircle }

export function Alert({ tone = 'info', children, action }) {
  const Icon = ALERT_ICONS[tone]
  return (
    <div className={`alert alert-${tone}`} role={tone === 'danger' ? 'alert' : 'status'}>
      <Icon size={18} aria-hidden />
      <div className="grow">{children}</div>
      {action}
    </div>
  )
}

export function Spinner({ label = 'Loading…' }) {
  return (
    <div className="empty" role="status">
      <Loader2 size={28} className="spinner" aria-hidden />
      <span className="small">{label}</span>
    </div>
  )
}

export function Empty({ icon: Icon = Inbox, title, children }) {
  return (
    <div className="empty">
      <Icon size={40} strokeWidth={1.5} aria-hidden />
      {title && <strong style={{ color: 'var(--navy)' }}>{title}</strong>}
      {children && <span className="small">{children}</span>}
    </div>
  )
}

/** Shows a spinner, an error with retry, or the children. */
export function Loadable({ loading, error, reload, children }) {
  if (error) {
    return <Alert tone="danger" action={reload && <Button size="sm" variant="secondary" onClick={reload}>Retry</Button>}>{error}</Alert>
  }
  if (loading) return <Spinner />
  return children
}

export function Field({ label, hint, error, children, htmlFor }) {
  return (
    <div className="field">
      {label && <label htmlFor={htmlFor}>{label}</label>}
      {children}
      {hint && !error && <span className="hint">{hint}</span>}
      {error && <span className="error-text">{error}</span>}
    </div>
  )
}

export function Modal({ open, onClose, title, children, labelledBy = 'modal-title' }) {
  useEffect(() => {
    if (!open) return undefined
    const onKey = (e) => e.key === 'Escape' && onClose?.()
    document.addEventListener('keydown', onKey)
    const prev = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    return () => { document.removeEventListener('keydown', onKey); document.body.style.overflow = prev }
  }, [open, onClose])
  if (!open) return null
  return (
    <div className="overlay" onMouseDown={(e) => e.target === e.currentTarget && onClose?.()}>
      <div className="sheet" role="dialog" aria-modal="true" aria-labelledby={labelledBy}>
        <div className="row-between" style={{ marginBottom: 16 }}>
          <h2 id={labelledBy}>{title}</h2>
          {onClose && <button type="button" className="icon-btn" onClick={onClose} aria-label="Close"><X size={22} /></button>}
        </div>
        {children}
      </div>
    </div>
  )
}

export function Tabs({ tabs, value, onChange }) {
  return (
    <div className="tabs" role="tablist">
      {tabs.map((t) => (
        <button key={t.value} type="button" role="tab" aria-selected={value === t.value} onClick={() => onChange(t.value)}>
          {t.label}
          {t.count ? <span className="count">{t.count}</span> : null}
        </button>
      ))}
    </div>
  )
}

export function Segmented({ options, value, onChange, label }) {
  return (
    <div className="segmented" role="group" aria-label={label}>
      {options.map((o) => (
        <button key={o.value} type="button" aria-pressed={value === o.value} onClick={() => onChange(o.value)}>
          {o.label}
        </button>
      ))}
    </div>
  )
}

export function PageHead({ title, subtitle, children }) {
  return (
    <div className="page-head">
      <div>
        <h1>{title}</h1>
        {subtitle && <p>{subtitle}</p>}
      </div>
      {children && <div className="row wrap">{children}</div>}
    </div>
  )
}

export function Stat({ value, label }) {
  return (
    <div className="stat">
      <span className="stat-value mono">{value}</span>
      <span className="stat-label">{label}</span>
    </div>
  )
}
