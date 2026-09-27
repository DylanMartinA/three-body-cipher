import { type Playback, seek, togglePlaying } from './playback'

export type Bar = { toggle: HTMLButtonElement; slider: HTMLInputElement; time: HTMLElement }

// the controls stay disabled until showPlayback has an orbit to show
export function createBar(
  container: HTMLElement,
  playback: Playback,
  onResetView: () => void,
): Bar {
  const toggle = document.createElement('button')
  toggle.type = 'button'
  toggle.className = 'toggle'
  toggle.textContent = 'Play'
  toggle.disabled = true
  toggle.addEventListener('click', () => togglePlaying(playback))

  const slider = document.createElement('input')
  slider.type = 'range'
  slider.className = 'slider'
  slider.min = '0'
  slider.max = '0'
  // the api's sample interval, so the arrow keys move a sample at a time
  slider.step = '0.1'
  slider.disabled = true
  slider.setAttribute('aria-label', 'Time')
  slider.addEventListener('input', () => seek(playback, slider.valueAsNumber))
  slider.addEventListener('pointerdown', () => {
    playback.scrubbing = true
  })
  // the pointer can be released anywhere once a drag has started
  for (const type of ['pointerup', 'pointercancel']) {
    window.addEventListener(type, () => {
      playback.scrubbing = false
    })
  }

  const time = document.createElement('span')
  time.className = 'time'

  const resetView = document.createElement('button')
  resetView.type = 'button'
  resetView.textContent = 'Reset view'
  resetView.addEventListener('click', onResetView)

  container.append(toggle, slider, time, resetView)
  return { toggle, slider, time }
}

// while there is no orbit to play
export function disablePlayback(bar: Bar): void {
  bar.toggle.disabled = true
  bar.slider.disabled = true
}

export function showPlayback(bar: Bar, playback: Playback): void {
  bar.toggle.disabled = false
  bar.toggle.textContent = playback.playing ? 'Pause' : 'Play'
  bar.slider.disabled = false
  bar.slider.min = String(playback.start)
  bar.slider.max = String(playback.end)
  bar.slider.value = String(playback.time)
  bar.time.textContent = `t = ${playback.time.toFixed(1)}`
}
