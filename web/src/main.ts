import './style.css'
import { Vector3 } from 'three'
import { demoKeys, derive } from './api/client'
import type { Key } from './api/types'
import type { Insets } from './scene/framing'
import {
  createView,
  renderView,
  resetCamera,
  resizeView,
  showOrbit,
  showSample,
} from './scene/view'
import { createBar, showPlayback } from './ui/bar'
import { createConditions, showConditions } from './ui/conditions'
import { createKeyPicker } from './ui/keyPicker'
import { advance, createPlayback, sampleIndex, startPlayback } from './ui/playback'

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
    showSample(view, sampleIndex(playback))
    showPlayback(bar, playback)
  }
  renderView(view)
  requestAnimationFrame(frame)
}
requestAnimationFrame(frame)

async function chooseKey(key: Key): Promise<void> {
  const derivation = await derive({ key })
  showOrbit(
    view,
    derivation.bodies.map((body) => body.mass),
    derivation.trajectory.positions,
  )
  startPlayback(playback, derivation.trajectory.times)
  showConditions(conditions, derivation)
}

const keys = await demoKeys()
createKeyPicker(panel, keys, (key) => void chooseKey(key))
const conditions = createConditions(panel)
await chooseKey({ demo_seed: keys.seeds[0], demo_nonce: keys.nonces[0].name })
