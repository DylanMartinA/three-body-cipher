import { type Playback, seek, togglePlaying } from './playback'

export type Bar = {
  toggle: HTMLButtonElement
  slider: HTMLInputElement
  time: HTMLElement
  spread: HTMLSelectElement
  separation: HTMLElement
}

// what src/threebody/keyed.py allows, from its 1e-7 minimum up, as powers of ten; the static site
// offers the ones it has orbits for
export const SPREADS = [1e-7, 1e-6, 1e-5, 1e-4, 1e-3, 1e-2, 1e-1]
export const DEFAULT_SPREAD = 1e-6

// the controls stay disabled until showPlayback has an orbit to show
export function createBar(
  container: HTMLElement,
  playback: Playback,
  onResetView: () => void,
  onSpread: (spread: number) => void,
  spreads: number[],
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

  const spread = document.createElement('select')
  for (const value of spreads) {
    const option = document.createElement('option')
    option.value = String(value)
    option.text = value.toExponential(0)
    spread.append(option)
  }
  spread.value = String(DEFAULT_SPREAD)
  spread.addEventListener('change', () => onSpread(Number(spread.value)))
  const spreadLabel = document.createElement('label')
  spreadLabel.className = 'bar-label'
  spreadLabel.append('Spread', spread)

  const separationLabel = document.createElement('span')
  separationLabel.className = 'bar-label'
  const separation = document.createElement('span')
  separation.className = 'separation'
  separationLabel.append('Separation', separation)
  showSeparation({ separation }, null)

  const resetView = document.createElement('button')
  resetView.type = 'button'
  resetView.textContent = 'Reset view'
  resetView.addEventListener('click', onResetView)

  container.append(toggle, slider, time, spreadLabel, separationLabel, resetView)
  return { toggle, slider, time, spread, separation }
}

// a ciphertext's header can hold any spread keyed derivation allows, not only the ones offered
export function showSpread(bar: Bar, spread: number): void {
  const value = String(spread)
  if (![...bar.spread.options].some((option) => option.value === value)) {
    const option = document.createElement('option')
    option.value = value
    option.text = spread.toExponential()
    bar.spread.append(option)
  }
  bar.spread.value = value
}

// null while there is no keyed orbit to compare with the public one
export function showSeparation(bar: Pick<Bar, 'separation'>, value: number | null): void {
  bar.separation.textContent = value === null ? '–' : value.toExponential(1)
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
