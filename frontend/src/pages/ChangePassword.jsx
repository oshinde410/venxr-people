import { useState } from 'react'
import { api, errorMessage } from '../api/client'
import { useAuth } from '../auth/AuthContext'
import { Alert, Button, Field } from '../components/ui'

export default function ChangePassword() {
  const { user, acceptToken, logout } = useAuth()
  const [form, setForm] = useState({ current: '', next: '', confirm: '' })
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)
  const set = (k) => (e) => setForm((f) => ({ ...f, [k]: e.target.value }))

  const submit = async (e) => {
    e.preventDefault()
    if (form.next.length < 8) return setError('Use at least 8 characters.')
    if (form.next !== form.confirm) return setError('The two new passwords do not match.')
    setBusy(true)
    setError(null)
    try {
      const { data } = await api.post('/auth/change-password', { current_password: form.current, new_password: form.next })
      acceptToken(data)
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="auth-wrap">
      <form className="auth-card stack" onSubmit={submit}>
        <h1>Set your password</h1>
        <p className="muted small">Welcome, {user?.full_name}. Replace your temporary password with one only you know.</p>
        {error && <Alert tone="danger">{error}</Alert>}
        <Field label="Temporary / current password" htmlFor="cur">
          <input id="cur" className="input" type="password" autoComplete="current-password" value={form.current} onChange={set('current')} required />
        </Field>
        <Field label="New password" htmlFor="new" hint="At least 8 characters.">
          <input id="new" className="input" type="password" autoComplete="new-password" value={form.next} onChange={set('next')} required />
        </Field>
        <Field label="Confirm new password" htmlFor="confirm">
          <input id="confirm" className="input" type="password" autoComplete="new-password" value={form.confirm} onChange={set('confirm')} required />
        </Field>
        <Button type="submit" size="lg" block loading={busy}>Save and continue</Button>
        <Button variant="ghost" onClick={logout}>Log out</Button>
      </form>
    </div>
  )
}
