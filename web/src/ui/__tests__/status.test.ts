import { describe, expect, it } from 'vitest'
import { createStatus, showStatus } from '../status'

describe('status', () => {
  it('announces what happened to screen readers', () => {
    const line = createStatus(document.body)
    showStatus(line, 'Deriving a random key', false)
    expect(line.getAttribute('role')).toBe('status')
    expect(line.textContent).toBe('Deriving a random key')
  })

  it('marks a failure until the next message', () => {
    const line = createStatus(document.body)
    showStatus(line, 'The API is not running', true)
    expect(line.classList.contains('failed')).toBe(true)
    showStatus(line, 'Deriving a random key', false)
    expect(line.classList.contains('failed')).toBe(false)
  })
})
