import './style.css'
import { Vector3 } from 'three'
import { randomSystem, startingSystems, validate } from './api/client'
import type { BodyValues, StartingSystem, Validation } from './api/types'
import type { Insets } from './scene/framing'
import {
  clearOrbit,
  createView,
  renderView,
  resetCamera,
  resizeView,
  showOrbit,
  showStep,
} from './scene/view'
import { createBar, disablePlayback, showPlayback } from './ui/bar'
import { createEditor, showSystem } from './ui/editor'
import { createKeys, masked } from './ui/keys'
import { advance, createPlayback, setRange, startPlayback, stepIndex } from './ui/playback'
import { createSections, showSummary } from './ui/sections'
import { type SystemPicker, createSystemPicker, sentence, showOther } from './ui/systemPicker'
import { createStatus, showStatus } from './ui/status'
import { verdictText } from './ui/verdict'

// how long typing or a held drag has to rest before the system counts as settled
const SETTLE_MS = 400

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
// the drawn orbit's step times, empty while nothing is drawn
let stepTimes: number[] = []

window.addEventListener('resize', () =>
  resizeView(view, window.innerWidth, window.innerHeight, insets()),
)

let previousFrame = performance.now()
function frame(now: number): void {
  advance(playback, (now - previousFrame) / 1000)
  previousFrame = now
  if (stepTimes.length > 0) {
    showStep(view, stepIndex(stepTimes, playback.time))
    showPlayback(bar, playback)
  }
  renderView(view)
  requestAnimationFrame(frame)
}
requestAnimationFrame(frame)

const sections = createSections(panel)
const status = createStatus(panel)
const editor = createEditor(sections.system.body, 3, systemEdited)
const verdict = document.createElement('p')
verdict.className = 'verdict'
sections.system.body.append(verdict)
showSummary(sections.keys, 'No secret key')
showSummary(sections.message, 'Empty')
createKeys(
  sections.keys.body,
  (key) => showSummary(sections.keys, `Secret key ${masked(key.secret)}`),
  (text, failed) => showStatus(status, text, failed),
)

// what the system is called in the summary and status: a starting system's name, or
// "Random system", either with ", edited" once changed
let name = ''
let picker: SystemPicker
let settleTimer: number | undefined
let checkedSystem = ''
// the server finishes every run it starts, so one check at a time; edits made meanwhile wait,
// and only the last of them is sent
let checking = false
let waiting: BodyValues[] | null = null
// a new starting point gets the camera framed on it and playback from the start
let fresh = true

function systemEdited(system: BodyValues[], settled: boolean): void {
  name = name.endsWith(', edited') ? name : `${name}, edited`
  showOther(picker, name)
  window.clearTimeout(settleTimer)
  if (settled) check(system)
  else settleTimer = window.setTimeout(() => check(system), SETTLE_MS)
}

function startFrom(system: BodyValues[]): void {
  window.clearTimeout(settleTimer)
  showSystem(editor, system)
  fresh = true
  check(system)
}

function pick(starting: StartingSystem): void {
  name = sentence(starting.name)
  startFrom(starting.system)
}

async function pickRandom(): Promise<void> {
  showStatus(status, 'Drawing a random system', false)
  try {
    const system = await randomSystem()
    name = 'Random system'
    showOther(picker, name)
    startFrom(system)
  } catch (error) {
    showStatus(status, (error as Error).message, true)
  }
}

function check(system: BodyValues[]): void {
  // a release right after a pause would send the same system again
  const sent = JSON.stringify(system)
  if (sent === checkedSystem) return
  checkedSystem = sent
  showStatus(status, `Checking ${name.toLowerCase()}`, false)
  if (checking) waiting = system
  else void runCheck(system)
}

async function runCheck(system: BodyValues[]): Promise<void> {
  checking = true
  let answer: Validation | Error
  try {
    answer = await validate({ system })
  } catch (error) {
    answer = error as Error
  }
  checking = false
  // an answer for a system that has since changed is never shown
  if (waiting) {
    const next = waiting
    waiting = null
    void runCheck(next)
    return
  }
  if (answer instanceof Error) {
    checkedSystem = ''
    clearDrawing()
    verdict.textContent = ''
    showSummary(sections.system, name)
    showStatus(status, answer.message, true)
    return
  }
  showValidation(system, answer)
  showStatus(status, `Showing ${name.toLowerCase()}`, false)
}

function showValidation(system: BodyValues[], validation: Validation): void {
  const { steps } = validation
  const text = verdictText(validation.verdict)
  verdict.textContent = text
  showSummary(sections.system, `${name} · ${text}`)
  // a stall in the warm-up leaves nothing to draw
  if (steps.times.length === 0) {
    clearDrawing()
    return
  }
  showOrbit(
    view,
    system.map((body) => body.mass),
    steps.positions,
  )
  stepTimes = steps.times
  const [start, end] = [steps.times[0], steps.times[steps.times.length - 1]]
  if (fresh) {
    startPlayback(playback, start, end)
    resetCamera(view)
    fresh = false
  } else {
    setRange(playback, start, end)
  }
}

function clearDrawing(): void {
  stepTimes = []
  clearOrbit(view)
  playback.playing = false
  disablePlayback(bar)
}

async function start(): Promise<void> {
  showStatus(status, 'Loading starting systems', false)
  try {
    const systems = await startingSystems()
    picker = createSystemPicker(sections.system.body, systems, pick, () => void pickRandom())
    pick(systems[0])
  } catch (error) {
    showStatus(status, (error as Error).message, true)
  }
}

void start()
