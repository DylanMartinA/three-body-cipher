import { TOUCH } from 'three'
import type { OrbitControls } from 'three/addons/controls/OrbitControls.js'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { scrollPastScene } from '../gestures'

let scene: HTMLElement
let canvas: HTMLCanvasElement
let controls: { touches: OrbitControls['touches'] }
// what OrbitControls, listening on the canvas, would get
let reached: WheelEvent[]

function wheel(key: 'ctrlKey' | 'metaKey' | null = null): WheelEvent {
  const event = new WheelEvent('wheel', { bubbles: true, cancelable: true, deltaY: 100 })
  // happy-dom's WheelEvent leaves the modifier keys out of its init
  if (key !== null) Object.defineProperty(event, key, { value: true })
  canvas.dispatchEvent(event)
  return event
}

function hint(): HTMLElement {
  return scene.querySelector('.scene-hint') as HTMLElement
}

beforeEach(() => {
  vi.useFakeTimers()
  scene = document.createElement('div')
  canvas = document.createElement('canvas')
  scene.append(canvas)
  document.body.replaceChildren(scene)
  reached = []
  canvas.addEventListener('wheel', (event) => reached.push(event))
  controls = { touches: { ONE: TOUCH.ROTATE, TWO: TOUCH.DOLLY_PAN } }
  scrollPastScene(scene, canvas, controls as OrbitControls)
})

afterEach(() => {
  vi.useRealTimers()
})

describe('scrollPastScene', () => {
  it('lets a plain wheel scroll the page instead of zooming', () => {
    const event = wheel()
    expect(reached).toEqual([])
    expect(event.defaultPrevented).toBe(false)
  })

  it('zooms with ctrl or cmd and the wheel, as a trackpad pinch sends it', () => {
    wheel('ctrlKey')
    wheel('metaKey')
    expect(reached).toHaveLength(2)
  })

  it('says how to zoom the first time the wheel scrolls past, then lets the hint fade', () => {
    wheel()
    expect(hint().textContent).toMatch(/^Use (⌘|Ctrl) \+ scroll to zoom$/)
    expect(hint().classList.contains('shown')).toBe(true)
    vi.advanceTimersByTime(1500)
    expect(hint().classList.contains('shown')).toBe(false)
    wheel()
    expect(hint().classList.contains('shown')).toBe(false)
  })

  it('leaves one finger to the page and gives two fingers rotating and zooming', () => {
    expect(controls.touches).toEqual({ ONE: null, TWO: TOUCH.DOLLY_ROTATE })
    expect(canvas.style.touchAction).toBe('pan-y')
    canvas.dispatchEvent(new PointerEvent('pointerdown', { pointerType: 'touch' }))
    expect(hint().textContent).toBe('Use two fingers to rotate and zoom')
  })

  it('gives no hint for a mouse press, which still rotates', () => {
    canvas.dispatchEvent(new PointerEvent('pointerdown', { pointerType: 'mouse' }))
    expect(hint().classList.contains('shown')).toBe(false)
  })
})
