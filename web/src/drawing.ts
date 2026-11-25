import { Vector3 } from 'three'
import type { BodyValues, KeyedDeriveRequest, KeyedOrbit, SampledPositions } from './api/types'
import type { Insets } from './scene/framing'
import {
  type Drawn,
  type OrbitView,
  clearOrbits,
  createView,
  renderView,
  resetCamera,
  resizeView,
  showOrbits,
  showTime,
} from './scene/view'
import { type Bar, disablePlayback, showPlayback } from './ui/bar'
import { type Playback, advance, setRange, startPlayback } from './ui/playback'

// the public run from the latest check, and the keyed pair with the system it came from. A secret
// key's keyed pair keeps the request that derived it; a public key message's came with its
// ciphertext, from a one-time key the page never holds
export type Checked = { system: BodyValues[]; steps: SampledPositions }
export type Keyed = {
  system: BodyValues[]
  derivation: KeyedOrbit
  request: KeyedDeriveRequest | null
}

// fit sizes the view to the canvas and to whatever covers the scene now
export type Stage = { view: OrbitView; playback: Playback; bar: Bar; fit: () => void }

export function createStage(
  canvas: HTMLCanvasElement,
  panel: HTMLElement,
  barElement: HTMLElement,
  playback: Playback,
  bar: Bar,
  // the static page's guide, in the top left corner while it is open
  card?: HTMLElement,
): Stage {
  // measured on the canvas, since the page can scroll; a panel or card that sits under the scene,
  // as on a phone, covers none of it
  function insets(): Insets {
    const scene = canvas.getBoundingClientRect()
    const side = panel.getBoundingClientRect()
    const corner = card && !card.hidden ? card.getBoundingClientRect() : null
    return {
      left: corner && corner.top < scene.bottom ? corner.right - scene.left : 0,
      right: side.top < scene.bottom ? scene.right - side.left : 0,
      bottom: scene.bottom - barElement.getBoundingClientRect().top,
    }
  }
  function fit(): void {
    resizeView(view, canvas.clientWidth, canvas.clientHeight, insets())
  }
  // about the size of an orbit, until one arrives
  const view = createView(canvas, { center: new Vector3(), radius: 2 }, insets())
  window.addEventListener('resize', fit)
  return { view, playback, bar, fit }
}

// frames the camera on every orbit drawn, for whatever covers the scene now; opening or closing the
// card in between leaves the camera where it is
export function frameStage(stage: Stage): void {
  stage.fit()
  resetCamera(stage.view)
}

// onFrame shows whatever else follows the playback time
export function runFrames(stage: Stage, onFrame: (time: number) => void): void {
  const { view, playback, bar } = stage
  let previousFrame = performance.now()
  function frame(now: number): void {
    advance(playback, (now - previousFrame) / 1000)
    previousFrame = now
    if (view.orbits.length > 0) {
      showTime(view, playback.time)
      showPlayback(bar, playback)
    }
    onFrame(playback.time)
    renderView(view)
    requestAnimationFrame(frame)
  }
  requestAnimationFrame(frame)
}

// the public orbit is faint while a key is set, under the keyed orbit once there is one; fresh
// frames the camera on the orbit and plays it from the start. False when there was nothing to draw
export function drawOrbits(
  stage: Stage,
  checked: Checked | null,
  keyed: Keyed | null,
  keySet: boolean,
  fresh: boolean,
): boolean {
  const { view, playback } = stage
  let system: BodyValues[]
  let drawn: Drawn[]
  if (keyed) {
    system = keyed.system
    drawn = [
      { steps: keyed.derivation.public_steps, faint: true },
      { steps: keyed.derivation.keyed_steps, faint: false },
    ]
  } else if (checked) {
    system = checked.system
    drawn = [{ steps: checked.steps, faint: keySet }]
  } else {
    clearDrawing(stage)
    return false
  }
  // a stall in the warm-up leaves nothing to draw
  drawn = drawn.filter(({ steps }) => steps.times.length > 0)
  if (drawn.length === 0) {
    clearDrawing(stage)
    return false
  }
  showOrbits(
    view,
    system.map((body) => body.mass),
    drawn,
  )
  const start = Math.min(...drawn.map(({ steps }) => steps.times[0]))
  const end = Math.max(...drawn.map(({ steps }) => steps.times[steps.times.length - 1]))
  if (fresh) {
    startPlayback(playback, start, end)
    frameStage(stage)
  } else {
    setRange(playback, start, end)
  }
  return true
}

function clearDrawing({ view, playback, bar }: Stage): void {
  clearOrbits(view)
  playback.playing = false
  disablePlayback(bar)
}
