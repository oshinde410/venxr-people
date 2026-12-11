import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'

const mocks = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn(), put: vi.fn(), toast: vi.fn() }))

vi.mock('../../api/client', () => ({
  api: { get: mocks.get, post: mocks.post, put: mocks.put, delete: vi.fn() },
  errorMessage: (error) => error?.message || 'Something went wrong.',
}))
vi.mock('../../components/Toast', () => ({ useToast: () => mocks.toast }))
vi.mock('../../components/MapPreview', () => ({ default: () => <div data-testid="map" /> }))

import OfficeEditor from './OfficeEditor'

afterEach(() => {
  cleanup()
  vi.clearAllMocks()
})

describe('office editor', () => {
  it('saves a rectangle from four corners, accepting "lat, lng" pasted into one box', async () => {
    mocks.post.mockResolvedValue({ data: {} })
    const onChanged = vi.fn()
    render(<OfficeEditor open office={null} onClose={vi.fn()} onChanged={onChanged} />)

    fireEvent.change(screen.getByLabelText('Office name'), { target: { value: 'Pune HQ' } })
    fireEvent.click(screen.getByRole('button', { name: 'Rectangle (4 corners)' }))
    const corners = [['18.5207', '73.8562'], ['18.5207', '73.8572'], ['18.5201', '73.8572'], ['18.5201', '73.8562']]
    corners.forEach(([lat, lng], index) => {
      fireEvent.change(screen.getByLabelText(`Corner ${index + 1} latitude`), { target: { value: `${lat}, ${lng}` } })
    })
    expect(screen.getByLabelText('Corner 2 longitude')).toHaveValue('73.8572')
    expect(screen.getByText('Save the office first, then open it again to add its Wi-Fi network.')).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: 'Add office' }))
    await waitFor(() => expect(mocks.post).toHaveBeenCalledWith('/offices', expect.objectContaining({
      name: 'Pune HQ',
      geofence_type: 'POLYGON',
      boundary_buffer_m: 20,
      boundary: corners.map(([lat, lng]) => [Number(lat), Number(lng)]),
    })))
    expect(onChanged).toHaveBeenCalled()
  })

  it('registers an SSID and BSSID for an existing office', async () => {
    const office = {
      id: 7, name: 'Pune HQ', address: '', geofence_type: 'CIRCLE', latitude: 18.52, longitude: 73.85,
      radius_m: 100, boundary: null, boundary_buffer_m: 20, wifi_min_rssi: -70, is_active: true, networks: [],
    }
    mocks.post.mockResolvedValue({ data: { id: 1, ssid: 'Venxr Office', bssid: '10:22:33:44:55:66' } })
    render(<OfficeEditor open office={office} onClose={vi.fn()} onChanged={vi.fn()} />)

    fireEvent.change(screen.getByLabelText('Wi-Fi name (SSID)'), { target: { value: 'Venxr Office' } })
    fireEvent.change(screen.getByLabelText('Access point BSSID'), { target: { value: '10:22:33:44:55:66' } })
    fireEvent.click(screen.getByRole('button', { name: 'Add access point' }))
    await waitFor(() => expect(mocks.post).toHaveBeenCalledWith('/offices/7/networks', {
      ssid: 'Venxr Office',
      bssid: '10:22:33:44:55:66',
    }))
    expect(await screen.findByText('10:22:33:44:55:66')).toBeInTheDocument()
  })
})
