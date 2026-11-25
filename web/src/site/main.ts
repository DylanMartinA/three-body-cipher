import '../style.css'
import './site.css'
import type { Validation } from '../api/types'
import { type Keyed, type Stage, createStage, drawOrbits, runFrames } from '../drawing'
import { stepIndex } from '../scene/bodies'
import { resetCamera } from '../scene/view'
import { type Bar, DEFAULT_SPREAD, createBar, showSeparation, showSpread } from '../ui/bar'
import { showValue } from '../ui/copyable'
import { createEditor, showSystem } from '../ui/editor'
import { byteCount } from '../ui/format'
import { type KeyMode, type KeyModes, createKeyModes, showMode } from '../ui/keyModes'
import { masked } from '../ui/keys'
import {
  type Keystream,
  createKeystream,
  fillTo,
  markMessage,
  showKeystream,
} from '../ui/keystream'
import {
  type Message,
  createMessage,
  messageBytes,
  plaintextBytes,
  showActions,
  showCiphertext,
  showDecrypted,
} from '../ui/message'
import { createPlayback } from '../ui/playback'
import { createSections, showSummary } from '../ui/sections'
import { type SystemPicker, createSystemPicker, sentence } from '../ui/systemPicker'
import { createStatus, showStatus } from '../ui/status'
import { verdictText } from '../ui/verdict'
import { PUBLIC_KEY_HEADER_BYTES, hexBytes, keyedHeader, open, seal, sealedUnder } from './cipher'
import {
  type KeyedRun,
  type PreparedOrbit,
  type PreparedSystem,
  type PublicKeyExample,
  type SiteIndex,
  loadIndex,
  loadKeyed,
  loadPublic,
} from './data'
import { scrollPastScene } from './gestures'
import { fillGuide } from './guide'
import { followSections } from './toc'
import { type DecryptKey, type SiteKeys, createSiteKeys, note, showNonce } from './keys'

const ONLY_HERE = 'Only ciphertexts made on this page can be decrypted here'
const DECRYPTED_WITH = {
  demo: 'the demo key',
  wrong: 'the wrong key',
  private: 'the demo private key',
}

// a keyed orbit to draw over its system's public run, and the key that made it
type Wanted =
  { key: DecryptKey; orbit: PreparedOrbit } | { key: 'private'; orbit: PublicKeyExample }
type Shown = Wanted & { system: PreparedSystem; run: KeyedRun }

const canvas = document.getElementById('scene') as HTMLCanvasElement
const panel = document.getElementById('panel') as HTMLElement
const barElement = document.getElementById('bar') as HTMLElement
const sections = createSections(
  panel,
  { system: 'System', guide: 'Guide', keys: 'Keys', message: 'Message' },
  'guide',
)
const status = createStatus(panel)
const report = (text: string, failed: boolean) => showStatus(status, text, failed)
const editor = createEditor(sections.system.body, 3, null)
const verdict = document.createElement('p')
verdict.className = 'verdict'
sections.system.body.append(verdict)
showSummary(sections.message, 'Empty')
fillGuide(sections.guide.body)
showSummary(sections.guide, 'How to use the view')
// in place of Encrypt with public keys, since a message to a public key needs a fresh orbit
const preparedNote = note(
  'Encrypting to a public key makes a new orbit, which needs the simulation, so this ' +
    'ciphertext was made ahead of time',
)
const reuseNote = note(
  "The demo key is public, and every message here reuses this orbit's keystream, a weakness ",
)
reuseNote.append(link('#limitations', 'described below'))

// the rest waits for the index, which names the systems, spreads and keys
let index: SiteIndex
let bar: Bar
let stage: Stage
let picker: SystemPicker
let keyModes: KeyModes
let keys: SiteKeys
let message: Message
let keystream: Keystream

let system: PreparedSystem
let spread = DEFAULT_SPREAD
let mode: KeyMode = 'secret'
let decryptKey: DecryptKey = 'demo'
let publicRun: Validation | null = null
let shown: Shown | null = null
// the last message encrypted here, shown again after a look at the public key example
let sealed: string | null = null
// a new system plays from the start, with the camera framed on it
let fresh = true
// only the latest load is drawn, whatever order the loads finish in, and Encrypt and Decrypt wait
// for it
let latest = 0
let loading = false

function link(href: string, text: string): HTMLAnchorElement {
  const element = document.createElement('a')
  element.href = href
  element.textContent = text
  return element
}

function demoOrbit(): Wanted {
  return { key: 'demo', orbit: system.keyed.find((orbit) => orbit.spread === spread)! }
}

