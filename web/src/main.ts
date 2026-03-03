import './style.css'
import { Vector3 } from 'three'
import type { Insets } from './scene/framing'
import {
  createView,
  renderView,
  resetCamera,
  resizeView,
  showOrbit,
  showSample,
} from './scene/view'
import { createBar } from './ui/bar'

type PresetRun = {
  bodies: { mass: number }[]
  original: { times: number[]; positions: number[][] }
}

const canvas = document.getElementById('scene') as HTMLCanvasElement
const bar = document.getElementById('bar') as HTMLElement

function insets(): Insets {
  return { right: 0, bottom: window.innerHeight - bar.getBoundingClientRect().top }
}

createBar(bar, { onResetView: () => resetCamera(view) })
// about the size of the preset orbits, until one arrives
const view = createView(canvas, { center: new Vector3(), radius: 2 }, insets())

window.addEventListener('resize', () =>
  resizeView(view, window.innerWidth, window.innerHeight, insets()),
)

function frame(): void {
  renderView(view)
  requestAnimationFrame(frame)
}
requestAnimationFrame(frame)

const response = await fetch('/api/run', {
  method: 'POST',
  headers: { 'content-type': 'application/json' },
  body: JSON.stringify({ preset: 'figure eight' }),
})
if (!response.ok) throw new Error(`/api/run answered ${response.status}`)
const run = (await response.json()) as PresetRun
showOrbit(
  view,
  run.bodies.map((body) => body.mass),
  run.original.positions,
)
showSample(view, run.original.times.length - 1)
