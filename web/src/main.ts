import './style.css'
import { Vector3 } from 'three'
import { keyedDerive, randomSystem, startingSystems, validate } from './api/client'
import type {
  BodyValues,
  KeyedDerivation,
  KeyedDeriveRequest,
  SampledPositions,
  StartingSystem,
  Validation,
} from './api/types'
import { stepIndex } from './scene/bodies'
import type { Insets } from './scene/framing'
import {
  type Drawn,
  clearOrbits,
  createView,
  renderView,
  resetCamera,
  resizeView,
  showOrbits,
  showTime,
} from './scene/view'
import { DEFAULT_SPREAD, createBar, disablePlayback, showPlayback, showSeparation } from './ui/bar'
import { createEditor, showSystem } from './ui/editor'
import { type Key, createKeys, masked } from './ui/keys'
import { advance, createPlayback, setRange, startPlayback } from './ui/playback'
import { createSections, showSummary } from './ui/sections'
import { type SystemPicker, createSystemPicker, sentence, showOther } from './ui/systemPicker'
import { createStatus, showStatus } from './ui/status'
import { verdictText } from './ui/verdict'

// how long typing or a held drag has to rest before the system counts as settled
const SETTLE_MS = 400
// how often the status line counts up while a keyed orbit derives
const TICK_MS = 100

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
const bar = createBar(barElement, playback, () => resetCamera(view), spreadChanged)
// about the size of an orbit, until one arrives
const view = createView(canvas, { center: new Vector3(), radius: 2 }, insets())

window.addEventListener('resize', () =>
  resizeView(view, window.innerWidth, window.innerHeight, insets()),
)

let previousFrame = performance.now()
function frame(now: number): void {
  advance(playback, (now - previousFrame) / 1000)
  previousFrame = now
  if (view.orbits.length > 0) {
    showTime(view, playback.time)
    showPlayback(bar, playback)
  }
  showSeparation(bar, separationAt(playback.time))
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
// the secret key and the nonce for the keyed orbit on screen, held only here
let key: Key | null = null
createKeys(
  sections.keys.body,
  (next) => {
    key = next
    showSummary(sections.keys, `Secret key ${masked(next.secret)}`)
    keyed = null
    draw()
    deriveKeyed()
  },
  (text, failed) => showStatus(status, text, failed),
)

// a power of ten the bar offers, sent with every keyed derive
let spread = DEFAULT_SPREAD

function spreadChanged(next: number): void {
  spread = next
  if (key === null) return
  keyed = null
  draw()
  deriveKeyed()
}

// at the latest sample, since the api measures it only there
function separationAt(time: number): number | null {
  if (keyed === null) return null
  const { sample_times, separation } = keyed.derivation
  return separation[stepIndex(sample_times, time)]
}

// what the system is called in the summary and status: a starting system's name, or
// "Random system", either with ", edited" once changed
let name = ''
let picker: SystemPicker
let settleTimer: number | undefined
// the last system sent to be checked, which a keyed orbit is derived from
let settled: BodyValues[] | null = null
let checkedSystem = ''
// the server finishes every run it starts, so one request of each kind at a time; changes made
// meanwhile wait, and only the last of them is sent
let checking = false
let waitingCheck: BodyValues[] | null = null
let deriving = false
let waitingDerive: KeyedDeriveRequest | null = null
let ticker: number | undefined
// what is drawn: the public run from the latest check, and the keyed pair once it is derived
let checked: { system: BodyValues[]; steps: SampledPositions } | null = null
let keyed: { system: BodyValues[]; derivation: KeyedDerivation } | null = null
// a new starting point gets the camera framed on it and playback from the start
let fresh = true

function systemEdited(system: BodyValues[], isSettled: boolean): void {
  name = name.endsWith(', edited') ? name : `${name}, edited`
  showOther(picker, name)
  window.clearTimeout(settleTimer)
  if (isSettled) check(system)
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
  settled = system
  keyed = null
  showStatus(status, `Checking ${name.toLowerCase()}`, false)
  if (checking) waitingCheck = system
  else void runCheck(system)
  deriveKeyed()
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
  if (waitingCheck) {
    const next = waitingCheck
    waitingCheck = null
    void runCheck(next)
    return
  }
  if (answer instanceof Error) {
    checkedSystem = ''
    checked = null
    draw()
    verdict.textContent = ''
    showSummary(sections.system, name)
    showStatus(status, answer.message, true)
    return
  }
  checked = { system, steps: answer.steps }
  const text = verdictText(answer.verdict)
  verdict.textContent = text
  showSummary(sections.system, `${name} · ${text}`)
  draw()
  // with a key set, the keyed orbit's progress has the status line
  if (key === null) showStatus(status, `Showing ${name.toLowerCase()}`, false)
}

// whenever the key or the system changes, while a key is set
function deriveKeyed(): void {
  if (key === null || settled === null) return
  const request = { system: settled, secret: key.secret, spread, nonce: key.nonce }
  if (deriving) waitingDerive = request
  else void runDerive(request)
}

async function runDerive(request: KeyedDeriveRequest): Promise<void> {
  deriving = true
  const started = performance.now()
  const tick = () => {
    const seconds = (performance.now() - started) / 1000
    showStatus(status, `Deriving the keyed orbit, ${seconds.toFixed(1)} s`, false)
  }
  tick()
  window.clearInterval(ticker)
  ticker = window.setInterval(tick, TICK_MS)
  let answer: KeyedDerivation | Error
  try {
    answer = await keyedDerive(request)
  } catch (error) {
    answer = error as Error
  }
  deriving = false
  window.clearInterval(ticker)
  if (waitingDerive) {
    const next = waitingDerive
    waitingDerive = null
    void runDerive(next)
    return
  }
  // the reason a system can't be keyed comes back as the error's message
  if (answer instanceof Error) {
    showStatus(status, answer.message, true)
    return
  }
  keyed = { system: request.system, derivation: answer }
  draw()
  showStatus(status, derivedText(answer), false)
}

function derivedText({ rejections, derive_seconds }: KeyedDerivation): string {
  const seconds = `in ${derive_seconds.toPrecision(2)} s`
  if (rejections.length === 0) return `Derived the keyed orbit ${seconds}`
  const candidates = rejections.length === 1 ? 'candidate' : 'candidates'
  return `Derived the keyed orbit ${seconds}, after ${rejections.length} rejected ${candidates}`
}

// the public orbit is faint while a key is set, under the keyed orbit once there is one
function draw(): void {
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
    drawn = [{ steps: checked.steps, faint: key !== null }]
  } else {
    clearDrawing()
    return
  }
  // a stall in the warm-up leaves nothing to draw
  drawn = drawn.filter(({ steps }) => steps.times.length > 0)
  if (drawn.length === 0) {
    clearDrawing()
    return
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
    resetCamera(view)
    fresh = false
  } else {
    setRange(playback, start, end)
  }
}

function clearDrawing(): void {
  clearOrbits(view)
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