function wantedForMode(): Wanted | null {
  return mode === 'secret' ? demoOrbit() : null
}

function pick(next: PreparedSystem): void {
  useSystem(next)
  void show(wantedForMode())
}

function useSystem(next: PreparedSystem): void {
  if (next === system) return
  system = next
  picker.select.value = String(index.systems.indexOf(next))
  showSystem(editor, next.system)
  fresh = true
}

function spreadChanged(next: number): void {
  spread = next
  if (mode === 'secret') void show(demoOrbit())
}

// the system's public run, with a keyed orbit over it unless wanted is null; false when a later
// load took over or a file failed to load
async function show(wanted: Wanted | null): Promise<boolean> {
  const load = ++latest
  loading = true
  showActionState()
  showStatus(status, 'Loading the prepared orbits', false)
  let loaded: [Validation, KeyedRun | null]
  try {
    loaded = await Promise.all([
      loadPublic(system),
      wanted === null ? null : loadKeyed(wanted.orbit),
    ])
  } catch (error) {
    if (load !== latest) return false
    loading = false
    showActionState()
    showStatus(status, (error as Error).message, true)
    return false
  }
  if (load !== latest) return false
  loading = false
  const [validation, run] = loaded
  publicRun = validation
  shown = wanted === null || run === null ? null : { ...wanted, system, run }
  const text = verdictText(validation.verdict)
  verdict.textContent = text
  showSummary(sections.system, `${sentence(system.name)} · ${text}`)
  draw()
  showKeySummary()
  showActionState()
  showStatus(status, shownText(), false)
  return true
}

function shownText(): string {
  if (shown === null) return `Showing ${system.name}`
  const { length } = shown.run.rejections
  const after =
    length === 1 ? ', after 1 rejected candidate' : `, after ${length} rejected candidates`
  return `Keyed orbit derived ahead of time${length === 0 ? '' : after}`
}

function draw(): void {
  const checked = publicRun && { system: system.system, steps: publicRun.steps }
  const keyed: Keyed | null =
    shown === null || publicRun === null
      ? null
      : {
          system: system.system,
          derivation: {
            ...shown.run,
            sample_times: publicRun.sample_times,
            public_steps: publicRun.steps,
          },
          request: null,
        }
  if (drawOrbits(stage, checked, keyed, mode === 'secret', fresh)) fresh = false
  showKeystream(keystream, keyed === null ? null : keyed.derivation)
  showNonce(keys, shown === null || shown.key === 'private' ? null : shown.orbit.nonce)
}

function separationAt(time: number): number | null {
  if (shown === null || publicRun === null) return null
  return shown.run.separation[stepIndex(publicRun.sample_times, time)]
}

function modeChanged(next: KeyMode): void {
  mode = next
  showModeParts()
  void show(wantedForMode())
}

// a decrypted ciphertext's format picks the kind of keys
function useMode(next: KeyMode): void {
  if (mode === next) return
  mode = next
  showMode(keyModes, next)
  showModeParts()
}

// public keys show the prepared ciphertext, ready to decrypt, instead of Encrypt
function showModeParts(): void {
  const prepared = mode === 'public'
  message.text.hidden = prepared
  message.encrypt.parentElement!.hidden = prepared
  preparedNote.hidden = !prepared
  const ciphertext = prepared ? index.public_key.ciphertext : sealed
  if (ciphertext === null) {
    message.ciphertext.value.textContent = 'None'
    message.ciphertext.size.textContent = ''
    message.ciphertext.copy.disabled = true
  } else {
    showValue(message.ciphertext, ciphertext, ciphertext.length / 2)
  }
  if (prepared && message.paste.value.trim() === '') message.paste.value = ciphertext!
  showActionState()
}

function showKeySummary(): void {
  if (mode === 'public') {
    showSummary(sections.keys, `Demo keypair ${masked(index.public_key.public_key)}, published`)
    return
  }
  const nonce =
    shown === null || shown.key === 'private' ? '' : ` · nonce ${masked(shown.orbit.nonce)}`
  const wrong = decryptKey === 'wrong' ? ' · decrypts with the wrong key' : ''
  showSummary(sections.keys, `Demo key ${masked(index.demo_key)}, published${nonce}${wrong}`)
}

function decryptKeyChanged(next: DecryptKey): void {
  decryptKey = next
  showKeySummary()
}

function messageEdited(): void {
  showSummary(sections.message, message.text.value || 'Empty')
  markMessage(keystream, messageBytes(message.text.value))
  showActionState()
}

