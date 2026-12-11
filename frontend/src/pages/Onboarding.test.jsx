import { fireEvent, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup } from '@testing-library/react'
import Onboarding from './Onboarding'

afterEach(cleanup)

describe('onboarding screens', () => {
  it('moves through the introduction and completes from the final screen', () => {
    const onComplete = vi.fn()
    render(<Onboarding onComplete={onComplete} />)

    expect(screen.getByRole('heading', { name: 'Check in with one tap' })).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Next' }))
    expect(screen.getByRole('heading', { name: 'Leave and WFH in under a minute' })).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Next' }))
    expect(screen.getByRole('heading', { name: 'Your location stays yours' })).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Get started' }))

    expect(onComplete).toHaveBeenCalledOnce()
  })

  it('allows the introduction to be skipped', () => {
    const onComplete = vi.fn()
    render(<Onboarding onComplete={onComplete} />)

    fireEvent.click(screen.getByRole('button', { name: 'Skip' }))

    expect(onComplete).toHaveBeenCalledOnce()
  })
})
