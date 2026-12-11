import { useCallback, useEffect, useRef, useState } from 'react'
import { Navigate } from 'react-router-dom'
import { MapPin } from 'lucide-react'
import { useAuth } from '../auth/AuthContext'
import { api, errorMessage } from '../api/client'
import { Alert, Button, Field } from '../components/ui'
import Logo from '../components/Logo'
import Onboarding from './Onboarding'

let googleScriptPromise

const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/
const PHOTO_TYPES = ['image/jpeg', 'image/png', 'image/webp']
const PHONE_PATTERN = /^\+?[0-9\s()-]{7,20}$/

function todayIso() {
  const now = new Date()
  return new Date(now.getTime() - now.getTimezoneOffset() * 60000).toISOString().slice(0, 10)
}

function loadGoogleIdentity() {
  if (window.google?.accounts?.id) return Promise.resolve()
  if (!googleScriptPromise) {
    googleScriptPromise = new Promise((resolve, reject) => {
      const script = document.createElement('script')
      script.src = 'https://accounts.google.com/gsi/client'
      script.async = true
      script.defer = true
      script.onload = resolve
      script.onerror = () => {
        googleScriptPromise = undefined
        script.remove()
        reject(new Error('Google sign-in could not be loaded.'))
      }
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
  const [registerStep, setRegisterStep] = useState(1)
  const [birthDate, setBirthDate] = useState('')
  const [phone, setPhone] = useState('')
  const [photo, setPhoto] = useState(null)
  const [photoPreview, setPhotoPreview] = useState(null)
  const [error, setError] = useState(null)
  const [message, setMessage] = useState(null)
  const [busy, setBusy] = useState(false)
  const [googleStatus, setGoogleStatus] = useState('loading')
  const [googleAttempt, setGoogleAttempt] = useState(0)
  const [branding, setBranding] = useState(null)
  const [brandingStatus, setBrandingStatus] = useState('idle')
  const [showOnboarding, setShowOnboarding] = useState(
    () => window.localStorage.getItem('venxr-onboarding-complete') !== 'true',
  )

  useEffect(() => {
    const domain = email.trim().toLowerCase().split('@')[1]
    if (!domain || !domain.includes('.')) {
      setBranding(null)
      setBrandingStatus('idle')
      return undefined
    }

    let cancelled = false
    setBrandingStatus('loading')
    const timer = window.setTimeout(() => {
      api.get('/branding', { params: { email_domain: domain } })
        .then(({ data }) => {
          if (!cancelled) {
            setBranding(data)
            setBrandingStatus('ready')
          }
        })
        .catch(() => {
          if (!cancelled) {
            setBranding(null)
            setBrandingStatus('error')
          }
        })
    }, 350)
    return () => {
      cancelled = true
      window.clearTimeout(timer)
    }
  }, [email])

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
        width: Math.min(googleButton.current.clientWidth || 320, 400),
      })
      setGoogleStatus('ready')
    }).catch((err) => {
      if (!cancelled) {
        setGoogleStatus('unavailable')
        setError(errorMessage(err, 'Google sign-in is currently unavailable.'))
      }
    })
    return () => { cancelled = true }
  }, [finishGoogleSignIn, googleAttempt])

  useEffect(() => () => { if (photoPreview) URL.revokeObjectURL(photoPreview) }, [photoPreview])

  if (user) return <Navigate to="/" replace />

  const completeOnboarding = () => {
    window.localStorage.setItem('venxr-onboarding-complete', 'true')
    setShowOnboarding(false)
  }

  const submit = async (event) => {
    event.preventDefault()
    setBusy(true)
    setError(null)
    setMessage(null)
    try {
      if (mode === 'login') {
        await login(email.trim(), password)
      } else if (mode === 'register') {
        if (registerStep === 1) {
          if (canContinue) setRegisterStep(2)
          return
        }
        const form = new FormData()
        form.append('email', email.trim())
        form.append('full_name', fullName.trim())
        form.append('password', password)
        form.append('requested_role', requestedRole)
        form.append('birth_date', birthDate)
        form.append('phone', phone.trim())
        form.append('profile_image', photo)
        const { data } = await api.post('/auth/register-with-profile', form)
        setMessage(data.message)
        resetRegistration()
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

  const resetRegistration = () => {
    setRegisterStep(1)
    setPassword('')
    setBirthDate('')
    setPhone('')
    setPhoto(null)
    setPhotoPreview(null)
  }

  const changeMode = (nextMode) => {
    setMode(nextMode)
    setError(null)
    setMessage(null)
    resetRegistration()
  }

  const choosePhoto = (event) => {
    const file = event.target.files?.[0]
    event.target.value = ''
    if (!file) return
    if (!PHOTO_TYPES.includes(file.type)) {
      setError('Choose a JPEG, PNG or WebP image for your profile photo.')
      return
    }
    setError(null)
    setPhoto(file)
    setPhotoPreview(URL.createObjectURL(file))
  }

  const isLogin = mode === 'login'
  const isCompany = mode === 'company'
  const isRegister = mode === 'register'
  const onDetailsStep = isRegister && registerStep === 2
  const emailFormatValid = EMAIL_PATTERN.test(email.trim())
  const emailDomainKnown = brandingStatus === 'error' || (brandingStatus === 'ready' && Boolean(branding?.company_name))
  const emailValid = emailFormatValid && emailDomainKnown
  const canContinue = emailValid && fullName.trim().length >= 2 && password.length >= 8
  const maxBirthDate = todayIso()
  const detailsComplete = Boolean(birthDate) && birthDate <= maxBirthDate
    && PHONE_PATTERN.test(phone.trim()) && Boolean(photo)
  let emailHint = 'Use the work email associated with your organization.'
  if (isRegister && emailFormatValid && brandingStatus === 'loading') emailHint = 'Checking your organization…'
  else if (isRegister && emailFormatValid && brandingStatus === 'ready' && !branding?.company_name) {
    emailHint = 'No organization uses this email domain. Check the address or register your company.'
  } else if (isRegister && emailValid && branding?.company_name) emailHint = `Registering with ${branding.company_name}.`
  const title = isLogin ? 'Sign in' : isCompany ? 'Create your organization' : 'Request an account'
  const brandName = branding?.company_name || 'venxr'
  const backgroundStyle = branding?.login_background_url ? {
    backgroundImage: `linear-gradient(180deg, rgba(5, 5, 69, .56), rgba(5, 5, 69, .2)), url("${branding.login_background_url}")`,
    backgroundPosition: 'center',
    backgroundSize: 'cover',
  } : undefined

  if (showOnboarding) return <Onboarding onComplete={completeOnboarding} />

  return (
    <main className="auth-wrap auth-screen" style={backgroundStyle}>
      <section className="auth-hero">
        <div className="auth-hero-background" aria-hidden="true">
          <div className="auth-dot-grid" />
          <div className="auth-glow auth-glow-one" />
          <div className="auth-glow auth-glow-two" />
        </div>
        <div className="auth-brand">
          <div className="row auth-brand-row">
            <Logo size={42} color="#FFFFFF" src={branding?.logo_url || undefined} tint={!branding?.logo_url} />
            <span className="brand-name">{brandName} <span>people</span></span>
          </div>
          <p>Attendance, leave and everything HR — in one place.</p>
        </div>
        <div className="auth-hero-content">
          <div className="auth-hero-copy">
            <span className="auth-kicker"><span /> YOUR WORKDAY, SIMPLIFIED</span>
            <h2>Work life,<br />in one place.</h2>
            <p>Check in, plan your time off, and stay connected with your team.</p>
          </div>
          <div className="auth-hero-art" aria-hidden="true">
            <div className="auth-map-pin"><MapPin size={24} /></div>
            <div className="auth-preview-card auth-checkin-preview">
              <span className="auth-preview-chip"><i /> In office</span>
              <strong>Checked in</strong>
              <span>Today · 09:30 IST</span>
            </div>
            <div className="auth-preview-card auth-balance-preview">
              <span>Privilege leave</span>
              <strong>10 <small>days</small></strong>
              <span>Available balance</span>
            </div>
          </div>
        </div>
        <div className="auth-hero-footer">MADE FOR YOUR WORKDAY <span>✦</span></div>
      </section>
      <section className="auth-card stack">
        <div className="auth-tabs" role="tablist" aria-label="Account options">
          <button type="button" role="tab" aria-selected={isLogin} onClick={() => changeMode('login')}>Sign in</button>
          <button type="button" role="tab" aria-selected={mode === 'register'} onClick={() => changeMode('register')}>Register</button>
          <button type="button" role="tab" aria-selected={isCompany} onClick={() => changeMode('company')}>New company</button>
        </div>
        <h1>{title}</h1>
        {error && <Alert tone="danger">{error}</Alert>}
        {message && <Alert tone="success">{message}</Alert>}
        {isRegister && (
          <div className="register-steps" aria-label={`Step ${registerStep} of 2`}>
            <span aria-current={registerStep === 1 ? 'step' : undefined}>1. Account</span>
            <span aria-current={registerStep === 2 ? 'step' : undefined}>2. Your details</span>
          </div>
        )}
        <form className="stack" onSubmit={submit} noValidate>
          {onDetailsStep ? (
            <>
              <div className="register-photo">
                <span className="avatar avatar-lg" aria-hidden>
                  {photoPreview ? <img src={photoPreview} alt="" /> : fullName.trim().charAt(0).toUpperCase()}
                </span>
                <div className="stack" style={{ gap: 6 }}>
                  <label className="btn btn-secondary btn-sm register-photo-button">
                    {photo ? 'Change photo' : 'Upload profile photo'}
                    <input type="file" accept={PHOTO_TYPES.join(',')} onChange={choosePhoto} hidden
                      aria-label="Profile photo" />
                  </label>
                  <span className="tiny muted">{photo ? photo.name : 'JPEG, PNG or WebP.'}</span>
                </div>
              </div>
              <Field label="Birth date" htmlFor="register-birth-date">
                <input id="register-birth-date" className="input" type="date" autoComplete="bday" value={birthDate} max={maxBirthDate}
                  onChange={(event) => setBirthDate(event.target.value)} required />
              </Field>
              <Field label="Phone number" htmlFor="register-phone" hint="Include the country code, for example +91 98765 43210.">
                <input id="register-phone" className="input" type="tel" autoComplete="tel" inputMode="tel" value={phone}
                  onChange={(event) => setPhone(event.target.value)} required maxLength={20} placeholder="+91 98765 43210" />
              </Field>
              <p className="small muted register-note">HR or a Super-admin will review these details before approving your account.</p>
              <div className="register-actions">
                <Button type="button" variant="secondary" size="lg" onClick={() => { setError(null); setRegisterStep(1) }}
                  disabled={busy}>Back</Button>
                <Button type="submit" size="lg" block loading={busy} disabled={!detailsComplete}>Request access</Button>
              </div>
            </>
          ) : (
            <>
          {(!isLogin || isCompany) && (
            <Field label="Full name" htmlFor="auth-full-name">
              <input id="auth-full-name" className="input" autoComplete="name" value={fullName}
                onChange={(event) => setFullName(event.target.value)} required minLength={2} />
            </Field>
          )}
          {isCompany && (
            <Field label="Company name" htmlFor="auth-company-name">
              <input id="auth-company-name" className="input" autoComplete="organization" value={companyName}
                onChange={(event) => setCompanyName(event.target.value)} required minLength={2} />
            </Field>
          )}
          <Field label="Work email" htmlFor="auth-email" hint={emailHint}>
            <input id="auth-email" className="input" type="email" autoComplete="username" inputMode="email"
              value={email} onChange={(event) => setEmail(event.target.value)} required placeholder="you@company.com" />
          </Field>
          {!isLogin && !isCompany && (
            <Field label="Requested role" htmlFor="auth-role" hint="HR or a Super-admin at your company must approve your account.">
              <select id="auth-role" className="input" value={requestedRole} onChange={(event) => setRequestedRole(event.target.value)}>
                <option value="EMPLOYEE">Employee</option>
                <option value="MANAGER">Manager</option>
                <option value="HR_ADMIN">HR Admin</option>
              </select>
            </Field>
          )}
          <Field label="Password" htmlFor="auth-password" hint={isLogin ? 'Forgot your password? Ask HR to reset it.' : isCompany ? 'Use at least 12 characters.' : 'Use at least 8 characters.'}>
            <input id="auth-password" className="input" type="password" autoComplete={isLogin ? 'current-password' : 'new-password'}
              value={password} onChange={(event) => setPassword(event.target.value)}
              required minLength={isCompany ? 12 : isLogin ? 1 : 8} />
          </Field>
          {isRegister ? (
            <Button type="submit" size="lg" block disabled={!canContinue}>Next</Button>
          ) : (
            <Button type="submit" size="lg" block loading={busy}
              disabled={!email || !password || ((!isLogin) && !fullName) || (isCompany && !companyName)}>
              {isLogin ? 'Sign in' : 'Create company account'}
            </Button>
          )}
            </>
          )}
        </form>
        <div className="auth-divider" hidden={onDetailsStep}><span>or</span></div>
        <div ref={googleButton} className="auth-google" aria-label="Continue with Google" hidden={onDetailsStep} />
        {googleStatus === 'unconfigured' && (
          <p className="small muted center">
            Google sign-in is disabled. The deployment administrator must set GOOGLE_CLIENT_ID and authorize this app's HTTPS origin in Google Cloud.
          </p>
        )}
        {googleStatus === 'loading' && <p className="small muted center">Loading Google sign-in…</p>}
        {googleStatus === 'unavailable' && (
          <div className="center">
            <p className="small muted">Google sign-in could not be loaded. Check your connection and try again.</p>
            <Button size="sm" variant="secondary" onClick={() => {
              setError(null)
              setGoogleStatus('loading')
              setGoogleAttempt((attempt) => attempt + 1)
            }}>Retry Google sign-in</Button>
          </div>
        )}
        {brandingStatus === 'error' && <p className="small muted center">Company branding could not be loaded; using the default appearance.</p>}
      </section>
      <div className="auth-home-indicator" aria-hidden="true" />
    </main>
  )
}
