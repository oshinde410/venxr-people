import { useState } from 'react'
import { Navigate } from 'react-router-dom'
import { useAuth } from '../auth/AuthContext'
import { errorMessage } from '../api/client'
import { Alert, Button, Field } from '../components/ui'
import Logo from '../components/Logo'

export default function Login() {
  const { user, login } = useAuth()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)

  if (user) return <Navigate to="/" replace />

  const submit = async (e) => {
    e.preventDefault()
    setBusy(true)
    setError(null)
    try {
      await login(email.trim(), password)
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="auth-wrap">
      <div className="auth-brand">
        <div className="row" style={{ justifyContent: 'center', gap: 12 }}>
          <Logo size={34} color="#FFFFFF" />
          <span className="brand-name">venxr <span>people</span></span>
        </div>
        <p>Attendance, leave and everything HR — in one place.</p>
      </div>
      <form className="auth-card stack" onSubmit={submit} noValidate>
        <h1>Sign in</h1>
        {error && <Alert tone="danger">{error}</Alert>}
        <Field label="Work email" htmlFor="email">
          <input id="email" className="input" type="email" autoComplete="username" inputMode="email"
                 value={email} onChange={(e) => setEmail(e.target.value)} required placeholder="you@venxr.com" />
        </Field>
        <Field label="Password" htmlFor="password" hint="First time? Use the temporary password HR gave you.">
          <input id="password" className="input" type="password" autoComplete="current-password"
                 value={password} onChange={(e) => setPassword(e.target.value)} required />
        </Field>
        <Button type="submit" size="lg" block loading={busy} disabled={!email || !password}>Sign in</Button>
        <p className="small muted center">Forgot your password? Ask HR to reset it.</p>
      </form>
    </div>
  )
}
