// the pace the samples used to play at, 30 of the api's 0.1 apart a second
export const TIME_PER_SECOND = 3

export type Playback = {
  start: number
  end: number
  time: number
  playing: boolean
  // held while the slider is dragged, so playback doesn't pull the thumb away
  scrubbing: boolean
}

export function createPlayback(): Playback {
  return { start: 0, end: 0, time: 0, playing: false, scrubbing: false }
}

export function startPlayback(playback: Playback, start: number, end: number): void {
  playback.start = start
  playback.end = end
  playback.time = start
  playback.playing = true
}

// a new orbit keeps the time, so an edit doesn't send playback back to the start
export function setRange(playback: Playback, start: number, end: number): void {
  playback.start = start
  playback.end = end
  playback.time = Math.min(Math.max(playback.time, start), end)
}

export function advance(playback: Playback, seconds: number): void {
  if (!playback.playing || playback.scrubbing) return
  playback.time = Math.min(playback.time + seconds * TIME_PER_SECOND, playback.end)
  if (playback.time === playback.end) playback.playing = false
}

export function togglePlaying(playback: Playback): void {
  if (playback.playing) {
    playback.playing = false
    return
  }
  if (playback.time === playback.end) playback.time = playback.start
  playback.playing = true
}

export function seek(playback: Playback, time: number): void {
  playback.time = time
}

// the latest step at or before the time, so bodies are only ever where the run put them
export function stepIndex(times: number[], time: number): number {
  let low = 0
  let high = times.length - 1
  while (low < high) {
    const middle = Math.ceil((low + high) / 2)
    if (times[middle] <= time) low = middle
    else high = middle - 1
  }
  return low
}
