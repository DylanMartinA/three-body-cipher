import { beforeEach, describe, expect, it, vi } from 'vitest'
import { type Bar, SPREADS, createBar, showPlayback, showSeparation } from '../bar'
import { type Playback, createPlayback, startPlayback } from '../playback'

let playback: Playback
let bar: Bar
let onResetView: () => void
let onSpread: ReturnType<typeof vi.fn<(spread: number) => void>>

beforeEach(() => {
  document.body.innerHTML = ''
  playback = createPlayback()
  onResetView = vi.fn()
  onSpread = vi.fn<(spread: number) => void>()
  bar = createBar(document.body, playback, onResetView, onSpread, SPREADS)
})

function loaded() {
  startPlayback(playback, 10, 10.3)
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
  it('shows the time and spans the slider over the orbit', () => {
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

describe('spread', () => {
  it('offers powers of ten from 1e-7 to 1e-1, starting at 1e-6', () => {
    const options = [...bar.spread.options].map((option) => option.text)
    expect(options).toEqual(['1e-7', '1e-6', '1e-5', '1e-4', '1e-3', '1e-2', '1e-1'])
    expect(bar.spread.value).toBe('0.000001')
  })

  it('hands on the spread chosen', () => {
    bar.spread.value = '0.001'
    bar.spread.dispatchEvent(new Event('change'))
    expect(onSpread).toHaveBeenCalledWith(1e-3)
  })
})

describe('showSeparation', () => {
  it('shows a dash until there is a keyed orbit, then two significant figures', () => {
    expect(bar.separation.textContent).toBe('–')
    showSeparation(bar, 0.000123456)
    expect(bar.separation.textContent).toBe('1.2e-4')
    showSeparation(bar, null)
    expect(bar.separation.textContent).toBe('–')
  })
})
