import './style.css'
import { Vector3 } from 'three'
import { demoKeys, derive } from './api/client'
import type { DemoKeys, Derivation } from './api/types'
import { keyChooser } from './keyChooser'
import type { Insets } from './scene/framing'
import { createView, renderView, resetCamera, resizeView, showOrbit, showStep } from './scene/view'
import { createBar, showPlayback } from './ui/bar'
import { createConditions, showConditions } from './ui/conditions'
import { createKeyPicker } from './ui/keyPicker'
import { advance, createPlayback, startPlayback, stepIndex } from './ui/playback'
import { createStatus, showStatus } from './ui/status'

const canvas = document.getElementById('scene') as HTMLCanvasElement
const panel = document.getElementById('panel') as HTMLElement
const barElement = document.getElementById('bar') as HTMLElement

function insets(): Insets {
  return {
    right: window.innerWidth - panel.getBoundingClientRect().left,
    bottom: window.innerHeight - barElement.getBoundingClientRect().top,
  }
}

const playback = createPlayback()
const bar = createBar(barElement, playback, () => resetCamera(view))
// about the size of a derived orbit, until one arrives
const view = createView(canvas, { center: new Vector3(), radius: 2 }, insets())

window.addEventListener('resize', () =>
  resizeView(view, window.innerWidth, window.innerHeight, insets()),
)

let previousFrame = performance.now()
function frame(now: number): void {
  advance(playback, (now - previousFrame) / 1000)
  previousFrame = now
  if (playback.times.length > 0) {
    showStep(view, stepIndex(playback))
    showPlayback(bar, playback)
  }
  renderView(view)
  requestAnimationFrame(frame)
}
requestAnimationFrame(frame)

const status = createStatus(panel)
const conditions = createConditions(panel)

// drawn from every step of the run, so trails follow it between samples
function showDerivation(derivation: Derivation): void {
  showOrbit(
    view,
    derivation.bodies.map((body) => body.mass),
    derivation.steps.positions,
  )
  startPlayback(playback, derivation.steps.times)
  showConditions(conditions, derivation)
}

const chooseKey = keyChooser({
  derive: (key) => derive({ key }),
  show: showDerivation,
  report: (text, failed) => showStatus(status, text, failed),
})

async function start(): Promise<void> {
  showStatus(status, 'Loading demo keys', false)
  let keys: DemoKeys
  try {
    keys = await demoKeys()
  } catch (error) {
    showStatus(status, (error as Error).message, true)
    return
  }
  panel.prepend(createKeyPicker(keys, (key) => void chooseKey(key)))
  await chooseKey({ demo_seed: keys.seeds[0], demo_nonce: keys.nonces[0].name })
}

void start()
