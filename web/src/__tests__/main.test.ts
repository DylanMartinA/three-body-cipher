import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type {
  BodyValues,
  KeyedDecryptRequest,
  KeyedDeriveRequest,
  KeyedEncryptRequest,
  KeyedOpened,
} from '../api/types'

// the page as it runs, against a fake api, with the parts that need webgl or a 2d canvas left out
vi.mock('../scene/view', () => ({
  createView: () => ({ orbits: [] }),
  resizeView: () => {},
  resetCamera: () => {},
  showOrbits: () => {},
  clearOrbits: () => {},
  showTime: () => {},
  renderView: () => {},
}))
vi.mock('../ui/keystream', () => ({
  createKeystream: () => ({}),
  showKeystream: () => {},
  markMessage: () => {},
  fillTo: () => {},
}))

const FIGURE_EIGHT: BodyValues[] = [
  { mass: 1, x: 0.97000436, y: -0.24308753, z: 0, vx: 0.466203685, vy: 0.43236573, vz: 0 },
  { mass: 1, x: -0.97000436, y: 0.24308753, z: 0, vx: 0.466203685, vy: 0.43236573, vz: 0 },
  { mass: 1, x: 0, y: 0, z: 0, vx: -0.93240737, vy: -0.86473146, vz: 0 },
]
const HEADER_SYSTEM: BodyValues[] = [
  { mass: 1.456, x: -0.579, y: 0.2607, z: 0.4582, vx: 0.07747, vy: 0.1198, vz: 0.06231 },
  { mass: 0.6155, x: 1.193, y: 0.03483, z: -0.2144, vx: -0.1023, vy: -0.2757, vz: -0.06847 },
  { mass: 0.5037, x: 0.2158, y: -0.7961, z: -1.062, vx: -0.09889, vy: -0.009281, vz: -0.09639 },
]
const HEADER_NONCE = 'ab'.repeat(16)
const STEPS = { times: [10, 10.1], positions: [0, 1, 2].map(() => [0, 0, 0, 0, 0, 0]) }

type Sent = { path: string; body: unknown }

let sent: Sent[]
let decryptReply: Response

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'content-type': 'application/json' },
  })
}

function reply(path: string, body: unknown): Response {
  switch (path) {
    case '/api/systems':
      return json([{ name: 'figure eight', system: FIGURE_EIGHT }])
    case '/api/validate':
      return json({
        sample_times: [10, 10.1],
        steps: STEPS,
        verdict: { reason: null, body_index: null, time: null },
      })
    case '/api/keyed/derive':
      return json({
        sample_times: [10, 10.1],
        public_steps: STEPS,
        keyed_steps: STEPS,
        separation: [1e-6, 2e-6],
        keystream: '5a'.repeat(64),
        extractor: 'hashed',
        bytes_per_sample: 32,
        rejections: [],
        derive_seconds: 0.1,
      })
    case '/api/keyed/encrypt':
      return json({ ciphertext: `33626b31${(body as KeyedEncryptRequest).nonce}` })
    case '/api/keyed/decrypt':
      return decryptReply
  }
  return new Response('', { status: 404 })
}

function bodies<T>(path: string): T[] {
  return sent.filter((request) => request.path === path).map((request) => request.body as T)
}

function button(text: string): HTMLButtonElement {
  return [...document.querySelectorAll('button')].find(
    (element) => element.textContent === text,
  ) as HTMLButtonElement
}

function field<T extends HTMLElement>(label: string): T {
  return document.querySelector(`[aria-label="${label}"]`) as T
}

function type(input: HTMLTextAreaElement | HTMLInputElement, text: string): void {
  input.value = text
  input.dispatchEvent(new Event('input'))
}

// what a copyable block shows under its label
function shown(label: string): string {
  const head = [...document.querySelectorAll('.value-head')].find(
    (element) => element.querySelector('.value-label')!.textContent === label,
  )!
  return head.nextElementSibling!.textContent
}

function status(): HTMLElement {
  return document.querySelector('.status') as HTMLElement
}

async function generateKey(): Promise<KeyedDeriveRequest> {
  const derives = bodies('/api/keyed/derive').length
  button('Generate').click()
  await vi.waitFor(() => expect(status().textContent).toMatch(/^Derived the keyed orbit/))
  expect(bodies('/api/keyed/derive')).toHaveLength(derives + 1)
  return bodies<KeyedDeriveRequest>('/api/keyed/derive').at(-1)!
}

async function encrypt(text: string): Promise<KeyedEncryptRequest> {
  const encrypts = bodies('/api/keyed/encrypt').length
  type(field<HTMLTextAreaElement>('Message'), text)
  button('Encrypt').click()
  await vi.waitFor(() => expect(bodies('/api/keyed/encrypt')).toHaveLength(encrypts + 1))
  await vi.waitFor(() => expect(status().textContent).toMatch(/^Encrypted/))
  return bodies<KeyedEncryptRequest>('/api/keyed/encrypt').at(-1)!
}

