import './style.css'
import { keyedDerive, randomSystem, startingSystems, validate } from './api/client'
import { createQueue, enqueue } from './api/queue'
import type {
  BodyValues,
  KeyedDerivation,
  KeyedDeriveRequest,
  KeyedOpened,
  PublicKeyEncryptRequest,
  PublicKeyOpened,
  StartingSystem,
  Validation,
} from './api/types'
import { type Checked, type Keyed, createStage, drawOrbits, runFrames } from './drawing'
import {
  createFlows,
  decrypt,
  decryptWithPrivateKey,
  encrypt,
  encryptToPublicKey,
  encryptWaiting,
  formatOf,
  isBusy,
} from './flows'
import type { Keypair } from './keypair'
import { stepIndex } from './scene/bodies'
import { resetCamera } from './scene/view'
import { DEFAULT_SPREAD, SPREADS, createBar, showSeparation, showSpread } from './ui/bar'
import { createEditor, showSystem } from './ui/editor'
import { KEY_KINDS, type KeyMode, createKeyModes, keysSummary, showMode } from './ui/keyModes'
import { type Key, createKeys, freshNonce, showNonce } from './ui/keys'
import { createKeystream, fillTo, markMessage, showKeystream } from './ui/keystream'
import { createMessage, messageBytes, showActions } from './ui/message'
import { createPlayback } from './ui/playback'
import { createPublicKeys } from './ui/publicKeys'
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
const bar = createBar(barElement, playback, () => resetCamera(stage.view), spreadChanged, SPREADS)
const stage = createStage(canvas, panel, barElement, playback, bar)

const sections = createSections(
  panel,
  { system: 'System', keys: 'Keys', message: 'Message' },
  'system',
)
const status = createStatus(panel)
const report = (text: string, failed: boolean) => showStatus(status, text, failed)
const editor = createEditor(sections.system.body, 3, systemEdited)
const verdict = document.createElement('p')
verdict.className = 'verdict'
sections.system.body.append(verdict)
showSummary(sections.message, 'Empty')
// the secret key and the nonce for the keyed orbit on screen, your keypair and the recipient's
// public key, all held only here
let mode: KeyMode = 'secret'
let key: Key | null = null
let keypair: Keypair | null = null
let recipient: string | null = null
const keyModes = createKeyModes(sections.keys.body, KEY_KINDS, modeChanged)
const keys = createKeys(
  keyModes.blocks.secret,
  (next) => {
    key = next
    showKeySummary()
    rederive()
  },
  report,
)
createPublicKeys(
  keyModes.blocks.public,
  (next) => {
    keypair = next
    showKeySummary()
    showActionState()
  },
  (next) => {
    recipient = next
    showKeySummary()
    showActionState()
  },
  report,
)
showKeySummary()
const message = createMessage(
  sections.message.body,
  messageEdited,
  encryptMessage,
  decryptMessage,
  report,
)
const keystream = createKeystream(sections.message.body)
const flows = createFlows(status, message, keystream, {
  onNonceUsed: renonce,
  onSealed: showSealedOrbit,
  onOpened: loadHeader,
  onOpenedWithOrbit: loadPublicHeader,
  onBusy: showActionState,
})
runFrames(stage, (time) => {
  showSeparation(bar, separationAt(time))
  fillTo(keystream, time)
})

// a power of ten the bar offers, sent with every keyed derive
let spread = DEFAULT_SPREAD

