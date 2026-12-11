import { act, cleanup, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

const mocks = vi.hoisted(() => ({
  post: vi.fn(),
  locate: vi.fn(),
  reset: vi.fn(),
  toast: vi.fn(),
}))

vi.mock('../api/client', () => ({ api: { post: mocks.post } }))
vi.mock('../auth/AuthContext', () => ({
  useAuth: () => ({
    user: {
      id: 1,
      location_consent_at: '2025-12-10T04:30:00Z',
      auto_attendance_consent_at: '2025-12-10T04:30:00Z',
    },
  }),
}))
vi.mock('../hooks/useApi', () => ({ useOnline: () => true }))
vi.mock('../hooks/useGeolocation', () => ({
  useGeolocation: () => ({ locate: mocks.locate, reset: mocks.reset }),
}))
vi.mock('./Toast', () => ({ useToast: () => mocks.toast }))

import AutoAttendanceMonitor from './AutoAttendanceMonitor'

afterEach(() => {
  cleanup()
  vi.clearAllMocks()
})

beforeEach(() => {
  Object.defineProperty(document, 'visibilityState', { configurable: true, value: 'visible' })
})

describe('automatic attendance monitor', () => {
  it('submits a GPS sample and refreshes attendance when the server punches in', async () => {
    const position = { latitude: 18.52, longitude: 73.85, accuracy_m: 12 }
    mocks.locate.mockResolvedValue(position)
    mocks.post.mockResolvedValue({ data: { action: 'CHECKED_IN' } })
    const onChanged = vi.fn()
    window.addEventListener('venxr:attendance-change', onChanged)

    const { unmount } = render(<AutoAttendanceMonitor />)
    await waitFor(() => expect(mocks.post).toHaveBeenCalledWith(
      '/attendance/auto-attendance/sample',
      { position, location_status: 'CAPTURED' },
    ))
    await waitFor(() => expect(onChanged).toHaveBeenCalledOnce())
    expect(mocks.toast).toHaveBeenCalledWith('Automatically checked in inside the office boundary.')

    unmount()
    window.removeEventListener('venxr:attendance-change', onChanged)
  })

  it('reports a denied GPS sample as unavailable', async () => {
    mocks.locate.mockRejectedValue({ code: 'DENIED' })
    mocks.post.mockResolvedValue({ data: { action: 'NONE' } })
    const { unmount } = render(<AutoAttendanceMonitor />)

    await waitFor(() => expect(mocks.post).toHaveBeenCalledWith(
      '/attendance/auto-attendance/sample',
      { position: null, location_status: 'DENIED' },
    ))
    unmount()
  })

  it('shows and counts down the server-reported automatic checkout grace period', async () => {
    mocks.locate.mockResolvedValue({ latitude: 18.52, longitude: 73.85, accuracy_m: 12 })
    mocks.post.mockResolvedValue({
      data: { action: 'NONE', state: 'OUTSIDE', checkout_in_seconds: 120 },
    })
    render(<AutoAttendanceMonitor />)

    await waitFor(() => expect(screen.getByRole('status').textContent).toContain('02:00'))
    await act(async () => {
      await new Promise((resolve) => setTimeout(resolve, 1050))
    })
    expect(screen.getByRole('status').textContent).toContain('01:59')
  })

  it('does not request GPS while the app is hidden', async () => {
    Object.defineProperty(document, 'visibilityState', { configurable: true, value: 'hidden' })
    const { unmount } = render(<AutoAttendanceMonitor />)
    await new Promise((resolve) => setTimeout(resolve, 20))
    expect(mocks.locate).not.toHaveBeenCalled()
    expect(mocks.post).not.toHaveBeenCalled()
    unmount()
  })
})
