import './style.css'
import { Vector3 } from 'three'
import { runTwins } from './api/client'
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
import { advance, createPlayback, sampleIndex, startPlayback } from './ui/playback'

const canvas = document.getElementById('scene') as HTMLCanvasElement
const barElement = document.getElementById('bar') as HTMLElement

function insets(): Insets {
  return { right: 0, bottom: window.innerHeight - barElement.getBoundingClientRect().top }
}

const playback = createPlayback()
const bar = createBar(barElement, playback, () => resetCamera(view))
// about the size of the preset orbits, until one arrives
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

const run = await runTwins({ preset: 'figure eight' })
showOrbit(
  view,
  run.bodies.map((body) => body.mass),
  run.original.positions,
)
startPlayback(playback, run.original.times)
