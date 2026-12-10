// Display helpers. Dates/times are shown in the device's local time zone, which for
// Venxr employees is IST; attendance *days* are decided by the server in company time.

function splitMinutes(total) {
  const minutes = Math.max(0, Math.floor(total || 0))
  return [Math.floor(minutes / 60), minutes % 60]
}

export function formatMinutes(total) {
  const [h, m] = splitMinutes(total)
  return `${String(h).padStart(2, '0')}:${String(m).padStart(2, '0')}`
}

export function formatWorkDuration(total) {
  const [h, m] = splitMinutes(total)
  return `${String(h).padStart(2, '0')} hr : ${String(m).padStart(2, '0')} min`
}

export function humanMinutes(total) {
  const [h, m] = splitMinutes(total)
  if (!h) return `${m} min`
  return m ? `${h} h ${m} min` : `${h} h`
}

export function formatTime(iso) {
  if (!iso) return '—'
  return new Date(iso).toLocaleTimeString('en-IN', { hour: '2-digit', minute: '2-digit', hour12: true })
}

export function formatDate(value, opts = {}) {
  if (!value) return '—'
  const d = typeof value === 'string' && value.length === 10 ? parseLocalDate(value) : new Date(value)
  return d.toLocaleDateString('en-IN', { day: 'numeric', month: 'short', ...opts })
}

export function formatDateLong(value) {
  return formatDate(value, { weekday: 'short', year: 'numeric' })
}

export function formatDateTime(iso) {
  if (!iso) return '—'
  return `${formatDate(iso)}, ${formatTime(iso)}`
}

export function formatRange(start, end) {
  if (!end || start === end) return formatDate(start)
  return `${formatDate(start)} – ${formatDate(end)}`
}

/** "YYYY-MM-DD" -> Date at local midnight (avoids the UTC shift of new Date('YYYY-MM-DD')). */
export function parseLocalDate(s) {
  const [y, m, d] = s.split('-').map(Number)
  return new Date(y, m - 1, d)
}

export function toISODate(date) {
  const y = date.getFullYear()
  const m = String(date.getMonth() + 1).padStart(2, '0')
  const d = String(date.getDate()).padStart(2, '0')
  return `${y}-${m}-${d}`
}

export function todayISO() { return toISODate(new Date()) }

export function formatMoney(amount) {
  return new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR' }).format(Number(amount || 0))
}

export function formatDays(days) {
  const n = Number(days)
  return `${n % 1 ? n.toFixed(1) : n} ${n === 1 ? 'day' : 'days'}`
}

export function initials(name = '') {
  return name.split(/\s+/).filter(Boolean).slice(0, 2).map((p) => p[0].toUpperCase()).join('')
}

export function greeting(date = new Date()) {
  const h = date.getHours()
  if (h < 12) return 'Good morning'
  if (h < 17) return 'Good afternoon'
  return 'Good evening'
}

export const STATUS_TONE = {
  PENDING: 'warning', SUBMITTED: 'warning', NOMINATED: 'warning', PROPOSED: 'warning', PENDING_SELF: 'warning',
  PENDING_MANAGER: 'warning', DRAFT: 'neutral',
  APPROVED: 'success', PAID: 'success', AWARDED: 'success', COMPLETED: 'success', AGREED: 'success', OPEN: 'success',
  REJECTED: 'danger', CANCELLED: 'neutral', DROPPED: 'neutral', CLOSED: 'neutral',
}

export function statusLabel(status) {
  return (status || '').toLowerCase().replace(/_/g, ' ').replace(/^\w/, (c) => c.toUpperCase())
}
