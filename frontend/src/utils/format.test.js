import { describe, expect, it } from 'vitest'
import { formatMinutes, formatMoney, statusLabel } from './format'

describe('format utilities', () => {
  it('formats work time without negative values', () => {
    expect(formatMinutes(0)).toBe('00:00')
    expect(formatMinutes(65)).toBe('01:05')
    expect(formatMinutes(-5)).toBe('00:00')
  })

  it('formats Indian currency and statuses', () => {
    expect(formatMoney(450)).toContain('450')
    expect(statusLabel('PENDING_MANAGER')).toBe('Pending manager')
  })
})
