import './style.css'
import { Vector3 } from 'three'
import { startingSystems, validate } from './api/client'
import type { Insets } from './scene/framing'
import { createView, renderView, resetCamera, resizeView, showOrbit, showStep } from './scene/view'
import { createBar, showPlayback } from './ui/bar'
import { createEditor, showSystem } from './ui/editor'
import { advance, createPlayback, startPlayback, stepIndex } from './ui/playback'
import { createSections, showSummary } from './ui/sections'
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
// about the size of an orbit, until one arrives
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

const sections = createSections(panel)
const status = createStatus(panel)
const systemName = document.createElement('p')
sections.system.body.append(systemName)
let startingName = ''
const editor = createEditor(sections.system.body, 3, () => {
  const name = `${sentence(startingName)}, edited`
  systemName.textContent = name
  showSummary(sections.system, name)
})
showSummary(sections.keys, 'No secret key')
showSummary(sections.message, 'Empty')

// the api's names are lowercase
function sentence(text: string): string {
  return text.charAt(0).toUpperCase() + text.slice(1)
}

async function start(): Promise<void> {
  showStatus(status, 'Loading starting systems', false)
  try {
    const [first] = await startingSystems()
    const validation = await validate({ system: first.system })
    showOrbit(
      view,
      first.system.map((body) => body.mass),
      validation.steps.positions,
    )
    startPlayback(playback, validation.steps.times)
    startingName = first.name
    showSystem(editor, first.system)
    systemName.textContent = sentence(first.name)
    showSummary(sections.system, sentence(first.name))
    showStatus(status, `Showing ${first.name}`, false)
  } catch (error) {
    showStatus(status, (error as Error).message, true)
  }
}

void start()
