import { describe, expect, it } from 'vitest'
import type { SampledPositions } from '../../api/types'
import { fitDistance, regionOf } from '../framing'

const noInsets = { left: 0, right: 0, bottom: 0 }

describe('fitDistance', () => {
  it('fits the vertical field of view in a wide viewport', () => {
    expect(fitDistance(2, 60, 1600, 900, noInsets)).toBeCloseTo(4)
  })

  it('fits the horizontal field of view in a tall viewport', () => {
    const halfHorizontal = Math.atan(Math.tan(Math.PI / 6) * 0.5)
    expect(fitDistance(2, 60, 500, 1000, noInsets)).toBeCloseTo(2 / Math.sin(halfHorizontal))
  })

  it('fits only the part the insets leave uncovered', () => {
    const covered = fitDistance(1, 40, 1280, 720, { left: 0, right: 372, bottom: 64 })
    expect(covered).toBeGreaterThan(fitDistance(1, 40, 1280, 720, noInsets))
  })

  it('treats insets that leave a square as a square viewport', () => {
    const covered = fitDistance(1, 40, 1000, 600, { left: 0, right: 400, bottom: 0 })
    expect(covered).toBeCloseTo(fitDistance(1, 40, 600, 600, noInsets))
  })

  it('takes the left and right insets together', () => {
    const covered = fitDistance(1, 40, 1000, 600, { left: 150, right: 250, bottom: 0 })
    expect(covered).toBeCloseTo(fitDistance(1, 40, 600, 600, noInsets))
  })
})

// one body's drawn steps, as the api sends them
function track(times: number[], points: number[][]): SampledPositions {
  return { times, positions: [points.flat()] }
}

describe('regionOf', () => {
  it('centers on the box the bodies spend their time in, out to its farthest step', () => {
    // a unit circle in the xy plane at z = 2, evenly in time
    const angles = Array.from({ length: 41 }, (_, index) => (index * Math.PI) / 20)
    const region = regionOf([
      track(
        angles.map((_, index) => index / 4),
        angles.map((angle) => [Math.cos(angle), Math.sin(angle), 2]),
      ),
    ])
    expect(region.center.x).toBeCloseTo(0, 1)
    expect(region.center.y).toBeCloseTo(0, 1)
    expect(region.center.z).toBe(2)
    expect(region.radius).toBeGreaterThan(0.9)
    expect(region.radius).toBeLessThanOrEqual(1)
  })

  it('leaves out a brief excursion', () => {
    // a unit circle for ten time units, then one short step out to x = 50
    const angles = Array.from({ length: 41 }, (_, index) => (index * Math.PI) / 20)
    const times = [...angles.map((_, index) => index / 4), 10.1]
    const points = [...angles.map((angle) => [Math.cos(angle), Math.sin(angle), 0]), [50, 0, 0]]
    expect(regionOf([track(times, points)]).radius).toBeLessThanOrEqual(1)
  })

  it('weighs each step by the time around it, not by how many steps there are', () => {
    // nearly ten time units from x = -1 to 1, then twenty steps crowded at x = 10 in the last 0.3
    const crowded = Array.from({ length: 20 }, (_, index) => 9.71 + 0.015 * index)
    const region = regionOf([
      track(
        [0, 4.85, 9.7, ...crowded],
        [[-1, 0, 0], [0, 0, 0], [1, 0, 0], ...crowded.map(() => [10, 0, 0])],
      ),
    ])
    expect(region.center.x).toBe(0)
    expect(region.radius).toBe(1)
  })

  it('takes every run drawn together, the keyed one as much as the public one', () => {
    const times = [0, 1, 2]
    const at = (x: number) =>
      track(
        times,
        times.map(() => [x, 0, 0]),
      )
    const region = regionOf([at(0), at(4)])
    expect(region.center.toArray()).toEqual([2, 0, 0])
    expect(region.radius).toBe(2)
  })

  it('never reaches past the full extent, though a body leaves for good', () => {
    // two bodies stay at the origin while the third flies out to x = 20
    const times = Array.from({ length: 21 }, (_, index) => index)
    const region = regionOf([
      {
        times,
        positions: [
          times.flatMap(() => [0, 0, 0]),
          times.flatMap(() => [0, 0, 0]),
          times.flatMap((time) => [time, 0, 0]),
        ],
      },
    ])
    expect(region.center.x - region.radius).toBeGreaterThanOrEqual(0)
    expect(region.center.x + region.radius).toBeLessThanOrEqual(20)
    expect(region.radius).toBeLessThan(10)
  })
})
