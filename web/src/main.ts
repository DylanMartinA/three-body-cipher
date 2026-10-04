import './style.css'
import { keyedDerive, keyedEncrypt, randomSystem, startingSystems, validate } from './api/client'
import { createQueue, enqueue } from './api/queue'
import type {
  BodyValues,
  KeyedDerivation,
  KeyedDeriveRequest,
  Sealed,
  StartingSystem,
  Validation,
} from './api/types'
import { type Checked, type Keyed, createStage, drawOrbits, runFrames } from './drawing'
import { stepIndex } from './scene/bodies'
import { resetCamera } from './scene/view'
import { DEFAULT_SPREAD, createBar, showSeparation } from './ui/bar'
import { createEditor, showSystem } from './ui/editor'
import { type Key, createKeys, freshNonce, masked, showNonce } from './ui/keys'
import { createMessage, messageBytes, showCiphertext, showEncrypt } from './ui/message'
import { createPlayback } from './ui/playback'
import { createSections, showSummary } from './ui/sections'
import { type SystemPicker, createSystemPicker, sentence, showOther } from './ui/systemPicker'
import { createStatus, showProgress, showStatus } from './ui/status'
import { verdictText } from './ui/verdict'

// how long typing or a held drag has to rest before the system counts as settled
const SETTLE_MS = 400

const canvas = document.getElementById('scene') as HTMLCanvasElement
const panel = document.getElementById('panel') as HTMLElement
const barElement = document.getElementById('bar') as HTMLElement

const playback = createPlayback()
const bar = createBar(barElement, playback, () => resetCamera(stage.view), spreadChanged)
const stage = createStage(canvas, panel, barElement, playback, bar)
runFrames(stage, (time) => showSeparation(bar, separationAt(time)))

const sections = createSections(panel)
const status = createStatus(panel)
const report = (text: string, failed: boolean) => showStatus(status, text, failed)
const editor = createEditor(sections.system.body, 3, systemEdited)
const verdict = document.createElement('p')
verdict.className = 'verdict'
sections.system.body.append(verdict)
showSummary(sections.keys, 'No secret key')
showSummary(sections.message, 'Empty')
// the secret key and the nonce for the keyed orbit on screen, held only here
let key: Key | null = null
const keys = createKeys(
  sections.keys.body,
  (next) => {
    key = next
    showKeySummary(next)
    rederive()
  },
  report,
)
const message = createMessage(sections.message.body, messageEdited, encrypt, report)

// a power of ten the bar offers, sent with every keyed derive
let spread = DEFAULT_SPREAD

function spreadChanged(next: number): void {
  spread = next
  if (key === null) return
  rederive()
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
let checked: Checked | null = null
let keyed: Keyed | null = null
// a new starting point gets the camera framed on it and playback from the start
let fresh = true
// every nonce that has encrypted a message, so none encrypts a second
const usedNonces = new Set<string>()
// a message to encrypt once the keyed orbit for a fresh nonce is derived
let waitingMessage: string | null = null
let encrypting = false

const checks = createQueue((system: BodyValues[]) => validate({ system }), checkAnswered)
const derives = createQueue((request: KeyedDeriveRequest) => {
  showProgress(status, 'Deriving the keyed orbit')
  return keyedDerive(request)
}, deriveAnswered)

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
  showEncryptState()
  // with a key set, the keyed orbit's progress has the status line
  if (key === null) showStatus(status, `Checking ${name.toLowerCase()}`, false)
  enqueue(checks, system)
  deriveKeyed()
}

function checkAnswered(system: BodyValues[], answer: Validation | Error): void {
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
  if (key === null) showStatus(status, `Showing ${name.toLowerCase()}`, false)
}

// after the key, nonce or spread changes, for the system already checked
function rederive(): void {
  keyed = null
  draw()
  showEncryptState()
  deriveKeyed()
}

// whenever the key or the system changes, while a key is set
function deriveKeyed(): void {
  if (key === null || settled === null) return
  enqueue(derives, { system: settled, secret: key.secret, spread, nonce: key.nonce })
}

function deriveAnswered(request: KeyedDeriveRequest, answer: KeyedDerivation | Error): void {
  // the reason a system can't be keyed comes back as the error's message
  if (answer instanceof Error) {
    showStatus(status, answer.message, true)
    waitingMessage = null
    showEncryptState()
    return
  }
  keyed = { request, derivation: answer }
  draw()
  showEncryptState()
  if (waitingMessage === null) {
    showStatus(status, derivedText(answer), false)
    return
  }
  const text = waitingMessage
  waitingMessage = null
  void sendEncrypt(keyed.request, text, true)
}

function derivedText({ rejections, derive_seconds }: KeyedDerivation): string {
  const seconds = `in ${derive_seconds.toPrecision(2)} s`
  if (rejections.length === 0) return `Derived the keyed orbit ${seconds}`
  const candidates = rejections.length === 1 ? 'candidate' : 'candidates'
  return `Derived the keyed orbit ${seconds}, after ${rejections.length} rejected ${candidates}`
}

function showKeySummary({ secret, nonce }: Key): void {
  showSummary(sections.keys, `Secret key ${masked(secret)} · nonce ${masked(nonce)}`)
}

function messageEdited(): void {
  showSummary(sections.message, message.text.value || 'Empty')
  showEncryptState()
}

function showEncryptState(): void {
  showEncrypt(message, {
    keySet: key !== null,
    cap: keyed === null ? null : keyed.derivation.keystream.length / 2,
    busy: encrypting || waitingMessage !== null,
  })
}

// with the request that derived the keyed orbit on screen, so the ciphertext matches it
function encrypt(text: string): void {
  if (key === null || keyed === null) return
  if (!usedNonces.has(keyed.request.nonce)) {
    void sendEncrypt(keyed.request, text, false)
    return
  }
  // a nonce never encrypts two messages, so a fresh one gets its keyed orbit first
  waitingMessage = text
  key = { ...key, nonce: freshNonce() }
  showNonce(keys, key.nonce)
  showKeySummary(key)
  rederive()
}

async function sendEncrypt(
  request: KeyedDeriveRequest,
  text: string,
  afterFreshNonce: boolean,
): Promise<void> {
  usedNonces.add(request.nonce)
  encrypting = true
  showEncryptState()
  showProgress(status, 'Encrypting')
  let answer: Sealed | Error
  try {
    answer = await keyedEncrypt({ ...request, message: text })
  } catch (error) {
    answer = error as Error
  }
  encrypting = false
  showEncryptState()
  if (answer instanceof Error) {
    showStatus(status, answer.message, true)
    return
  }
  showCiphertext(message, answer.ciphertext)
  const bytes = messageBytes(text)
  const encrypted = `Encrypted ${bytes} ${bytes === 1 ? 'byte' : 'bytes'}`
  showStatus(status, afterFreshNonce ? `${encrypted} with a fresh nonce` : encrypted, false)
}

function draw(): void {
  if (drawOrbits(stage, checked, keyed, key !== null, fresh)) fresh = false
}

async function start(): Promise<void> {
  showEncryptState()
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
