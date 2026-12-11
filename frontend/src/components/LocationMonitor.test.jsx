import { render, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'

const mocks = vi.hoisted(() => ({
  get: vi.fn(),
  post: vi.fn(),
  locate: vi.fn(),
  reset: vi.fn(),
  toast: vi.fn(),
}))

vi.mock('../api/client', () => ({ api: { get: mocks.get, post: mocks.post }, API_BASE_URL: '/api' }))
vi.mock('../auth/AuthContext', () => ({ useAuth: () => ({ user: { id: 1 } }) }))
vi.mock('../hooks/useApi', () => ({ useOnline: () => true }))
vi.mock('../hooks/useGeolocation', () => ({
  useGeolocation: () => ({ locate: mocks.locate, reset: mocks.reset }),
}))
vi.mock('./Toast', () => ({ useToast: () => mocks.toast }))

import LocationMonitor from './LocationMonitor'

describe('scheduled location monitor notifications', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    Object.defineProperty(document, 'visibilityState', { configurable: true, value: 'visible' })
  })

  it('logs a failed scheduled request without showing an error toast', async () => {
    mocks.get.mockRejectedValue({ response: { status: 503 }, code: 'ERR_NETWORK' })
    const warning = vi.spyOn(console, 'warn').mockImplementation(() => {})
    const { unmount } = render(<LocationMonitor />)

    await waitFor(() => expect(warning).toHaveBeenCalledWith(
      'Scheduled location check could not be completed; it will retry while the app is open.',
      { status: 503, code: 'ERR_NETWORK' },
    ))
    expect(mocks.toast).not.toHaveBeenCalled()
    unmount()
    warning.mockRestore()
  })

  it('reports an unavailable GPS fix without showing an error toast', async () => {
    mocks.get.mockResolvedValue({
      data: {
        active: true,
        next_check_at: new Date(Date.now() - 1000).toISOString(),
        server_time: new Date().toISOString(),
      },
    })
    mocks.locate.mockRejectedValue({ code: 'DENIED' })
    mocks.post.mockResolvedValue({ data: { hr_notified: false } })
    const warning = vi.spyOn(console, 'warn').mockImplementation(() => {})
    const { unmount } = render(<LocationMonitor />)

    await waitFor(() => expect(mocks.post).toHaveBeenCalledWith('/attendance/location-monitor/check', {
      position: null,
      location_status: 'DENIED',
    }))
    expect(warning).toHaveBeenCalledWith('Scheduled location check could not get a GPS fix.', 'DENIED')
    expect(mocks.toast).not.toHaveBeenCalled()
    unmount()
    warning.mockRestore()
  })

  it('takes a presence sample when it is due and announces leaving the office', async () => {
    const now = Date.now()
    mocks.get.mockResolvedValue({
      data: {
        active: true,
        server_time: new Date(now).toISOString(),
        next_check_at: new Date(now + 60 * 60_000).toISOString(),
        presence_active: true,
        presence_next_at: new Date(now - 1000).toISOString(),
      },
    })
    const position = { latitude: 18.53, longitude: 73.86, accuracy_m: 12 }
    mocks.locate.mockResolvedValue(position)
    const presence = { outside_minutes: 0, currently_outside: true, periods: [] }
    mocks.post.mockResolvedValue({ data: { result: 'OUTSIDE', source: 'GPS', presence } })
    const events = []
    const listener = (event) => events.push(event.detail)
    window.addEventListener('venxr:presence', listener)
    const { unmount } = render(<LocationMonitor />)

    await waitFor(() => expect(mocks.post).toHaveBeenCalledWith('/attendance/location-monitor/presence', {
      position,
      location_status: 'CAPTURED',
    }))
    expect(mocks.post).not.toHaveBeenCalledWith('/attendance/location-monitor/check', expect.anything())
    await waitFor(() => expect(mocks.toast).toHaveBeenCalledWith(
      'You appear to be outside the office. Time outside is being recorded until you are back.',
    ))
    expect(events).toEqual([{ result: 'OUTSIDE', presence }])
    window.removeEventListener('venxr:presence', listener)
    unmount()
  })
})
