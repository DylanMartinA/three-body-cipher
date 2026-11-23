import type { BodyValues } from '../api/types'

// the formats of src/threebody/keyed_cipher.py and public_key_cipher.py, sealed and opened with a
// keystream prepared ahead of time instead of a derivation
const KEYED_TAG = '3bk1'
const NONCE_BYTES = 16
const FIELDS = ['mass', 'x', 'y', 'z', 'vx', 'vy', 'vz'] as const
// the public key format's tag, its one-time public key, then the keyed header after its tag
export const PUBLIC_KEY_HEADER_BYTES = 4 + 32 + NONCE_BYTES + 8 * (1 + 3 * FIELDS.length)

const encoder = new TextEncoder()
// python's strict decode, which keeps a leading byte order mark
const decoder = new TextDecoder('utf-8', { fatal: true, ignoreBOM: true })

export type Opened = { plaintext: string; hex: boolean }

// the tag, the nonce, then the spread and the system as little-endian doubles
export function keyedHeader(nonce: string, spread: number, system: BodyValues[]): Uint8Array {
  const values = [spread, ...system.flatMap((body) => FIELDS.map((field) => body[field]))]
  const start = KEYED_TAG.length + NONCE_BYTES
  const header = new Uint8Array(start + 8 * values.length)
  header.set(encoder.encode(KEYED_TAG))
  header.set(fromHex(nonce), KEYED_TAG.length)
  const view = new DataView(header.buffer)
  values.forEach((value, index) => view.setFloat64(start + 8 * index, value, true))
  return header
}

// the message has to fit the keystream, which the page checks before Encrypt is on
export function seal(header: Uint8Array, keystream: string, message: string): string {
  return toHex(header) + toHex(xored(encoder.encode(message), keystream))
}

// null when the ciphertext wasn't sealed under this header, or is longer than its keystream
export function open(ciphertext: Uint8Array, header: Uint8Array, keystream: string): Opened | null {
  if (!sealedUnder(ciphertext, header)) return null
  const body = ciphertext.subarray(header.length)
  if (2 * body.length > keystream.length) return null
  return openedText(xored(body, keystream))
}

export function sealedUnder(ciphertext: Uint8Array, header: Uint8Array): boolean {
  return (
    ciphertext.length >= header.length && header.every((byte, index) => ciphertext[index] === byte)
  )
}

// null for anything but whole bytes of hex
export function hexBytes(text: string): Uint8Array | null {
  return /^(?:[0-9a-fA-F]{2})*$/.test(text) ? fromHex(text) : null
}

function xored(bytes: Uint8Array, keystream: string): Uint8Array {
  const key = fromHex(keystream.slice(0, 2 * bytes.length))
  return bytes.map((byte, index) => byte ^ key[index])
}

// hex when the bytes aren't utf-8, as src/threebody/api.py answers
function openedText(bytes: Uint8Array): Opened {
  try {
    return { plaintext: decoder.decode(bytes), hex: false }
  } catch {
    return { plaintext: toHex(bytes), hex: true }
  }
}

function fromHex(hex: string): Uint8Array {
  return Uint8Array.from(hex.match(/../g) ?? [], (pair) => parseInt(pair, 16))
}

function toHex(bytes: Uint8Array): string {
  return Array.from(bytes, (byte) => byte.toString(16).padStart(2, '0')).join('')
}
