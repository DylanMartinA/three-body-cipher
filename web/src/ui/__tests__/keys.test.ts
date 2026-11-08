import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { type Key, type Keys, createKeys, masked } from '../keys'

const PASTED = 'AB12'.repeat(16)

let keys: Keys
let onKey: ReturnType<typeof vi.fn<(key: Key) => void>>
let report: ReturnType<typeof vi.fn<(text: string, failed: boolean) => void>>
let consoleCalls: ReturnType<typeof vi.spyOn>[]

beforeEach(() => {
  document.body.innerHTML = ''
  onKey = vi.fn<(key: Key) => void>()
  report = vi.fn<(text: string, failed: boolean) => void>()
  consoleCalls = (['log', 'info', 'warn', 'error', 'debug'] as const).map((method) =>
    vi.spyOn(console, method),
  )
  keys = createKeys(document.body, onKey, report)
})

afterEach(() => {
  vi.restoreAllMocks()
})

function generate(): Key {
  const button = [...document.querySelectorAll('button')].find(
    (element) => element.textContent === 'Generate',
  ) as HTMLButtonElement
  button.click()
  return onKey.mock.calls.at(-1)![0]
}

function paste(text: string): void {
  keys.paste.value = text
  keys.paste.dispatchEvent(new Event('input'))
}

// any 4 byte run of the key would be a leak, as the api tests count it
function leaks(secret: string): string[] {
  const page = document.documentElement.outerHTML.toLowerCase() + location.href
  const runs = Array.from({ length: secret.length - 7 }, (_, start) =>
    secret.slice(start, start + 8),
  )
  return runs.filter((run) => page.includes(run))
}

describe('a generated key', () => {
  it('is 32 random bytes with a 16 byte nonce, both as hex', () => {
    const key = generate()
    expect(key.secret).toMatch(/^[0-9a-f]{64}$/)
    expect(key.nonce).toMatch(/^[0-9a-f]{32}$/)
    expect(generate().secret).not.toBe(key.secret)
  })

  it('shows only its first 4 digits and never reaches the console, storage or url', () => {
    const before = location.href
    const key = generate()
    expect(keys.shown.textContent).toBe(`${key.secret.slice(0, 4)}…`)
    expect(leaks(key.secret)).toEqual([])
    expect(consoleCalls.every((spy) => spy.mock.calls.length === 0)).toBe(true)
    expect([localStorage.length, sessionStorage.length]).toEqual([0, 0])
    expect(location.href).toBe(before)
  })

  it('comes with a fresh nonce each time, shown in full since it is public', () => {
    const first = generate()
    const second = generate()
    expect(second.nonce).not.toBe(first.nonce)
    expect(keys.nonce.textContent).toBe(second.nonce)
  })
})

describe('a pasted key', () => {
  it('is taken when it is 64 hex digits, then cleared from the field', () => {
    paste(` ${PASTED} `)
    const key = onKey.mock.calls[0][0]
    expect(key.secret).toBe(PASTED.toLowerCase())
    expect(keys.paste.value).toBe('')
    expect(keys.shown.textContent).toBe(masked(key.secret))
    expect(leaks(key.secret)).toEqual([])
  })

  it('stays in the masked field and is marked until it is a whole key', () => {
    paste(PASTED.slice(0, 40))
    expect(onKey).not.toHaveBeenCalled()
    expect(keys.paste.type).toBe('password')
    expect(keys.paste.getAttribute('aria-invalid')).toBe('true')
    expect(report).toHaveBeenLastCalledWith('A secret key is 64 hex digits', true)
    paste(`${PASTED.slice(0, 63)}g`)
    expect(onKey).not.toHaveBeenCalled()
    paste('')
    expect(keys.paste.hasAttribute('aria-invalid')).toBe(false)
  })
})

describe('the reload note', () => {
  it('sits under the key, since nothing keeps it past the page', () => {
    const note = keys.nonce.closest('.key-row')!.nextElementSibling!
    expect(note.textContent).toBe('Keys live only in this page and are lost on reload')
  })
})

describe('copy', () => {
  it('waits for a key, then puts the whole key on the clipboard', async () => {
    const writeText = vi.fn(async (_text: string) => {})
    Object.defineProperty(navigator, 'clipboard', { value: { writeText }, configurable: true })
    expect(keys.copy.disabled).toBe(true)
    const key = generate()
    keys.copy.click()
    await vi.waitFor(() => expect(report).toHaveBeenLastCalledWith('Copied the secret key', false))
    expect(writeText).toHaveBeenCalledWith(key.secret)
  })
})
