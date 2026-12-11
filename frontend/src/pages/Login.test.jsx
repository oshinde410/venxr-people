import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

const mocks = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn() }))

vi.mock('../api/client', () => ({
  api: { get: mocks.get, post: mocks.post },
  errorMessage: (error) => error?.message || 'Something went wrong.',
}))
vi.mock('../auth/AuthContext', () => ({
  useAuth: () => ({ user: null, login: vi.fn(), acceptToken: vi.fn() }),
}))

import Login from './Login'

beforeEach(() => {
  window.localStorage.setItem('venxr-onboarding-complete', 'true')
  URL.createObjectURL = vi.fn(() => 'blob:preview')
  URL.revokeObjectURL = vi.fn()
  mocks.get.mockImplementation((url, config) => {
    if (url === '/auth/google/config') return Promise.resolve({ data: { client_id: null } })
    if (url === '/branding') {
      const known = config.params.email_domain === 'acme.com'
      return Promise.resolve({ data: known ? { company_name: 'Acme' } : {} })
    }
    return Promise.reject(new Error(`Unexpected GET ${url}`))
  })
  mocks.post.mockResolvedValue({ data: { message: 'Registration submitted.' } })
})

afterEach(() => {
  cleanup()
  vi.clearAllMocks()
})

function fillAccountStep(email) {
  fireEvent.click(screen.getByRole('tab', { name: 'Register' }))
  fireEvent.change(screen.getByLabelText('Full name'), { target: { value: 'New Person' } })
  fireEvent.change(screen.getByLabelText('Work email'), { target: { value: email } })
  fireEvent.change(screen.getByLabelText('Password'), { target: { value: 'a-secure-password' } })
}

describe('registration', () => {
  it('keeps Next disabled until the email belongs to a known organization', async () => {
    render(<MemoryRouter><Login /></MemoryRouter>)
    fillAccountStep('new@unknown.com')

    await screen.findByText(/No organization uses this email domain/)
    expect(screen.getByRole('button', { name: 'Next' })).toBeDisabled()

    fireEvent.change(screen.getByLabelText('Work email'), { target: { value: 'new@acme.com' } })
    await waitFor(() => expect(screen.getByRole('button', { name: 'Next' })).toBeEnabled())
  })

  it('collects birth date, phone and photo on the second step and submits them', async () => {
    render(<MemoryRouter><Login /></MemoryRouter>)
    fillAccountStep('new@acme.com')
    await waitFor(() => expect(screen.getByRole('button', { name: 'Next' })).toBeEnabled())
    fireEvent.click(screen.getByRole('button', { name: 'Next' }))

    const submit = screen.getByRole('button', { name: 'Request access' })
    expect(submit).toBeDisabled()
    fireEvent.change(screen.getByLabelText('Birth date'), { target: { value: '1995-04-12' } })
    fireEvent.change(screen.getByLabelText('Phone number'), { target: { value: '+91 98765 43210' } })
    const photo = new File(['png'], 'me.png', { type: 'image/png' })
    fireEvent.change(screen.getByLabelText('Profile photo'), { target: { files: [photo] } })
    expect(submit).toBeEnabled()
    fireEvent.click(submit)

    await screen.findByText('Registration submitted.')
    const [url, form] = mocks.post.mock.calls[0]
    expect(url).toBe('/auth/register-with-profile')
    expect(form.get('email')).toBe('new@acme.com')
    expect(form.get('birth_date')).toBe('1995-04-12')
    expect(form.get('phone')).toBe('+91 98765 43210')
    expect(form.get('profile_image')).toBe(photo)
  })
})