beforeEach(async () => {
  vi.resetModules()
  sent = []
  document.body.innerHTML =
    '<canvas id="scene"></canvas><aside id="panel"></aside><div id="bar"></div>'
  vi.stubGlobal('requestAnimationFrame', () => 0)
  vi.stubGlobal(
    'fetch',
    vi.fn(async (path: string, init?: RequestInit) => {
      const body = init?.body === undefined ? undefined : JSON.parse(init.body as string)
      sent.push({ path, body })
      return reply(path, body)
    }),
  )
  await import('../main')
  await vi.waitFor(() => expect(status().textContent).toBe('Showing figure eight'))
})

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('encrypt', () => {
  it('is off until a key is set and its keyed orbit derived', async () => {
    expect(button('Encrypt').disabled).toBe(true)
    await generateKey()
    expect(button('Encrypt').disabled).toBe(false)
  })

  it('uses exactly what derived the keyed orbit on screen', async () => {
    const derived = await generateKey()
    const sealed = await encrypt('Meet at nine')
    expect(sealed).toEqual({ ...derived, message: 'Meet at nine' })
    expect(shown('Ciphertext')).toBe(`33626b31${derived.nonce}`)
    expect(status().textContent).toBe('Encrypted 12 bytes')
  })

  it('never uses a nonce twice: the next message gets a fresh one and its keyed orbit first', async () => {
    const derived = await generateKey()
    await encrypt('Meet at nine')
    const second = await encrypt('Meet at ten')
    expect(second.nonce).not.toBe(derived.nonce)
    // the fresh nonce's orbit was derived just before the message was encrypted with it
    const lastTwo = sent.slice(-2)
    expect(lastTwo.map((request) => request.path)).toEqual([
      '/api/keyed/derive',
      '/api/keyed/encrypt',
    ])
    expect(lastTwo[0].body).toEqual({ ...derived, nonce: second.nonce })
    expect(document.querySelector('.key-value.nonce')!.textContent).toBe(second.nonce)
    expect(status().textContent).toBe('Encrypted 11 bytes with a fresh nonce')
  })
})

describe('decrypt', () => {
  it('loads the header into the editor, spread and nonce, and derives the orbit it came from', async () => {
    decryptReply = json({
      plaintext: 'Meet at nine',
      hex: false,
      system: HEADER_SYSTEM,
      spread: 1e-4,
      nonce: HEADER_NONCE,
    } satisfies KeyedOpened)
    const { secret } = await generateKey()
    type(field<HTMLInputElement>('Ciphertext to decrypt'), ' 33626b31abab \n')
    button('Decrypt').click()
    await vi.waitFor(() => expect(bodies('/api/keyed/derive')).toHaveLength(2))
    await vi.waitFor(() => expect(status().textContent).toMatch(/^Derived the keyed orbit/))

    expect(bodies<KeyedDecryptRequest>('/api/keyed/decrypt')).toEqual([
      { secret, ciphertext: '33626b31abab' },
    ])
    expect(bodies('/api/validate').at(-1)).toEqual({ system: HEADER_SYSTEM })
    expect(bodies('/api/keyed/derive').at(-1)).toEqual({
      system: HEADER_SYSTEM,
      secret,
      spread: 1e-4,
      nonce: HEADER_NONCE,
    })
    const picker = field<HTMLSelectElement>('Starting system')
    expect(picker.selectedOptions[0].text).toBe('System from the ciphertext')
    expect(field<HTMLInputElement>('Body 1 mass').value).toBe('1.456')
    expect(field<HTMLInputElement>('Body 3 vy').value).toBe('-0.009281')
    expect(document.querySelector<HTMLSelectElement>('#bar select')!.value).toBe('0.0001')
    expect(document.querySelector('.key-value.nonce')!.textContent).toBe(HEADER_NONCE)
    expect(shown('Decrypted')).toBe('Meet at nine')
  })

  it('counts the header nonce as used, so encrypting next draws a fresh one', async () => {
    decryptReply = json({
      plaintext: 'Meet at nine',
      hex: false,
      system: FIGURE_EIGHT,
      spread: 1e-6,
      nonce: HEADER_NONCE,
    } satisfies KeyedOpened)
    await generateKey()
    type(field<HTMLInputElement>('Ciphertext to decrypt'), '33626b31abab')
    button('Decrypt').click()
    await vi.waitFor(() =>
      expect(bodies<KeyedDeriveRequest>('/api/keyed/derive').at(-1)!.nonce).toBe(HEADER_NONCE),
    )
    await vi.waitFor(() => expect(button('Encrypt').disabled).toBe(false))
    const sealed = await encrypt('Meet at ten')
    expect(sealed.nonce).not.toBe(HEADER_NONCE)
    expect(sealed.system).toEqual(FIGURE_EIGHT)
  })

  it('shows the error for a malformed or tampered header and changes nothing else', async () => {
    decryptReply = json({ detail: 'ciphertext does not start with the keyed format tag' }, 400)
    await generateKey()
    const before = sent.length
    type(field<HTMLInputElement>('Ciphertext to decrypt'), 'ffffffff')
    button('Decrypt').click()
    await vi.waitFor(() =>
      expect(status().textContent).toBe('Ciphertext does not start with the keyed format tag'),
    )
    expect(status().classList.contains('failed')).toBe(true)
    expect(sent.slice(before).map((request) => request.path)).toEqual(['/api/keyed/decrypt'])
    expect(shown('Decrypted')).toBe('None')
    expect(field<HTMLSelectElement>('Starting system').selectedOptions[0].text).toBe('Figure eight')
  })
})
