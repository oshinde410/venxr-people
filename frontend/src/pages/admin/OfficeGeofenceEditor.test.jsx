import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'

const mocks = vi.hoisted(() => ({ post: vi.fn(), put: vi.fn(), toast: vi.fn() }))

vi.mock('../../api/client', () => ({
  api: { post: mocks.post, put: mocks.put },
  errorMessage: (error) => error?.message || 'Something went wrong.',
}))
vi.mock('../../components/Toast', () => ({ useToast: () => mocks.toast }))
vi.mock('./OfficeBoundaryMap', () => ({
  default: ({ drawing, onBoundaryChange }) => (
    <button
      type="button"
      disabled={!drawing}
      onClick={() => onBoundaryChange([
        [18.5207, 73.8562],
        [18.5207, 73.8572],
        [18.5201, 73.8572],
        [18.5201, 73.8562],
      ])}
    >
      Finish rectangle
    </button>
  ),
}))

import OfficeGeofenceEditor from './OfficeGeofenceEditor'

afterEach(() => {
  cleanup()
  vi.clearAllMocks()
})

describe('office geofence editor', () => {
  it('creates an office using four corners drawn on the map', async () => {
    mocks.post.mockResolvedValue({ data: {} })
    const onChanged = vi.fn()
    render(<OfficeGeofenceEditor open office={null} onClose={vi.fn()} onChanged={onChanged} />)

    fireEvent.change(screen.getByLabelText('Office name'), { target: { value: 'Pune HQ' } })
    expect(screen.getByRole('button', { name: 'Add office' })).toBeDisabled()
    fireEvent.click(screen.getByRole('button', { name: 'Draw rectangle' }))
    fireEvent.click(screen.getByRole('button', { name: 'Finish rectangle' }))
    fireEvent.click(screen.getByRole('button', { name: 'Add office' }))
    await waitFor(() => expect(mocks.post).toHaveBeenCalledWith('/offices', expect.objectContaining({
      name: 'Pune HQ',
      geofence_type: 'POLYGON',
      boundary_buffer_m: 20,
      boundary: [
        [18.5207, 73.8562],
        [18.5207, 73.8572],
        [18.5201, 73.8572],
        [18.5201, 73.8562],
      ],
    })))
    expect(onChanged).toHaveBeenCalledOnce()
  })

  it('requires a rectangle drawn on the map before allowing save', () => {
    render(<OfficeGeofenceEditor open office={null} onClose={vi.fn()} onChanged={vi.fn()} />)
    fireEvent.change(screen.getByLabelText('Office name'), { target: { value: 'Pune HQ' } })
    expect(screen.getByRole('button', { name: 'Add office' })).toBeDisabled()
    expect(screen.queryByLabelText(/Corner \d latitude/)).not.toBeInTheDocument()
  })
})
