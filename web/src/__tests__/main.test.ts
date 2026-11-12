import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type {
  BodyValues,
  KeyedDecryptRequest,
  KeyedDerivation,
  KeyedDeriveRequest,
  KeyedEncryptRequest,
  KeyedOpened,
  PublicKeyDecryptRequest,
  PublicKeyEncryptRequest,
  PublicKeyOpened,
} from '../api/types'

// whether each orbit drawn is faint, for every time the scene draws, and how often the camera was
// framed
const scene = vi.hoisted(() => ({ drawn: [] as boolean[][], framed: 0 }))

// the page as it runs, against a fake api, with the parts that need webgl or a 2d canvas left out
vi.mock('../scene/view', () => ({
  createView: () => ({ orbits: [] }),
  resizeView: () => {},
  resetCamera: () => {
    scene.framed += 1
  },
  showOrbits: (_view: unknown, _masses: unknown, drawn: { faint: boolean }[]) => {
    scene.drawn.push(drawn.map((orbit) => orbit.faint))
  },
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
const DERIVATION: KeyedDerivation = {
  sample_times: [10, 10.1],
  public_steps: STEPS,
  keyed_steps: STEPS,
  separation: [1e-6, 2e-6],
  keystream: '5a'.repeat(64),
  extractor: 'hashed',
  bytes_per_sample: 32,
  rejections: [],
  derive_seconds: 0.1,
}
// the public key src/threebody/public_key.py works out for this private key
const PRIVATE = 'ab12'.repeat(16)
const PUBLIC = '5cdcf6054aedbb5ededf92c8d30984d11341fdc81020526009bec26bf4df244b'
const PUBLIC_KEY_CIPHERTEXT = `33627031${'cd'.repeat(32)}`

type Sent = { path: string; body: unknown }

let sent: Sent[]
let decryptReply: Response
let publicKeyDecryptReply: Response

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
      return json(DERIVATION)
    case '/api/keyed/encrypt':
      return json({ ciphertext: `33626b31${(body as KeyedEncryptRequest).nonce}` })
    case '/api/keyed/decrypt':
      return decryptReply
    case '/api/public-key/encrypt':
      return json({ ciphertext: PUBLIC_KEY_CIPHERTEXT, orbit: DERIVATION })
    case '/api/public-key/decrypt':
      return publicKeyDecryptReply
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

function chooseKeys(mode: 'secret' | 'public'): void {
  document.querySelector<HTMLInputElement>(`input[value="${mode}"]`)!.click()
}

// your keypair from a pasted private key, and yourself as the recipient
async function usePublicKeys(): Promise<void> {
  chooseKeys('public')
  type(field<HTMLInputElement>('Paste a private key'), PRIVATE)
  await vi.waitFor(() => expect(status().textContent).toMatch(/^Took the pasted private key/))
  button('Use mine').click()
}

async function decrypt(ciphertext: string): Promise<void> {
  type(field<HTMLInputElement>('Ciphertext to decrypt'), ciphertext)
  button('Decrypt').click()
}

beforeEach(async () => {
  vi.resetModules()
  sent = []
  scene.drawn = []
  scene.framed = 0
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
  it('is off until a key is set, its keyed orbit derived and a message typed', async () => {
    type(field<HTMLTextAreaElement>('Message'), 'Meet at nine')
    expect(button('Encrypt').disabled).toBe(true)
    await generateKey()
    expect(button('Encrypt').disabled).toBe(false)
    type(field<HTMLTextAreaElement>('Message'), '')
    expect(button('Encrypt').disabled).toBe(true)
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
    type(field<HTMLTextAreaElement>('Message'), 'Meet at ten')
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

describe('public keys', () => {
  it('show the public system until a message is encrypted, then the orbit it came with', async () => {
    await usePublicKeys()
    expect(scene.drawn.at(-1)).toEqual([false])
    type(field<HTMLTextAreaElement>('Message'), 'Meet at nine')
    expect(button('Encrypt').disabled).toBe(false)
    button('Encrypt').click()
    await vi.waitFor(() =>
      expect(status().textContent).toBe('Encrypted 12 bytes with a one-time key'),
    )
    expect(bodies<PublicKeyEncryptRequest>('/api/public-key/encrypt')).toEqual([
      { system: FIGURE_EIGHT, public_key: PUBLIC, spread: 1e-6, message: 'Meet at nine' },
    ])
    expect(shown('Ciphertext')).toBe(PUBLIC_KEY_CIPHERTEXT)
    expect(scene.drawn.at(-1)).toEqual([true, false])
    expect(bodies('/api/keyed/derive')).toEqual([])
  })

  it('decrypt a public key ciphertext with your private key and show the orbit that came back', async () => {
    publicKeyDecryptReply = json({
      plaintext: 'Meet at nine',
      hex: false,
      system: HEADER_SYSTEM,
      spread: 1e-4,
      nonce: HEADER_NONCE,
      orbit: DERIVATION,
    } satisfies PublicKeyOpened)
    await usePublicKeys()
    await decrypt(' 33627031abab \n')
    await vi.waitFor(() => expect(bodies('/api/validate')).toHaveLength(2))
    await vi.waitFor(() =>
      expect(status().textContent).toBe('Decrypted 12 bytes with your private key'),
    )
    expect(bodies<PublicKeyDecryptRequest>('/api/public-key/decrypt')).toEqual([
      { private_key: PRIVATE, ciphertext: '33627031abab' },
    ])
    expect(bodies('/api/validate').at(-1)).toEqual({ system: HEADER_SYSTEM })
    expect(bodies('/api/keyed/derive')).toEqual([])
    expect(field<HTMLInputElement>('Body 1 mass').value).toBe('1.456')
    expect(document.querySelector<HTMLSelectElement>('#bar select')!.value).toBe('0.0001')
    expect(shown('Decrypted')).toBe('Meet at nine')
    expect(scene.drawn.at(-1)).toEqual([true, false])
  })

  it('send the private key only to decrypt, and never put it in the page', async () => {
    publicKeyDecryptReply = json({
      plaintext: 'Meet at nine',
      hex: false,
      system: FIGURE_EIGHT,
      spread: 1e-6,
      nonce: HEADER_NONCE,
      orbit: DERIVATION,
    } satisfies PublicKeyOpened)
    const before = location.href
    await usePublicKeys()
    type(field<HTMLTextAreaElement>('Message'), 'Meet at nine')
    button('Encrypt').click()
    await vi.waitFor(() => expect(status().textContent).toMatch(/^Encrypted/))
    await decrypt(PUBLIC_KEY_CIPHERTEXT)
    await vi.waitFor(() => expect(status().textContent).toMatch(/^Decrypted/))
    const carrying = sent.filter((request) => JSON.stringify(request.body ?? '').includes(PRIVATE))
    expect(carrying.map((request) => request.path)).toEqual(['/api/public-key/decrypt'])
    const runs = Array.from({ length: 57 }, (_, start) => PRIVATE.slice(start, start + 8))
    const page = document.documentElement.outerHTML + location.href
    expect(runs.filter((run) => page.includes(run))).toEqual([])
    expect(sent.some((request) => runs.some((run) => request.path.includes(run)))).toBe(false)
    expect([localStorage.length, sessionStorage.length]).toEqual([0, 0])
    expect(location.href).toBe(before)
  })

  it('switch to the secret key for a ciphertext in the keyed format', async () => {
    decryptReply = json({
      plaintext: 'Meet at nine',
      hex: false,
      system: FIGURE_EIGHT,
      spread: 1e-6,
      nonce: HEADER_NONCE,
    } satisfies KeyedOpened)
    const { secret } = await generateKey()
    await usePublicKeys()
    await decrypt('33626b31abab')
    await vi.waitFor(() =>
      expect(bodies<KeyedDeriveRequest>('/api/keyed/derive').at(-1)!.nonce).toBe(HEADER_NONCE),
    )
    expect(bodies<KeyedDecryptRequest>('/api/keyed/decrypt')).toEqual([
      { secret, ciphertext: '33626b31abab' },
    ])
    expect(bodies('/api/public-key/decrypt')).toEqual([])
    expect(document.querySelector<HTMLInputElement>('input[value="secret"]')!.checked).toBe(true)
  })

  it('say which key a ciphertext needs when it is not set, and send nothing', async () => {
    await usePublicKeys()
    const before = sent.length
    await decrypt('33626b31abab')
    expect(status().textContent).toBe('This ciphertext needs the shared secret key: set it in Keys')
    expect(status().classList.contains('failed')).toBe(true)
    expect(sent).toHaveLength(before)
  })

  it('drop the keyed orbit, and switching back to the secret key derives it again', async () => {
    const derived = await generateKey()
    expect(scene.drawn.at(-1)).toEqual([true, false])
    chooseKeys('public')
    expect(scene.drawn.at(-1)).toEqual([false])
    expect(status().textContent).toBe('Showing figure eight')
    expect(button('Encrypt').disabled).toBe(true)
    chooseKeys('secret')
    await vi.waitFor(() => expect(status().textContent).toMatch(/^Derived the keyed orbit/))
    expect(bodies('/api/keyed/derive')).toEqual([derived, derived])
    expect(scene.drawn.at(-1)).toEqual([true, false])
  })
})

describe('a secret key', () => {
  it('says a public key ciphertext needs your keypair when there is none', async () => {
    await generateKey()
    const before = sent.length
    await decrypt(PUBLIC_KEY_CIPHERTEXT)
    expect(status().textContent).toBe(
      'This ciphertext is for a public key: set your keypair in Keys',
    )
    expect(sent).toHaveLength(before)
  })
})

describe('the camera', () => {
  it('frames a starting point, then both orbits once its first keyed orbit arrives', async () => {
    const framedAtStart = scene.framed
    expect(framedAtStart).toBeGreaterThan(0)
    await generateKey()
    expect(scene.framed).toBe(framedAtStart + 1)
    // later keyed orbits for the same starting point leave the camera alone
    document.querySelector<HTMLSelectElement>('#bar select')!.value = '0.0001'
    document.querySelector<HTMLSelectElement>('#bar select')!.dispatchEvent(new Event('change'))
    await vi.waitFor(() => expect(bodies('/api/keyed/derive')).toHaveLength(2))
    await vi.waitFor(() => expect(status().textContent).toMatch(/^Derived the keyed orbit/))
    expect(scene.framed).toBe(framedAtStart + 1)
  })
})
