import { describe, expect, it } from 'vitest'
import {
  SAMPLES_PER_SECOND,
  advance,
  createPlayback,
  sampleIndex,
  seek,
  startPlayback,
  togglePlaying,
} from '../playback'

const times = Array.from({ length: 101 }, (_, index) => index / 10)

function started() {
  const playback = createPlayback()
  startPlayback(playback, times)
  return playback
}

describe('playback', () => {
  it('starts playing from the first sample', () => {
    const playback = started()
    expect(playback.playing).toBe(true)
    expect(sampleIndex(playback)).toBe(0)
  })

  it('advances by the playback rate', () => {
    const playback = started()
    advance(playback, 1)
    expect(sampleIndex(playback)).toBe(SAMPLES_PER_SECOND)
  })

  it('holds a sample until the next one is due', () => {
    const playback = started()
    advance(playback, 0.9 / SAMPLES_PER_SECOND)
    expect(sampleIndex(playback)).toBe(0)
  })

  it('stops on the last sample', () => {
    const playback = started()
    advance(playback, 60)
    expect(sampleIndex(playback)).toBe(100)
    expect(playback.playing).toBe(false)
  })

  it('stays on the current frame while paused', () => {
    const playback = started()
    advance(playback, 1)
    togglePlaying(playback)
    advance(playback, 1)
    expect(sampleIndex(playback)).toBe(SAMPLES_PER_SECOND)
    expect(playback.playing).toBe(false)
  })

  it('starts over when played from the end', () => {
    const playback = started()
    advance(playback, 60)
    togglePlaying(playback)
    expect(playback.playing).toBe(true)
    expect(sampleIndex(playback)).toBe(0)
  })

  it('carries on from wherever it is sought to', () => {
    const playback = started()
    seek(playback, 50)
    advance(playback, 1)
    expect(sampleIndex(playback)).toBe(50 + SAMPLES_PER_SECOND)
  })

  it('holds still while scrubbing', () => {
    const playback = started()
    playback.scrubbing = true
    seek(playback, 40)
    advance(playback, 1)
    expect(sampleIndex(playback)).toBe(40)
    expect(playback.playing).toBe(true)
  })
})
