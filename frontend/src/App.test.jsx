import { render, screen } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { MemoryRouter } from 'react-router-dom'
import StatusPage from './components/StatusPage'

const authState = vi.hoisted(() => ({
  value: { user: null, loading: false, isAdmin: false, isManager: false },
}))

vi.mock('./auth/AuthContext', () => ({
  useAuth: () => authState.value,
}))

import App from './App'

describe('protected routes', () => {
  beforeEach(() => {
    authState.value = { user: null, loading: false, isAdmin: false, isManager: false }
  })

  it('shows a 401 status when a signed-out visitor opens a protected page', () => {
    render(
      <MemoryRouter initialEntries={['/attendance']}>
        <App />
      </MemoryRouter>,
    )

    expect(screen.getByText('401')).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Sign-in required' })).toBeInTheDocument()
  })

  it('shows a 404 status for an unknown route', () => {
    render(
      <MemoryRouter initialEntries={['/not-a-page']}>
        <App />
      </MemoryRouter>,
    )

    expect(screen.getByText('404')).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Page not found' })).toBeInTheDocument()
  })

  it('shows a 403 status when an authenticated user lacks permission', () => {
    render(
      <MemoryRouter>
        <StatusPage code={403} />
      </MemoryRouter>,
    )

    expect(screen.getByText('403')).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Access denied' })).toBeInTheDocument()
  })
})
