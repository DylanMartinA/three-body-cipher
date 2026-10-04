import { afterEach, describe, expect, it, vi } from 'vitest'
import { createStatus, showProgress, showStatus } from '../status'

afterEach(() => {
  vi.useRealTimers()
})

describe('status', () => {
  it('announces what happened to screen readers', () => {
    const status = createStatus(document.body)
    showStatus(status, 'Deriving a random key', false)
    expect(status.line.getAttribute('role')).toBe('status')
    expect(status.line.textContent).toBe('Deriving a random key')
  })

  it('marks a failure until the next message', () => {
    const status = createStatus(document.body)
    showStatus(status, 'The API is not running', true)
    expect(status.line.classList.contains('failed')).toBe(true)
    showStatus(status, 'Deriving a random key', false)
    expect(status.line.classList.contains('failed')).toBe(false)
  })

  it('counts the seconds of something slow until the next message', () => {
    vi.useFakeTimers()
    const status = createStatus(document.body)
    showProgress(status, 'Encrypting')
    expect(status.line.textContent).toBe('Encrypting, 0.0 s')
    vi.advanceTimersByTime(1200)
    expect(status.line.textContent).toBe('Encrypting, 1.2 s')
    showStatus(status, 'Encrypted 5 bytes', false)
    vi.advanceTimersByTime(500)
    expect(status.line.textContent).toBe('Encrypted 5 bytes')
  })
})
