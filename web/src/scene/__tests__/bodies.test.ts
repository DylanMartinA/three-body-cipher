import { describe, expect, it } from 'vitest'
import { FAINT_ORDER, bodyRadius, createOrbit, faintColor, placeOrbit, stepIndex } from '../bodies'

describe('bodyRadius', () => {
  it('scales with the orbit', () => {
    expect(bodyRadius(1, 1, 10)).toBeCloseTo(10 * bodyRadius(1, 1, 1))
  })

  it('doubles the radius for eight times the mass', () => {
    expect(bodyRadius(8, 8, 1)).toBeCloseTo(2 * bodyRadius(1, 8, 1))
  })
})

describe('stepIndex', () => {
  // uneven, as integrator steps are, crowding where a close pass would be
  const times = [10, 10.4, 11, 11.01, 11.02, 11.5, 13, 20]

  it.each([
    [10, 0],
    [10.39, 0],
    [10.4, 1],
    [11.015, 3],
    [11.02, 4],
    [12.9, 5],
    [19.99, 6],
    [20, 7],
  ])('at t = %f is the latest step at or before it, step %i', (time, index) => {
    expect(stepIndex(times, time)).toBe(index)
  })
})

describe('placeOrbit', () => {
  const tracks = [
    [0, 0, 0, 1, 2, 3, 4, 5, 6],
    [9, 9, 9, 8, 8, 8, 7, 7, 7],
  ]
  const times = [10, 10.3, 11]

  it('puts each sphere at its latest step and draws its trail up to it', () => {
    const orbit = createOrbit([1, 2], times, tracks, ['#ffffff', '#000000'], 1, false)
    placeOrbit(orbit, 10.9)
    expect(orbit.bodies.map((body) => body.sphere.position.toArray())).toEqual([
      [1, 2, 3],
      [8, 8, 8],
    ])
    expect(orbit.bodies.map((body) => body.trail.geometry.drawRange.count)).toEqual([2, 2])
  })

  it('draws a faint orbit solid, under the bright one and writing no depth', () => {
    const faint = createOrbit([1, 2], times, tracks, ['#4d4d4d', '#000000'], 1, true)
    const bright = createOrbit([1, 2], times, tracks, ['#ffffff', '#000000'], 1, false)
    for (const { sphere, trail } of faint.bodies) {
      expect([sphere.material.transparent, trail.material.transparent]).toEqual([false, false])
      expect([sphere.material.depthWrite, trail.material.depthWrite]).toEqual([false, false])
      expect([sphere.renderOrder, trail.renderOrder]).toEqual([FAINT_ORDER, FAINT_ORDER])
    }
    expect(faint.bodies[0].trail.material.color.getHexString()).toBe('4d4d4d')
    expect(bright.bodies[0].trail.material.depthWrite).toBe(true)
    expect(bright.bodies[0].trail.renderOrder).toBeGreaterThan(FAINT_ORDER)
  })
})

describe('faintColor', () => {
  it('goes 30% of the way from the background to the color, channel by channel', () => {
    expect(faintColor('#ffffff', '#000000')).toBe('#4d4d4d')
    expect(faintColor('#e6557a', '#0b0c0e')).toBe('#4d222e')
  })
})
