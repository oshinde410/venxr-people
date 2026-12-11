import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'

const mocks = vi.hoisted(() => ({ post: vi.fn(), put: vi.fn(), toast: vi.fn() }))

vi.mock('../../api/client', () => ({
  api: { post: mocks.post, put: mocks.put },
  errorMessage: (error) => error?.message || 'Something went wrong.',
}))
vi.mock('../../components/Toast', () => ({ useToast: () => mocks.toast }))
vi.mock('../../components/MapPreview', () => ({ default: () => <div data-testid="map-preview" /> }))
vi.mock('../../hooks/useGeolocation', () => ({
  useGeolocation: () => ({ status: 'idle', locate: vi.fn() }),
  explainGeoError: () => 'Location unavailable',
}))

import OfficeGeofenceEditor from './OfficeGeofenceEditor'

afterEach(() => {
  cleanup()
  vi.clearAllMocks()
})

describe('office geofence editor', () => {
  it('creates an office using the four supplied boundary corners', async () => {
    mocks.post.mockResolvedValue({ data: {} })
    const onChanged = vi.fn()
    render(<OfficeGeofenceEditor open office={null} onClose={vi.fn()} onChanged={onChanged} />)

    fireEvent.change(screen.getByLabelText('Office name'), { target: { value: 'Pune HQ' } })
    const corners = [
      ['18.5207', '73.8562'],
      ['18.5207', '73.8572'],
      ['18.5201', '73.8572'],
      ['18.5201', '73.8562'],
    ]
    corners.forEach(([latitude, longitude], index) => {
      fireEvent.change(screen.getByLabelText(`Corner ${index + 1} latitude`), { target: { value: latitude } })
      fireEvent.change(screen.getByLabelText(`Corner ${index + 1} longitude`), { target: { value: longitude } })
    })

    fireEvent.click(screen.getByRole('button', { name: 'Add office' }))
    await waitFor(() => expect(mocks.post).toHaveBeenCalledWith('/offices', expect.objectContaining({
      name: 'Pune HQ',
      geofence_type: 'POLYGON',
      boundary_buffer_m: 20,
      boundary: corners.map(([latitude, longitude]) => [Number(latitude), Number(longitude)]),
    })))
    expect(onChanged).toHaveBeenCalledOnce()
  })

  it('requires all four corners before allowing save', () => {
    render(<OfficeGeofenceEditor open office={null} onClose={vi.fn()} onChanged={vi.fn()} />)
    fireEvent.change(screen.getByLabelText('Office name'), { target: { value: 'Pune HQ' } })
    expect(screen.getByRole('button', { name: 'Add office' })).toBeDisabled()
  })
})
