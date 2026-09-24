import { beforeEach, describe, expect, it, vi } from 'vitest'
import { type Bar, createBar, showPlayback } from '../bar'
import { type Playback, createPlayback, startPlayback } from '../playback'

let playback: Playback
let bar: Bar
let onResetView: () => void

beforeEach(() => {
  document.body.innerHTML = ''
  playback = createPlayback()
  onResetView = vi.fn()
  bar = createBar(document.body, playback, onResetView)
})

function loaded() {
  startPlayback(playback, [10, 10.04, 10.13, 10.3])
  showPlayback(bar, playback)
}

describe('createBar', () => {
  it('keeps the playback controls disabled until there is an orbit', () => {
    expect(bar.toggle.disabled).toBe(true)
    expect(bar.slider.disabled).toBe(true)
  })

  it('resets the view', () => {
    const resetView = [...document.querySelectorAll('button')].find(
      (button) => button.textContent === 'Reset view',
    )
    resetView?.click()
    expect(onResetView).toHaveBeenCalledOnce()
  })

  it('pauses and plays', () => {
    loaded()
    bar.toggle.click()
    expect(playback.playing).toBe(false)
    bar.toggle.click()
    expect(playback.playing).toBe(true)
  })

  it('seeks to a time with the slider', () => {
    loaded()
    bar.slider.value = '10.2'
    bar.slider.dispatchEvent(new Event('input'))
    expect(playback.time).toBe(10.2)
  })

  it('scrubs from pressing the slider until the pointer is released anywhere', () => {
    loaded()
    bar.slider.dispatchEvent(new PointerEvent('pointerdown'))
    expect(playback.scrubbing).toBe(true)
    window.dispatchEvent(new PointerEvent('pointerup'))
    expect(playback.scrubbing).toBe(false)
  })
})

describe('showPlayback', () => {
  it('shows the time and spans the slider from the first step to the last', () => {
    loaded()
    playback.time = 10.2
    showPlayback(bar, playback)
    expect(bar.time.textContent).toBe('t = 10.2')
    expect([bar.slider.min, bar.slider.max, bar.slider.value]).toEqual(['10', '10.3', '10.2'])
  })

  it('labels the toggle with what it will do', () => {
    loaded()
    expect(bar.toggle.textContent).toBe('Pause')
    playback.playing = false
    showPlayback(bar, playback)
    expect(bar.toggle.textContent).toBe('Play')
  })
})
