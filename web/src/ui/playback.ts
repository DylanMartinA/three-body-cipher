// the pace the samples used to play at, 30 of the api's 0.1 apart a second
export const TIME_PER_SECOND = 3

export type Playback = {
  // the recorded steps' times
  times: number[]
  time: number
  playing: boolean
  // held while the slider is dragged, so playback doesn't pull the thumb away
  scrubbing: boolean
}

export function createPlayback(): Playback {
  return { times: [], time: 0, playing: false, scrubbing: false }
}

export function startPlayback(playback: Playback, times: number[]): void {
  playback.times = times
  playback.time = times[0]
  playback.playing = true
}

export function advance(playback: Playback, seconds: number): void {
  if (!playback.playing || playback.scrubbing) return
  const end = playback.times[playback.times.length - 1]
  playback.time = Math.min(playback.time + seconds * TIME_PER_SECOND, end)
  if (playback.time === end) playback.playing = false
}

export function togglePlaying(playback: Playback): void {
  if (playback.playing) {
    playback.playing = false
    return
  }
  if (playback.time === playback.times[playback.times.length - 1]) {
    playback.time = playback.times[0]
  }
  playback.playing = true
}

export function seek(playback: Playback, time: number): void {
  playback.time = time
}

// the latest step at or before the current time, so bodies are only ever where the run put them
export function stepIndex(playback: Playback): number {
  const { times, time } = playback
  let low = 0
  let high = times.length - 1
  while (low < high) {
    const middle = Math.ceil((low + high) / 2)
    if (times[middle] <= time) low = middle
    else high = middle - 1
  }
  return low
}
