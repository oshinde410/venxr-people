import { useCallback, useEffect, useRef, useState } from 'react'
import { Navigate } from 'react-router-dom'
import { useAuth } from '../auth/AuthContext'
import { api, errorMessage } from '../api/client'
import { Alert, Button, Field } from '../components/ui'
import Logo from '../components/Logo'

let googleScriptPromise

function loadGoogleIdentity() {
  if (window.google?.accounts?.id) return Promise.resolve()
  if (!googleScriptPromise) {
    googleScriptPromise = new Promise((resolve, reject) => {
      const script = document.createElement('script')
      script.src = 'https://accounts.google.com/gsi/client'
      script.async = true
      script.defer = true
      script.onload = resolve
      script.onerror = () => reject(new Error('Google sign-in could not be loaded.'))
      document.head.appendChild(script)
    })
  }
  return googleScriptPromise
}

export default function Login() {
  const { user, login, acceptToken } = useAuth()
  const googleButton = useRef(null)
  const [mode, setMode] = useState('login')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [fullName, setFullName] = useState('')
  const [companyName, setCompanyName] = useState('')
  const [requestedRole, setRequestedRole] = useState('EMPLOYEE')
  const [error, setError] = useState(null)
  const [message, setMessage] = useState(null)
  const [busy, setBusy] = useState(false)
  const [googleStatus, setGoogleStatus] = useState('loading')

  const finishGoogleSignIn = useCallback(async (credential) => {
    setBusy(true)
    setError(null)
    setMessage(null)
    try {
      const { data } = await api.post('/auth/google', { credential })
      if (data.pending_approval) setMessage(data.message)
      else if (data.access_token && data.user) acceptToken(data)
      else throw new Error('Google sign-in returned an incomplete response.')
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setBusy(false)
    }
  }, [acceptToken])

  useEffect(() => {
    let cancelled = false
    api.get('/auth/google/config').then(async ({ data }) => {
      if (cancelled) return
      if (!data.client_id) {
        setGoogleStatus('unconfigured')
        return
      }
      await loadGoogleIdentity()
      if (cancelled || !googleButton.current || !window.google?.accounts?.id) return
      window.google.accounts.id.initialize({
        client_id: data.client_id,
        callback: ({ credential }) => {
          if (credential) finishGoogleSignIn(credential)
          else setError('Google did not return a sign-in credential.')
        },
      })
      window.google.accounts.id.renderButton(googleButton.current, {
        theme: 'outline',
        size: 'large',
        shape: 'pill',
        text: 'continue_with',
        width: Math.min(googleButton.current.clientWidth, 400),
      })
      setGoogleStatus('ready')
    }).catch((err) => {
      if (!cancelled) {
        setGoogleStatus('unavailable')
        setError(errorMessage(err, 'Google sign-in is currently unavailable.'))
      }
    })
    return () => { cancelled = true }
  }, [finishGoogleSignIn])

  if (user) return <Navigate to="/" replace />

  const submit = async (event) => {
    event.preventDefault()
    setBusy(true)
    setError(null)
    setMessage(null)
    try {
      if (mode === 'login') {
        await login(email.trim(), password)
      } else if (mode === 'register') {
        const { data } = await api.post('/auth/register', {
          email: email.trim(),
          full_name: fullName.trim(),
          password,
          requested_role: requestedRole,
        })
        setMessage(data.message)
      } else {
        const { data } = await api.post('/auth/register-company', {
          company_name: companyName.trim(),
          full_name: fullName.trim(),
          email: email.trim(),
          password,
        })
        acceptToken(data)
      }
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setBusy(false)
    }
  }

  const changeMode = (nextMode) => {
    setMode(nextMode)
    setError(null)
    setMessage(null)
    setPassword('')
  }

  const isLogin = mode === 'login'
  const isCompany = mode === 'company'
  const title = isLogin ? 'Sign in' : isCompany ? 'Create your organization' : 'Request an account'

  return (
    <div className="auth-wrap">
      <div className="auth-brand">
        <div className="row" style={{ justifyContent: 'center', gap: 12 }}>
          <Logo size={34} color="#FFFFFF" />
          <span className="brand-name">venxr <span>people</span></span>
        </div>
        <p>Attendance, leave and everything HR — in one place.</p>
      </div>
      <div className="auth-card stack">
        <div className="auth-tabs" role="tablist" aria-label="Account options">
          <button type="button" role="tab" aria-selected={isLogin} onClick={() => changeMode('login')}>Sign in</button>
          <button type="button" role="tab" aria-selected={mode === 'register'} onClick={() => changeMode('register')}>Join company</button>
          <button type="button" role="tab" aria-selected={isCompany} onClick={() => changeMode('company')}>New company</button>
        </div>
        <h1>{title}</h1>
        {error && <Alert tone="danger">{error}</Alert>}
        {message && <Alert tone="success">{message}</Alert>}
        <form className="stack" onSubmit={submit} noValidate>
          {(!isLogin || isCompany) && (
            <Field label="Full name">
              <input className="input" autoComplete="name" value={fullName}
                onChange={(event) => setFullName(event.target.value)} required minLength={2} />
            </Field>
          )}
          {isCompany && (
            <Field label="Company name">
              <input className="input" autoComplete="organization" value={companyName}
                onChange={(event) => setCompanyName(event.target.value)} required minLength={2} />
            </Field>
          )}
          <Field label="Work email">
            <input className="input" type="email" autoComplete="username" inputMode="email"
              value={email} onChange={(event) => setEmail(event.target.value)} required placeholder="you@company.com" />
          </Field>
          {!isLogin && !isCompany && (
            <Field label="Requested role" hint="HR or a Super-admin at your company must approve your account.">
              <select className="input" value={requestedRole} onChange={(event) => setRequestedRole(event.target.value)}>
                <option value="EMPLOYEE">Employee</option>
                <option value="MANAGER">Manager</option>
                <option value="HR_ADMIN">HR Admin</option>
              </select>
            </Field>
          )}
          <Field label="Password" hint={isLogin ? 'Forgot your password? Ask HR to reset it.' : isCompany ? 'Use at least 12 characters.' : 'Use at least 8 characters.'}>
            <input className="input" type="password" autoComplete={isLogin ? 'current-password' : 'new-password'}
              value={password} onChange={(event) => setPassword(event.target.value)}
              required minLength={isCompany ? 12 : isLogin ? 1 : 8} />
          </Field>
          <Button type="submit" size="lg" block loading={busy}
            disabled={!email || !password || ((!isLogin) && !fullName) || (isCompany && !companyName)}>
            {isLogin ? 'Sign in' : isCompany ? 'Create company account' : 'Request access'}
          </Button>
        </form>
        <div className="auth-divider"><span>or</span></div>
        <div ref={googleButton} className="auth-google" aria-label="Continue with Google" />
        {googleStatus === 'unconfigured' && (
          <p className="small muted center">Google sign-in is not configured for this deployment.</p>
        )}
        {googleStatus === 'loading' && <p className="small muted center">Loading Google sign-in…</p>}
      </div>
    </div>
  )
}