// a keyed orbit for the old spread no longer matches, and a secret key derives the new one
function spreadChanged(next: number): void {
  spread = next
  if (keyed !== null || keyedBySecret()) rederive()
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
// the checked system passed every check, so it can be keyed
let usable = false
let keyed: Keyed | null = null
// a new starting point plays from the start and gets the camera framed on it, framed again when
// its first keyed orbit arrives so the two fit together
let fresh = true
let keyedFramed = false

const checks = createQueue((system: BodyValues[]) => validate({ system }), checkAnswered)
const derives = createQueue((request: KeyedDeriveRequest) => {
  showProgress(status, 'Deriving the keyed orbit')
  return keyedDerive(request)
}, deriveAnswered)

function systemEdited(system: BodyValues[], isSettled: boolean): void {
  name = name.endsWith(', edited') ? name : `${name}, edited`
  showOther(picker, name)
  window.clearTimeout(settleTimer)
  if (isSettled) settle(system)
  else settleTimer = window.setTimeout(() => settle(system), SETTLE_MS)
}

// a release right after a pause would send the same system again
function settle(system: BodyValues[]): void {
  if (JSON.stringify(system) !== checkedSystem) check(system)
}

function startFrom(system: BodyValues[]): void {
  window.clearTimeout(settleTimer)
  showSystem(editor, system)
  fresh = true
  keyedFramed = false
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
  checkedSystem = JSON.stringify(system)
  settled = system
  keyed = null
  usable = false
  showActionState()
  // with a secret key set, the keyed orbit's progress has the status line
  if (!keyedBySecret()) showStatus(status, `Checking ${name.toLowerCase()}`, false)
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
  usable = answer.verdict.reason === null
  const text = verdictText(answer.verdict)
  verdict.textContent = text
  showSummary(sections.system, `${name} · ${text}`)
  draw()
  showActionState()
  // a keyed orbit that came with a decrypted message keeps its own status
  if (!keyedBySecret() && keyed === null) {
    showStatus(status, `Showing ${name.toLowerCase()}`, false)
  }
}

// a secret key derives the keyed orbit as soon as there is a system; public keys wait for a message
function keyedBySecret(): boolean {
  return mode === 'secret' && key !== null
}

// either way the keyed orbit on screen no longer belongs to the keys in use
function modeChanged(next: KeyMode): void {
  mode = next
  flows.waitingMessage = null
  showKeySummary()
  rederive()
  if (!keyedBySecret()) showStatus(status, `Showing ${name.toLowerCase()}`, false)
}

// a decrypted ciphertext's format picks the kind of keys
function useMode(next: KeyMode): void {
  mode = next
  showMode(keyModes, next)
  showKeySummary()
}

// after the key, nonce or spread changes, for the system already checked
function rederive(): void {
  keyed = null
  draw()
  showActionState()
  deriveKeyed()
}

// whenever the key or the system changes, while a secret key is in use
function deriveKeyed(): void {
  if (mode !== 'secret' || key === null || settled === null) return
  enqueue(derives, { system: settled, secret: key.secret, spread, nonce: key.nonce })
}

function deriveAnswered(request: KeyedDeriveRequest, answer: KeyedDerivation | Error): void {
  // asked for before a switch to public keys
  if (mode !== 'secret') return
  // the reason a system can't be keyed comes back as the error's message
  if (answer instanceof Error) {
    showStatus(status, answer.message, true)
    flows.waitingMessage = null
    showActionState()
    return
  }
  keyed = { system: request.system, derivation: answer, request }
  draw()
  showActionState()
  if (!encryptWaiting(flows, request)) showStatus(status, derivedText(answer), false)
}

function derivedText({ rejections, derive_seconds }: KeyedDerivation): string {
  const seconds = `in ${derive_seconds.toPrecision(2)} s`
  if (rejections.length === 0) return `Derived the keyed orbit ${seconds}`
  const candidates = rejections.length === 1 ? 'candidate' : 'candidates'
  return `Derived the keyed orbit ${seconds}, after ${rejections.length} rejected ${candidates}`
}

function showKeySummary(): void {
  showSummary(sections.keys, keysSummary(mode, key, keypair, recipient))
}

function messageEdited(): void {
  showSummary(sections.message, message.text.value || 'Empty')
  markMessage(keystream, messageBytes(message.text.value))
  showActionState()
}

function showActionState(): void {
  showActions(message, {
    mode,
    keySet: key !== null,
    recipientSet: recipient !== null,
    cap: keyed === null ? null : keyed.derivation.keystream.length / 2,
    usable,
    canDecrypt: key !== null || keypair !== null,
    busy: isBusy(flows),
  })
}

function encryptMessage(text: string): void {
  if (mode === 'public' && recipient !== null && settled !== null) {
    void encryptToPublicKey(flows, {
      system: settled,
      public_key: recipient,
      spread,
      message: text,
    })
  } else if (mode === 'secret' && keyed?.request) {
    encrypt(flows, keyed.request, text)
  }
}

// the format tag says which key opens it
function decryptMessage(ciphertext: string): void {
  if (formatOf(ciphertext) === 'public') {
    if (keypair === null) {
      showStatus(status, 'This ciphertext is for a public key: set your keypair in Keys', true)
      return
    }
    void decryptWithPrivateKey(flows, keypair.privateKey, ciphertext)
    return
  }
  if (key === null) {
    showStatus(status, 'This ciphertext needs the shared secret key: set it in Keys', true)
    return
  }
  void decrypt(flows, key.secret, ciphertext)
}

// only while the system and spread on screen are still the ones the message was encrypted with
function showSealedOrbit(request: PublicKeyEncryptRequest, orbit: KeyedDerivation): void {
  const current = JSON.stringify(request.system) === checkedSystem && request.spread === spread
  if (mode !== 'public' || !current) return
  keyed = { system: request.system, derivation: orbit, request: null }
  draw()
  showActionState()
}

// a used nonce is never reused, so the next message waits for a fresh one's keyed orbit
function renonce(): void {
  key = { ...key!, nonce: freshNonce() }
  showNonce(keys, key.nonce)
  showKeySummary()
  rederive()
}

// a decrypted ciphertext's header, whose system, spread and nonce derive the keyed orbit
function loadHeader(opened: KeyedOpened): void {
  useMode('secret')
  key = { ...key!, nonce: opened.nonce }
  showNonce(keys, opened.nonce)
  showKeySummary()
  spread = opened.spread
  showSpread(bar, opened.spread)
  name = 'System from the ciphertext'
  showOther(picker, name)
  startFrom(opened.system)
}

// the header's system and spread, with the keyed orbit the server derived from your private key
function loadPublicHeader(opened: PublicKeyOpened): void {
  useMode('public')
  spread = opened.spread
  showSpread(bar, opened.spread)
  name = 'System from the ciphertext'
  showOther(picker, name)
  startFrom(opened.system)
  keyed = { system: opened.system, derivation: opened.orbit, request: null }
  draw()
  showActionState()
}

// the keystream bits go with the keyed orbit drawn
function draw(): void {
  if (drawOrbits(stage, checked, keyed, keyedBySecret(), fresh)) fresh = false
  if (keyed !== null && !keyedFramed) {
    resetCamera(stage.view)
    keyedFramed = true
  }
  showKeystream(keystream, keyed === null ? null : keyed.derivation)
}

async function start(): Promise<void> {
  showActionState()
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
