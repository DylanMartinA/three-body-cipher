import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { Keypair } from '../../keypair'
import { type PublicKeys, createPublicKeys } from '../publicKeys'

// the public key src/threebody/public_key.py works out for this private key
const PRIVATE = 'ab12'.repeat(16)
const PUBLIC = '5cdcf6054aedbb5ededf92c8d30984d11341fdc81020526009bec26bf4df244b'

let keys: PublicKeys
let onKeypair: ReturnType<typeof vi.fn<(keypair: Keypair) => void>>
let onRecipient: ReturnType<typeof vi.fn<(publicKey: string) => void>>
let report: ReturnType<typeof vi.fn<(text: string, failed: boolean) => void>>
let consoleCalls: ReturnType<typeof vi.spyOn>[]

async function create(): Promise<void> {
  keys = createPublicKeys(document.body, onKeypair, onRecipient, report)
  // until webcrypto is known to have x25519
  expect(keys.generate.disabled).toBe(true)
  // the check has answered once Generate is on or the note about x25519 shows
  await vi.waitFor(() => expect(!keys.generate.disabled || !keys.missing.hidden).toBe(true))
}

beforeEach(async () => {
  document.body.innerHTML = ''
  onKeypair = vi.fn<(keypair: Keypair) => void>()
  onRecipient = vi.fn<(publicKey: string) => void>()
  report = vi.fn<(text: string, failed: boolean) => void>()
  consoleCalls = (['log', 'info', 'warn', 'error', 'debug'] as const).map((method) =>
    vi.spyOn(console, method),
  )
})

afterEach(() => {
  vi.restoreAllMocks()
})

async function generate(): Promise<Keypair> {
  keys.generate.click()
  await vi.waitFor(() => expect(onKeypair).toHaveBeenCalled())
  return onKeypair.mock.calls.at(-1)![0]
}

function type(input: HTMLInputElement, text: string): void {
  input.value = text
  input.dispatchEvent(new Event('input'))
}

// any 4 byte run of the key would be a leak, as the api tests count it
function leaks(secret: string): string[] {
  const page = document.documentElement.outerHTML.toLowerCase() + location.href
  const runs = Array.from({ length: secret.length - 7 }, (_, start) =>
    secret.slice(start, start + 8),
  )
  return runs.filter((run) => page.includes(run))
}

describe('your keypair', () => {
  beforeEach(create)

  it('shows the public key in full and only the first 4 digits of the private key', async () => {
    const before = location.href
    const keypair = await generate()
    expect(keys.publicKey.value.textContent).toBe(keypair.publicKey)
    expect(keys.shown.textContent).toBe(`${keypair.privateKey.slice(0, 4)}…`)
    expect(leaks(keypair.privateKey)).toEqual([])
    expect(consoleCalls.every((spy) => spy.mock.calls.length === 0)).toBe(true)
    expect([localStorage.length, sessionStorage.length]).toEqual([0, 0])
    expect(location.href).toBe(before)
    expect(report).toHaveBeenLastCalledWith('Generated a keypair', false)
  })

  it('copies the whole private key, and the public key', async () => {
    const writeText = vi.fn(async (_text: string) => {})
    Object.defineProperty(navigator, 'clipboard', { value: { writeText }, configurable: true })
    expect([keys.copy.disabled, keys.publicKey.copy.disabled]).toEqual([true, true])
    const keypair = await generate()
    keys.copy.click()
    await vi.waitFor(() =>
      expect(report).toHaveBeenLastCalledWith('Copied your private key', false),
    )
    expect(writeText).toHaveBeenLastCalledWith(keypair.privateKey)
    keys.publicKey.copy.click()
    await vi.waitFor(() => expect(report).toHaveBeenLastCalledWith('Copied your public key', false))
    expect(writeText).toHaveBeenLastCalledWith(keypair.publicKey)
  })

  it('takes a pasted private key, works out its public key, and clears the field', async () => {
    type(keys.paste, ` ${PRIVATE.toUpperCase()} `)
    await vi.waitFor(() => expect(onKeypair).toHaveBeenCalled())
    expect(onKeypair).toHaveBeenCalledWith({ privateKey: PRIVATE, publicKey: PUBLIC })
    expect(keys.paste.value).toBe('')
    expect(keys.publicKey.value.textContent).toBe(PUBLIC)
    expect(leaks(PRIVATE)).toEqual([])
  })

  it('keeps a pasted private key masked and marked until it is a whole key', () => {
    expect(keys.paste.type).toBe('password')
    type(keys.paste, PRIVATE.slice(0, 40))
    expect(keys.paste.getAttribute('aria-invalid')).toBe('true')
    expect(report).toHaveBeenLastCalledWith('A private key is 64 hex digits', true)
    type(keys.paste, '')
    expect(keys.paste.hasAttribute('aria-invalid')).toBe(false)
    expect(onKeypair).not.toHaveBeenCalled()
  })

  it('says next to Copy that keys are lost on reload', () => {
    const note = keys.copy.closest('div')!.parentElement!.querySelector('.keys-note')!
    expect(note.textContent).toBe('Keys live only in this page and are lost on reload')
  })
})

describe('without x25519 in webcrypto', () => {
  it('says so plainly and keeps the recipient, which needs no keypair', async () => {
    vi.spyOn(crypto.subtle, 'generateKey').mockRejectedValue(
      new DOMException('Unrecognized name', 'NotSupportedError'),
    )
    await create()
    expect(keys.missing.hidden).toBe(false)
    expect(keys.missing.textContent).toMatch(/^This browser's WebCrypto has no X25519/)
    expect(keys.shown.closest('[hidden]')).not.toBeNull()
    expect([keys.generate.disabled, keys.paste.disabled]).toEqual([true, true])
    type(keys.recipientPaste, PUBLIC)
    expect(onRecipient).toHaveBeenCalledWith(PUBLIC)
  })
})

describe('the recipient', () => {
  beforeEach(create)

  it('can be yourself once you have a keypair', async () => {
    expect(keys.useMine.disabled).toBe(true)
    const keypair = await generate()
    keys.useMine.click()
    expect(onRecipient).toHaveBeenCalledWith(keypair.publicKey)
    expect(keys.recipient.textContent).toBe(keypair.publicKey)
    expect(report).toHaveBeenLastCalledWith('Set the recipient to your own public key', false)
  })

  it('takes a pasted public key, shown in full', () => {
    expect(keys.recipient.textContent).toBe('None')
    type(keys.recipientPaste, ` ${PUBLIC.toUpperCase()}\n`)
    expect(onRecipient).toHaveBeenCalledWith(PUBLIC)
    expect(keys.recipient.textContent).toBe(PUBLIC)
    expect(keys.recipientPaste.value).toBe('')
    expect(report).toHaveBeenLastCalledWith("Took the recipient's public key", false)
  })

  it('marks a pasted public key until it is 64 hex digits', () => {
    type(keys.recipientPaste, `${PUBLIC.slice(0, 63)}g`)
    expect(keys.recipientPaste.getAttribute('aria-invalid')).toBe('true')
    expect(report).toHaveBeenLastCalledWith('A public key is 64 hex digits', true)
    expect(onRecipient).not.toHaveBeenCalled()
  })
})
