import { describe, expect, it } from 'vitest'
import { bodyRadius, createBodies, placeBodies } from '../bodies'

describe('bodyRadius', () => {
  it('scales with the orbit', () => {
    expect(bodyRadius(1, 1, 10)).toBeCloseTo(10 * bodyRadius(1, 1, 1))
  })

  it('doubles the radius for eight times the mass', () => {
    expect(bodyRadius(8, 8, 1)).toBeCloseTo(2 * bodyRadius(1, 8, 1))
  })
})

describe('placeBodies', () => {
  const tracks = [
    [0, 0, 0, 1, 2, 3, 4, 5, 6],
    [9, 9, 9, 8, 8, 8, 7, 7, 7],
  ]
  const bodies = createBodies([1, 2], tracks, ['#ffffff', '#000000'], 1)

  it('puts each sphere at its sample', () => {
    placeBodies(bodies, 1)
    expect(bodies.map((body) => body.sphere.position.toArray())).toEqual([
      [1, 2, 3],
      [8, 8, 8],
    ])
  })

  it('draws each trail up to and including the sample', () => {
    placeBodies(bodies, 2)
    expect(bodies.map((body) => body.trail.geometry.drawRange.count)).toEqual([3, 3])
  })
})
