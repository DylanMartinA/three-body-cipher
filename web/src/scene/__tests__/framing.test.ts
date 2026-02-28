import { describe, expect, it } from 'vitest'
import { fitDistance } from '../framing'

describe('fitDistance', () => {
  it('fits the vertical field of view in a wide viewport', () => {
    expect(fitDistance(2, 60, 16 / 9)).toBeCloseTo(4)
  })

  it('fits the horizontal field of view in a tall viewport', () => {
    const halfHorizontal = Math.atan(Math.tan(Math.PI / 6) * 0.5)
    expect(fitDistance(2, 60, 0.5)).toBeCloseTo(2 / Math.sin(halfHorizontal))
  })

  it('scales with the radius', () => {
    expect(fitDistance(3, 40, 1.5)).toBeCloseTo(3 * fitDistance(1, 40, 1.5))
  })
})
