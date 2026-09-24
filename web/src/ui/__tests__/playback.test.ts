import { describe, expect, it } from 'vitest'
import {
  TIME_PER_SECOND,
  advance,
  createPlayback,
  seek,
  startPlayback,
  stepIndex,
  togglePlaying,
} from '../playback'

// uneven, as integrator steps are, crowding where a close pass would be
const times = [10, 10.4, 11, 11.01, 11.02, 11.5, 13, 20]

function started() {
  const playback = createPlayback()
  startPlayback(playback, times)
  return playback
}

describe('playback', () => {
  it('starts playing from the first step', () => {
    const playback = started()
    expect(playback.playing).toBe(true)
    expect(playback.time).toBe(10)
    expect(stepIndex(playback)).toBe(0)
  })

  it('advances time smoothly at the playback rate', () => {
    const playback = started()
    advance(playback, 0.1)
    expect(playback.time).toBeCloseTo(10 + 0.1 * TIME_PER_SECOND)
    advance(playback, 0.1)
    expect(playback.time).toBeCloseTo(10 + 0.2 * TIME_PER_SECOND)
  })

  it('stops at the last step', () => {
    const playback = started()
    advance(playback, 60)
    expect(playback.time).toBe(20)
    expect(stepIndex(playback)).toBe(times.length - 1)
    expect(playback.playing).toBe(false)
  })

  it('stays put while paused', () => {
    const playback = started()
    advance(playback, 0.5)
    togglePlaying(playback)
    advance(playback, 1)
    expect(playback.time).toBeCloseTo(10 + 0.5 * TIME_PER_SECOND)
    expect(playback.playing).toBe(false)
  })

  it('starts over when played from the end', () => {
    const playback = started()
    advance(playback, 60)
    togglePlaying(playback)
    expect(playback.playing).toBe(true)
    expect(playback.time).toBe(10)
  })

  it('carries on from wherever it is sought to', () => {
    const playback = started()
    seek(playback, 12)
    advance(playback, 1)
    expect(playback.time).toBeCloseTo(12 + TIME_PER_SECOND)
  })

  it('holds still while scrubbing', () => {
    const playback = started()
    playback.scrubbing = true
    seek(playback, 11.2)
    advance(playback, 1)
    expect(playback.time).toBe(11.2)
    expect(playback.playing).toBe(true)
  })
})

describe('stepIndex', () => {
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
    const playback = started()
    seek(playback, time)
    expect(stepIndex(playback)).toBe(index)
  })
})