function showActionState(): void {
  showActions(message, {
    mode,
    keySet: true,
    recipientSet: true,
    cap: shown === null ? null : shown.run.keystream.length / 2,
    usable: true,
    canDecrypt: true,
    busy: loading,
  })
}

// always with the demo key, whose orbit is drawn again if a decrypt left the wrong key's on screen
async function encryptMessage(text: string): Promise<void> {
  if (shown?.key !== 'demo' && !(await show(demoOrbit()))) return
  if (shown?.key !== 'demo') return
  const { orbit, run } = shown
  const header = keyedHeader(orbit.nonce, orbit.spread, shown.system.system)
  const ciphertext = seal(header, run.keystream, text)
  sealed = ciphertext
  showCiphertext(message, ciphertext)
  const bytes = messageBytes(text)
  markMessage(keystream, bytes)
  showStatus(status, `Encrypted ${byteCount(bytes)} with the demo key`, false)
}

// the header names the prepared orbit that sealed it; the orbit the chosen key gives is drawn
function decryptMessage(text: string): void {
  const ciphertext = hexBytes(text)
  if (ciphertext === null) return refuse(ONLY_HERE)
  const example = index.public_key
  const exampleHeader = hexBytes(example.ciphertext)!.subarray(0, PUBLIC_KEY_HEADER_BYTES)
  if (sealedUnder(ciphertext, exampleHeader)) {
    useMode('public')
    const prepared = index.systems.find(({ id }) => id === example.system_id)!
    void openWith(ciphertext, exampleHeader, prepared, { key: 'private', orbit: example })
    return
  }
  for (const prepared of index.systems) {
    for (const orbit of prepared.keyed) {
      const header = keyedHeader(orbit.nonce, orbit.spread, prepared.system)
      if (!sealedUnder(ciphertext, header)) continue
      useMode('secret')
      if (decryptKey === 'demo') {
        void openWith(ciphertext, header, prepared, { key: 'demo', orbit })
      } else if (orbit.spread === prepared.wrong_key.spread) {
        void openWith(ciphertext, header, prepared, { key: 'wrong', orbit: prepared.wrong_key })
      } else {
        const only = prepared.wrong_key.spread.toExponential(0)
        refuse(`The wrong key's orbit is prepared for spread ${only} only`)
      }
      return
    }
  }
  refuse(ONLY_HERE)
}

function refuse(text: string): void {
  showDecrypted(message, null)
  showStatus(status, text, true)
}

async function openWith(
  ciphertext: Uint8Array,
  header: Uint8Array,
  prepared: PreparedSystem,
  wanted: Wanted,
): Promise<void> {
  useSystem(prepared)
  spread = wanted.orbit.spread
  showSpread(bar, spread)
  if (!(await show(wanted))) return
  const opened = open(ciphertext, header, shown!.run.keystream)
  if (opened === null) return refuse(ONLY_HERE)
  showDecrypted(message, opened)
  const bytes = plaintextBytes(opened)
  markMessage(keystream, bytes)
  const notText = opened.hex ? ", which aren't text" : ''
  const decrypted = `Decrypted ${byteCount(bytes)} with ${DECRYPTED_WITH[wanted.key]}${notText}`
  showStatus(status, decrypted, false)
}

async function start(): Promise<void> {
  showStatus(status, 'Loading the prepared orbits', false)
  try {
    index = await loadIndex()
  } catch (error) {
    showStatus(status, (error as Error).message, true)
    return
  }
  const playback = createPlayback()
  bar = createBar(barElement, playback, () => resetCamera(stage.view), spreadChanged, index.spreads)
  stage = createStage(canvas, panel, barElement, playback, bar)
  scrollPastScene(canvas.parentElement!, canvas, stage.view.controls)
  followSections(document.querySelector('.toc')!)
  keyModes = createKeyModes(
    sections.keys.body,
    { secret: 'Shared key', public: 'Public keys' },
    modeChanged,
  )
  keys = createSiteKeys(keyModes.blocks, index, decryptKeyChanged, report)
  // under the shared key rather than in Message, which is the panel's tallest section
  keyModes.blocks.secret.append(reuseNote)
  message = createMessage(
    sections.message.body,
    messageEdited,
    (text) => void encryptMessage(text),
    decryptMessage,
    report,
  )
  // a line shorter than the app's, so the Message section fits the scene
  message.text.rows = 2
  message.text.before(preparedNote)
  keystream = createKeystream(sections.message.body)
  picker = createSystemPicker(sections.system.body, index.systems, pick, null)
  runFrames(stage, (time) => {
    showSeparation(bar, separationAt(time))
    fillTo(keystream, time)
  })
  showModeParts()
  pick(index.systems[0])
}

void start()
