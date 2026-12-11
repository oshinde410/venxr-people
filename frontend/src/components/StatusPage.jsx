import { useNavigate } from 'react-router-dom'
import Logo from './Logo'
import { Button } from './ui'

const STATUS_CONTENT = {
  401: {
    title: 'Sign-in required',
    description: 'Please sign in to access this page.',
    action: 'Go to sign in',
  },
  403: {
    title: 'Access denied',
    description: "You’re signed in, but your account doesn’t have permission to access this page.",
    action: 'Return to dashboard',
  },
  404: {
    title: 'Page not found',
    description: 'The page you’re looking for doesn’t exist or may have moved.',
    action: 'Go to home',
  },
}

export default function StatusPage({ code }) {
  const navigate = useNavigate()
  const content = STATUS_CONTENT[code]

  return (
    <main className="access-status-page">
      <section className="access-status-card" role="alert" aria-labelledby="access-status-title">
        <Logo size={48} color="#070744" />
        <p className="access-status-code">{code}</p>
        <h1 id="access-status-title">{content.title}</h1>
        <p className="access-status-description">{content.description}</p>
        <Button onClick={() => navigate('/')}>{content.action}</Button>
      </section>
    </main>
  )
}
