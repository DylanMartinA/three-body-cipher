import { describe, expect, it } from 'vitest'
import { currentSection } from '../toc'

describe('currentSection', () => {
  it('is the last section whose heading has passed the line', () => {
    expect(currentSection([-900, -300, 120, 800], 240)).toBe(2)
    expect(currentSection([-900, -300, 260, 800], 240)).toBe(1)
  })

  it('is none while the first heading is still below the line', () => {
    expect(currentSection([400, 1200], 240)).toBe(-1)
  })
})
