import type { KeyedDerivation } from '../api/types'
import { stepIndex } from '../scene/bodies'

// a short message's rows are thinner than a pixel at this height, so they get at least this many
// css pixels
const MARK_HEIGHT = 2

type Rgba = [number, number, number, number]

// the keyed orbit's keystream drawn a pixel a bit, one row per sample, squeezed to the canvas
export type Keystream = {
  canvas: HTMLCanvasElement
  shape: HTMLElement
  // the bits at one pixel each, which the canvas is drawn from
  source: HTMLCanvasElement
  sampleTimes: number[]
  bits: Uint8Array
  rowBytes: number
  // bytes the current message takes from the start of the keystream
  marked: number
  // what the canvas last showed, so a frame that changes nothing draws nothing
  filled: number
  width: number
  dirty: boolean
  colors: { notYet: string; zero: Rgba; one: Rgba; message: Rgba }
}

export function createKeystream(container: HTMLElement): Keystream {
  const label = document.createElement('span')
  label.className = 'value-label'
  label.textContent = 'Keystream'
  const shape = document.createElement('span')
  shape.className = 'value-size'
  const head = document.createElement('div')
  head.className = 'value-head'
  head.append(label, shape)
  const canvas = document.createElement('canvas')
  canvas.className = 'keystream'
  canvas.setAttribute('role', 'img')
  canvas.setAttribute('aria-label', 'Keystream bits, one row per sample')
  container.append(head, canvas)
  return {
    canvas,
    shape,
    source: document.createElement('canvas'),
    sampleTimes: [],
    bits: new Uint8Array(),
    rowBytes: 0,
    marked: 0,
    filled: 0,
    width: 0,
    dirty: true,
    colors: {
      notYet: cssValue('--color-grid'),
      zero: rgba(cssValue('--color-background')),
      one: rgba(cssValue('--color-muted')),
      message: rgba(cssValue('--color-text')),
    },
  }
}

// null while there is no keyed orbit
export function showKeystream(view: Keystream, derivation: KeyedDerivation | null): void {
  const hex = derivation?.keystream ?? ''
  // most significant bit first, as the notebooks draw it
  view.bits = new Uint8Array(4 * hex.length)
  for (let digit = 0; digit < hex.length; digit += 1) {
    const value = parseInt(hex[digit], 16)
    for (let bit = 0; bit < 4; bit += 1) view.bits[4 * digit + bit] = (value >> (3 - bit)) & 1
  }
  view.sampleTimes = derivation?.sample_times ?? []
  view.rowBytes = derivation?.bytes_per_sample ?? 0
  view.shape.textContent = derivation
    ? `${view.sampleTimes.length} samples of ${view.rowBytes} bytes`
    : ''
  paintSource(view)
}

export function markMessage(view: Keystream, bytes: number): void {
  if (bytes === view.marked) return
  view.marked = bytes
  paintSource(view)
}

// rows fill in as playback passes each sample's time
export function fillTo(view: Keystream, time: number): void {
  const { canvas, sampleTimes } = view
  const filled =
    sampleTimes.length === 0 || time < sampleTimes[0] ? 0 : stepIndex(sampleTimes, time) + 1
  const width = Math.round(canvas.clientWidth * window.devicePixelRatio)
  // drawn once the section is open, since a closed one has no size
  if (width === 0) return
  if (!view.dirty && filled === view.filled && width === view.width) return
  view.filled = filled
  view.width = width
  view.dirty = false
  const height = Math.round(canvas.clientHeight * window.devicePixelRatio)
  if (canvas.width !== width || canvas.height !== height) {
    canvas.width = width
    canvas.height = height
  }
  const context = canvas.getContext('2d')!
  context.fillStyle = view.colors.notYet
  context.fillRect(0, 0, canvas.width, canvas.height)
  if (filled === 0) return
  context.imageSmoothingEnabled = false
  const rowBits = 8 * view.rowBytes
  const rowHeight = canvas.height / sampleTimes.length
  context.drawImage(view.source, 0, 0, rowBits, filled, 0, 0, canvas.width, filled * rowHeight)
  const markedRows = Math.min(Math.ceil(view.marked / view.rowBytes), filled)
  if (markedRows === 0) return
  const markHeight = Math.max(markedRows * rowHeight, MARK_HEIGHT * window.devicePixelRatio)
  context.drawImage(view.source, 0, 0, rowBits, markedRows, 0, 0, canvas.width, markHeight)
}

function paintSource(view: Keystream): void {
  view.dirty = true
  const rows = view.sampleTimes.length
  if (rows === 0) return
  const rowBits = 8 * view.rowBytes
  const { zero, one, message } = view.colors
  const image = new ImageData(rowBits, rows)
  const markedBits = 8 * view.marked
  for (let index = 0; index < rows * rowBits; index += 1) {
    const color = view.bits[index] === 0 ? zero : index < markedBits ? message : one
    image.data.set(color, 4 * index)
  }
  view.source.width = rowBits
  view.source.height = rows
  view.source.getContext('2d')!.putImageData(image, 0, 0)
}

// the custom properties are all #rrggbb
function rgba(hex: string): Rgba {
  return [1, 3, 5].map((start) => parseInt(hex.slice(start, start + 2), 16)).concat(255) as Rgba
}

function cssValue(name: string): string {
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim()
}
