import { describe, expect, it } from 'vitest'
import { verdictText } from '../verdict'

describe('verdictText', () => {
  it('calls a system that passes every check usable', () => {
    expect(verdictText({ reason: null, body_index: null, time: null })).toBe('Usable')
  })

  it('says why an unbound system is no use', () => {
    expect(verdictText({ reason: 'unbound', body_index: null, time: null })).toBe(
      'Unbound, so the bodies fly apart',
    )
  })

  it('gives the time to a tenth, or the warm-up when there is none', () => {
    expect(verdictText({ reason: 'stall', body_index: null, time: 23.46 })).toBe(
      'The integrator stalls at t = 23.5',
    )
    expect(verdictText({ reason: 'drift', body_index: null, time: null })).toBe(
      'Energy drifts during the warm-up',
    )
  })

  it('counts bodies from 1, as the editor does', () => {
    expect(verdictText({ reason: 'escape', body_index: 0, time: null })).toBe(
      'Body 1 escapes during the warm-up',
    )
    expect(verdictText({ reason: 'leaving', body_index: 2, time: 41.04 })).toBe(
      'Body 3 leaves at t = 41.0',
    )
  })
})
