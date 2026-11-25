import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { describe, expect, it } from 'vitest'
import { PUBLIC_KEY_HEADER_BYTES, hexBytes, keyedHeader, open, seal } from '../cipher'
import type { KeyedRun, SiteIndex } from '../data'

const MESSAGE = 'Meet at the café at nine'

function prepared<T>(file: string): T {
  const path = join(import.meta.dirname, '../../../public/static-data', file)
  return JSON.parse(readFileSync(path, 'utf8')) as T
}

const index = prepared<SiteIndex>('index.json')
const [system] = index.systems
const orbit = system.keyed.find(({ spread }) => spread === system.wrong_key.spread)!
const header = keyedHeader(orbit.nonce, orbit.spread, system.system)
const demoRun = prepared<KeyedRun>(orbit.file)

describe('seal', () => {
  it('makes a ciphertext src/threebody/keyed_cipher.py opens with the demo key', async () => {
    const ciphertext = seal(header, demoRun.keystream, MESSAGE)
    // tests/test_keyed_cipher.py decrypts this file
    await expect(
      `${JSON.stringify({ message: MESSAGE, ciphertext }, null, 2)}\n`,
    ).toMatchFileSnapshot('./browser-ciphertext.json')
  })

  it('puts the 3bk1 tag, the nonce, the spread and the system up front', () => {
    const ciphertext = seal(header, demoRun.keystream, MESSAGE)
    expect(ciphertext.slice(0, 8)).toBe('33626b31')
    expect(ciphertext.slice(8, 40)).toBe(orbit.nonce)
    const values = new DataView(hexBytes(ciphertext)!.buffer, 20)
    expect(values.getFloat64(0, true)).toBe(orbit.spread)
    expect(values.getFloat64(8, true)).toBe(system.system[0].mass)
    expect(values.getFloat64(8 * 21, true)).toBe(system.system[2].vz)
    expect(ciphertext.length).toBe(2 * (header.length + 25))
  })
})

describe('open', () => {
  it('gives back what seal sealed', () => {
    const ciphertext = hexBytes(seal(header, demoRun.keystream, MESSAGE))!
    expect(open(ciphertext, header, demoRun.keystream)).toEqual({ plaintext: MESSAGE, hex: false })
  })

  it("gives bytes that aren't text, as hex, with the wrong key's keystream", () => {
    const ciphertext = hexBytes(seal(header, demoRun.keystream, MESSAGE))!
    const wrongRun = prepared<KeyedRun>(system.wrong_key.file)
    const opened = open(ciphertext, header, wrongRun.keystream)!
    expect(opened.hex).toBe(true)
    expect(opened.plaintext).toHaveLength(2 * 25)
  })

  it('refuses a ciphertext sealed under another header, or longer than the keystream', () => {
    const other = system.keyed.find(({ spread }) => spread !== orbit.spread)!
    const elsewhere = hexBytes(seal(keyedHeader(other.nonce, other.spread, system.system), '', ''))!
    expect(open(elsewhere, header, demoRun.keystream)).toBeNull()
    const long = hexBytes(seal(header, demoRun.keystream, MESSAGE))!
    expect(open(long, header, demoRun.keystream.slice(0, 2 * 24))).toBeNull()
  })

  it('opens the prepared public key ciphertext with its keyed orbit', () => {
    const example = index.public_key
    const ciphertext = hexBytes(example.ciphertext)!
    const publicKeyHeader = ciphertext.subarray(0, PUBLIC_KEY_HEADER_BYTES)
    expect(String.fromCharCode(...publicKeyHeader.subarray(0, 4))).toBe('3bp1')
    const opened = open(ciphertext, publicKeyHeader, prepared<KeyedRun>(example.file).keystream)
    expect(opened).toEqual({
      plaintext: 'Encrypted to the demo public key ahead of time.',
      hex: false,
    })
  })
})

describe('hexBytes', () => {
  it('takes whole bytes of hex in either case, and nothing else', () => {
    expect(hexBytes('00aBff')).toEqual(new Uint8Array([0, 0xab, 0xff]))
    expect(hexBytes('abc')).toBeNull()
    expect(hexBytes('zz')).toBeNull()
  })
})
