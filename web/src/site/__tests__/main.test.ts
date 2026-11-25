import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import type { GlobalWindow } from 'happy-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

// whether each orbit drawn is faint, for every time the scene draws
const scene = vi.hoisted(() => ({ drawn: [] as boolean[][] }))

// the page as it runs, on the prepared files, with the parts that need webgl or a 2d canvas left
// out
vi.mock('../../scene/view', () => ({
  createView: () => ({ orbits: [], controls: {} }),
  resizeView: () => {},
  resetCamera: () => {},
  showOrbits: (_view: unknown, _masses: unknown, drawn: { faint: boolean }[]) => {
    scene.drawn.push(drawn.map((orbit) => orbit.faint))
  },
  clearOrbits: () => {},
  showTime: () => {},
  renderView: () => {},
}))
vi.mock('../../ui/keystream', () => ({
  createKeystream: () => ({}),
  showKeystream: () => {},
  markMessage: () => {},
  fillTo: () => {},
}))

const STATIC_DATA = join(import.meta.dirname, '../../../public/static-data')
const index = JSON.parse(readFileSync(join(STATIC_DATA, 'index.json'), 'utf8'))
const LOADED = 'Keyed orbit derived ahead of time'

let fetched: string[]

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

function choose(select: HTMLSelectElement, value: string): void {
  select.value = value
  select.dispatchEvent(new Event('change'))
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

function radio(name: string, value: string): HTMLInputElement {
  return document.querySelector(`input[name="${name}"][value="${value}"]`) as HTMLInputElement
}

// until the file is in and the page has drawn it
async function loaded(file: string): Promise<void> {
  await vi.waitFor(() => expect(fetched).toContain(`/static-data/${file}`))
  await vi.waitFor(() => expect(status().textContent).toMatch(/^Keyed orbit derived ahead/))
}

async function encrypt(text: string): Promise<string> {
  type(field<HTMLTextAreaElement>('Message'), text)
  button('Encrypt').click()
  await vi.waitFor(() => expect(status().textContent).toMatch(/^Encrypted/))
  return shown('Ciphertext')
}

async function decrypt(ciphertext: string, outcome: RegExp): Promise<void> {
  type(field<HTMLInputElement>('Ciphertext to decrypt'), ciphertext)
  button('Decrypt').click()
  await vi.waitFor(() => expect(status().textContent).toMatch(outcome))
}

beforeEach(async () => {
  vi.resetModules()
  // wide enough for the guide to start open
  ;(window as unknown as GlobalWindow).happyDOM.setViewport({ width: 1280, height: 720 })
  fetched = []
  scene.drawn = []
  document.body.innerHTML =
    '<canvas id="scene"></canvas><aside id="panel"></aside><div id="bar"></div>' +
    '<nav class="toc"></nav>'
  vi.stubGlobal('requestAnimationFrame', () => 0)
  vi.stubGlobal(
    'fetch',
    vi.fn(async (path: string, init?: RequestInit) => {
      fetched.push(init === undefined ? path : `${init.method} ${path}`)
      return new Response(readFileSync(join(STATIC_DATA, path.replace('/static-data/', ''))))
    }),
  )
  await import('../main')
  await vi.waitFor(() => expect(status().textContent).toBe(LOADED))
})

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('loading', () => {
  it('draws the demo key’s keyed orbit over the faint public run, from prepared files only', () => {
    expect(fetched).toEqual([
      '/static-data/index.json',
      '/static-data/demo-seed-2-demo-nonce-2/public.json',
      '/static-data/demo-seed-2-demo-nonce-2/keyed-1e-06.json',
    ])
    expect(scene.drawn.at(-1)).toEqual([true, false])
    expect(document.querySelector('.verdict')!.textContent).toBe('Usable')
  })

  it('loads a picked system’s files once, and a spread’s keyed orbit when it is chosen', async () => {
    choose(field('Starting system'), '3')
    await loaded('pythagorean/keyed-1e-06.json')
    expect(document.querySelector('.verdict')!.textContent).toBe('Body 1 leaves at t = 60.0')
    choose(document.querySelector('#bar select')!, '0.1')
    await vi.waitFor(() => expect(fetched).toContain('/static-data/pythagorean/keyed-1e-01.json'))
    choose(field('Starting system'), '0')
    choose(field('Starting system'), '3')
    await vi.waitFor(() => expect(status().textContent).toMatch(/^Keyed orbit derived ahead/))
    expect(fetched.filter((path) => path.endsWith('pythagorean/public.json'))).toHaveLength(1)
  })

  it('hides what needs the simulation and offers only the prepared spreads', () => {
    for (const text of ['Random', 'Generate', 'Use mine']) expect(button(text)).toBeUndefined()
    expect(field<HTMLInputElement>('Body 1 mass').readOnly).toBe(true)
    const spreads = [...document.querySelectorAll<HTMLOptionElement>('#bar option')]
    expect(spreads.map((option) => option.text)).toEqual(['1e-6', '1e-3', '1e-1'])
  })

  it('labels the demo key as published and shows it in full', () => {
    expect(shown('Demo key, published')).toBe(index.demo_key)
    // the guide says what a secret key does in general; no key on the page is called one
    const keys = document.getElementById('section-keys')!.parentElement!
    expect(keys.textContent).not.toMatch(/secret/i)
  })

  it('opens with the guide beside the panel, and System open in it', () => {
    const guide = document.querySelector<HTMLElement>('.guide')!
    expect(guide.hidden).toBe(false)
    expect(guide.querySelector('p')!.textContent).toMatch(/^Three bodies orbit under gravity/)
    expect(guide.querySelectorAll('li')).toHaveLength(3)
    const toggles = [...document.querySelectorAll('.section-toggle')]
    expect(toggles.map((toggle) => toggle.querySelector('.section-name')!.textContent)).toEqual([
      'System',
      'Keys',
      'Message',
    ])
    expect(document.getElementById('section-system')!.hidden).toBe(false)
  })
})

describe('encrypt and decrypt', () => {
  it('encrypts with the demo key in the 3bk1 format and decrypts it again', async () => {
    const ciphertext = await encrypt('Meet at nine')
    const orbit = index.systems[0].keyed[0]
    expect(ciphertext.slice(0, 40)).toBe(`33626b31${orbit.nonce}`)
    expect(status().textContent).toBe('Encrypted 12 bytes with the demo key')
    await decrypt(ciphertext, /^Decrypted/)
    expect(shown('Decrypted')).toBe('Meet at nine')
    expect(status().textContent).toBe('Decrypted 12 bytes with the demo key')
  })

  it('says every message reuses the orbit’s keystream, as each does', async () => {
    const first = await encrypt('Meet at nine')
    const second = await encrypt('Meet at ten!')
    expect(second.slice(0, 40)).toBe(first.slice(0, 40))
    const keys = document.getElementById('section-keys')!
    expect(keys.querySelector('.key-block')!.lastElementChild!.textContent).toMatch(
      /^The demo key is public, and every message here reuses this orbit's keystream/,
    )
  })

  it('opens a ciphertext from another system and spread on that system and spread', async () => {
    choose(field('Starting system'), '2')
    await loaded('figure-eight/keyed-1e-06.json')
    choose(document.querySelector('#bar select')!, '0.001')
    await loaded('figure-eight/keyed-1e-03.json')
    const ciphertext = await encrypt('Meet at nine')
    choose(field('Starting system'), '0')
    await vi.waitFor(() => expect(status().textContent).toMatch(/^Keyed orbit derived ahead/))
    await decrypt(ciphertext, /^Decrypted/)
    expect(field<HTMLSelectElement>('Starting system').value).toBe('2')
    expect(document.querySelector<HTMLSelectElement>('#bar select')!.value).toBe('0.001')
    expect(shown('Decrypted')).toBe('Meet at nine')
  })

  it("gives bytes that aren't text with the wrong key, and draws the wrong key's orbit", async () => {
    const ciphertext = await encrypt('Meet at nine')
    radio('decrypt-key', 'wrong').click()
    await decrypt(ciphertext, /^Decrypted/)
    expect(fetched.at(-1)).toBe('/static-data/demo-seed-2-demo-nonce-2/wrong-key.json')
    expect(status().textContent).toBe("Decrypted 12 bytes with the wrong key, which aren't text")
    expect(shown('Decrypted bytes, not text')).toMatch(/^[0-9a-f]{24}$/)
    // encrypting again goes back to the demo key's orbit
    await encrypt('Meet at ten')
    expect(
      fetched.filter((path) => path.endsWith('demo-seed-2-demo-nonce-2/keyed-1e-06.json')),
    ).toHaveLength(1)
    expect(status().textContent).toBe('Encrypted 11 bytes with the demo key')
  })

  it('waits for a keyed orbit that is still loading', async () => {
    type(field<HTMLTextAreaElement>('Message'), 'Meet at nine')
    expect(button('Encrypt').disabled).toBe(false)
    choose(document.querySelector('#bar select')!, '0.001')
    expect(button('Encrypt').disabled).toBe(true)
    await loaded('demo-seed-2-demo-nonce-2/keyed-1e-03.json')
    expect(button('Encrypt').disabled).toBe(false)
  })

  it('has a wrong key orbit only at the default spread', async () => {
    choose(document.querySelector('#bar select')!, '0.1')
    await loaded('demo-seed-2-demo-nonce-2/keyed-1e-01.json')
    const ciphertext = await encrypt('Meet at nine')
    radio('decrypt-key', 'wrong').click()
    await decrypt(ciphertext, /^The wrong key/)
    expect(status().textContent).toBe("The wrong key's orbit is prepared for spread 1e-6 only")
  })

  it('refuses a ciphertext not made on this page', async () => {
    const ciphertext = await encrypt('Meet at nine')
    for (const other of ['33626b31abab', `${ciphertext.slice(0, -2)}zz`, `0${ciphertext}`]) {
      await decrypt(other, /^Only/)
      expect(status().textContent).toBe('Only ciphertexts made on this page can be decrypted here')
      expect(shown('Decrypted')).toBe('None')
    }
  })
})

describe('public keys', () => {
  it('show the prepared ciphertext instead of Encrypt, and open it with the demo private key', async () => {
    choose(field('Starting system'), '2')
    await loaded('figure-eight/keyed-1e-06.json')
    radio('key-mode', 'public').click()
    await vi.waitFor(() => expect(status().textContent).toBe('Showing figure eight'))
    expect(field<HTMLTextAreaElement>('Message').hidden).toBe(true)
    expect(button('Encrypt').parentElement!.hidden).toBe(true)
    expect(shown('Ciphertext')).toBe(index.public_key.ciphertext)
    expect(shown('Demo private key, published')).toBe(index.public_key.private_key)
    button('Decrypt').click()
    await vi.waitFor(() => expect(status().textContent).toMatch(/^Decrypted/))
    expect(shown('Decrypted')).toBe('Encrypted to the demo public key ahead of time.')
    expect(status().textContent).toBe('Decrypted 47 bytes with the demo private key')
    expect(field<HTMLSelectElement>('Starting system').value).toBe('0')
    expect(fetched.at(-1)).toBe('/static-data/public-key.json')
  })

  it('switch the page to public keys when a public key ciphertext is decrypted', async () => {
    await decrypt(index.public_key.ciphertext, /^Decrypted/)
    expect(radio('key-mode', 'public').checked).toBe(true)
    expect(field<HTMLTextAreaElement>('Message').hidden).toBe(true)
  })
})
