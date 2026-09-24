import { beforeEach, describe, expect, it } from 'vitest'
import type { Derivation } from '../../api/types'
import { createConditions, rejectionSummary, showConditions } from '../conditions'

const derivation: Derivation = {
  bodies: [
    { mass: 1.4560312, x: 0.49733, y: -0.012345678, z: 0, vx: 0.368, vy: 0.2539, vz: -1.5 },
    { mass: 0.615, x: -0.8716, y: -0.9809, z: 0.1, vx: -0.54, vy: -0.2987, vz: 0.25 },
    { mass: 0.504, x: 0.1354, y: 0.4381, z: -0.1, vx: 0.0227, vy: -0.0378, vz: 1.25 },
  ],
  trajectory: { times: [10], positions: [[0, 0, 0]] },
  steps: { times: [10], positions: [[0, 0, 0]] },
  keystream: '',
  extractor: 'hashed',
  bytes_per_sample: 32,
  rejections: ['escape', 'leaving', 'escape'],
  derive_seconds: 0.014587,
}

let section: HTMLElement

beforeEach(() => {
  document.body.innerHTML = ''
  section = createConditions(document.body)
  showConditions(section, derivation)
})

function rows(): string[][] {
  return [...section.querySelectorAll('tr')].map((row) =>
    [...row.children].map((cell) => cell.textContent ?? ''),
  )
}

describe('createConditions', () => {
  it('starts out empty, so the panel can hide it', () => {
    expect(createConditions(document.body).childElementCount).toBe(0)
  })
})

describe('showConditions', () => {
  it('is headed by the initial conditions', () => {
    expect(section.querySelector('h2')?.textContent).toBe('Initial conditions')
  })

  it('shows each body with four significant figures', () => {
    expect(rows()[1]).toEqual(['1', '1.456', '0.4973', '-0.01235', '0.000'])
  })

  it('shows positions with masses, then velocities', () => {
    expect(rows().map((row) => row.slice(1))).toEqual([
      ['mass', 'x', 'y', 'z'],
      ['1.456', '0.4973', '-0.01235', '0.000'],
      ['0.6150', '-0.8716', '-0.9809', '0.1000'],
      ['0.5040', '0.1354', '0.4381', '-0.1000'],
      ['', 'vx', 'vy', 'vz'],
      ['', '0.3680', '0.2539', '-1.500'],
      ['', '-0.5400', '-0.2987', '0.2500'],
      ['', '0.02270', '-0.03780', '1.250'],
    ])
  })

  it('colors each row by its body', () => {
    const bodyRows = [...section.querySelectorAll('tr[class]')].map((row) => row.className)
    expect(bodyRows).toEqual(['body-1', 'body-2', 'body-3', 'body-1', 'body-2', 'body-3'])
  })

  it('shows the rejections and the derivation time', () => {
    const lines = [...section.querySelectorAll('p')].map((line) => line.textContent)
    expect(lines).toEqual(['3 candidates rejected: 2 escape, 1 leaving', 'Derived in 0.015 s'])
  })

  it('writes values under 1e-3 with an exponent, so columns stay narrow', () => {
    const tiny = { ...derivation.bodies[0], vy: -0.000070091 }
    showConditions(section, { ...derivation, bodies: [tiny, ...derivation.bodies.slice(1)] })
    expect(rows()[5][3]).toBe('-7.009e-5')
  })

  it('replaces the previous derivation', () => {
    showConditions(section, { ...derivation, rejections: [] })
    expect(section.querySelectorAll('table')).toHaveLength(1)
    expect(section.querySelector('p')?.textContent).toBe('No candidates rejected')
  })
})

describe('rejectionSummary', () => {
  it('counts one rejection in the singular', () => {
    expect(rejectionSummary(['drift'])).toBe('1 candidate rejected: 1 drift')
  })

  it('lists reasons in the order derivation checks them', () => {
    expect(rejectionSummary(['leaving', 'unbound', 'stall', 'unbound'])).toBe(
      '4 candidates rejected: 2 unbound, 1 stall, 1 leaving',
    )
  })
})
