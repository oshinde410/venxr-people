import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'

const mocks = vi.hoisted(() => ({ post: vi.fn(), put: vi.fn(), delete: vi.fn(), toast: vi.fn() }))

vi.mock('../../api/client', () => ({
  api: { post: mocks.post, put: mocks.put, delete: mocks.delete },
  errorMessage: (error) => error?.message || 'Something went wrong.',
}))
vi.mock('../../components/Toast', () => ({ useToast: () => mocks.toast }))

import OfficeWifiManager from './OfficeWifiManager'

describe('HR office Wi-Fi manager', () => {
  beforeEach(() => vi.clearAllMocks())

  it('lets HR save the office signal threshold and add an access point', async () => {
    const offices = {
      data: [{
        id: 7,
        name: 'Pune HQ',
        wifi_min_rssi: -70,
        networks: [],
      }],
      loading: false,
      error: null,
      setData: vi.fn(),
    }
    mocks.put.mockResolvedValue({ data: { wifi_min_rssi: -65 } })
    mocks.post.mockResolvedValue({
      data: { id: 2, ssid: 'Venxr Office', bssid: '10:22:33:44:55:66' },
    })
    render(<OfficeWifiManager offices={offices} />)

    fireEvent.change(await screen.findByLabelText('Minimum signal (dBm)'), { target: { value: '-65' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save threshold' }))
    await waitFor(() => expect(mocks.put).toHaveBeenCalledWith(
      '/offices/7/wifi-settings', { wifi_min_rssi: -65 },
    ))

    fireEvent.change(screen.getByLabelText('Wi-Fi name (SSID)'), { target: { value: 'Venxr Office' } })
    fireEvent.change(screen.getByLabelText('Access point BSSID'), { target: { value: '10:22:33:44:55:66' } })
    fireEvent.click(screen.getByRole('button', { name: 'Add access point' }))
    await waitFor(() => expect(mocks.post).toHaveBeenCalledWith('/offices/7/networks', {
      ssid: 'Venxr Office',
      bssid: '10:22:33:44:55:66',
    }))
    expect(offices.setData).toHaveBeenCalled()
  })
})
