import { describe, expect, it } from 'vitest'
import { fitDistance, regionOf } from '../framing'

const noInsets = { right: 0, bottom: 0 }

describe('fitDistance', () => {
  it('fits the vertical field of view in a wide viewport', () => {
    expect(fitDistance(2, 60, 1600, 900, noInsets)).toBeCloseTo(4)
  })

  it('fits the horizontal field of view in a tall viewport', () => {
    const halfHorizontal = Math.atan(Math.tan(Math.PI / 6) * 0.5)
    expect(fitDistance(2, 60, 500, 1000, noInsets)).toBeCloseTo(2 / Math.sin(halfHorizontal))
  })

  it('fits only the part the insets leave uncovered', () => {
    const covered = fitDistance(1, 40, 1280, 720, { right: 372, bottom: 64 })
    expect(covered).toBeGreaterThan(fitDistance(1, 40, 1280, 720, noInsets))
  })

  it('treats insets that leave a square as a square viewport', () => {
    const covered = fitDistance(1, 40, 1000, 600, { right: 400, bottom: 0 })
    expect(covered).toBeCloseTo(fitDistance(1, 40, 600, 600, noInsets))
  })
})

describe('regionOf', () => {
  it('centers on the bounding box of every track', () => {
    const region = regionOf([
      [0, 0, 0, 2, 0, 0],
      [0, 4, 0, 0, 0, 2],
    ])
    expect(region.center.toArray()).toEqual([1, 2, 1])
  })

  it('reaches the farthest sample rather than the corners of the box', () => {
    const region = regionOf([
      [-1, 0, 0, 1, 0, 0],
      [0, -1, 0, 0, 1, 0],
    ])
    expect(region.radius).toBeCloseTo(1)
  })
})
