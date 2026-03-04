// a whole number of display frames per sample at 60 and 120 Hz, so samples step evenly;
// 3 time units a second at the api's 0.1 per sample
export const SAMPLES_PER_SECOND = 30

export type Playback = {
  times: number[]
  // in samples, fractional between frames
  position: number
  playing: boolean
  // held while the slider is dragged, so playback doesn't pull the thumb away
  scrubbing: boolean
}

export function createPlayback(): Playback {
  return { times: [], position: 0, playing: false, scrubbing: false }
}

export function startPlayback(playback: Playback, times: number[]): void {
  playback.times = times
  playback.position = 0
  playback.playing = true
}

export function advance(playback: Playback, seconds: number): void {
  if (!playback.playing || playback.scrubbing) return
  const last = playback.times.length - 1
  playback.position = Math.min(playback.position + seconds * SAMPLES_PER_SECOND, last)
  if (playback.position === last) playback.playing = false
}

export function togglePlaying(playback: Playback): void {
  if (playback.playing) {
    playback.playing = false
    return
  }
  if (sampleIndex(playback) === playback.times.length - 1) playback.position = 0
  playback.playing = true
}

export function seek(playback: Playback, index: number): void {
  playback.position = index
}

export function sampleIndex(playback: Playback): number {
  return Math.floor(playback.position)
}
