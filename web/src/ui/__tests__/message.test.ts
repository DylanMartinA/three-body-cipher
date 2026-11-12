import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import {
  type ActionState,
  type Message,
  createMessage,
  showActions,
  showCiphertext,
  showDecrypted,
} from '../message'

const READY: ActionState = {
  mode: 'secret',
  keySet: true,
  recipientSet: false,
  cap: 16032,
  usable: true,
  canDecrypt: true,
  busy: false,
}
const HEADER = {
  system: [{ mass: 1, x: 0.5, y: 0, z: 0, vx: 0, vy: 0.4, vz: 0 }],
  spread: 1e-6,
  nonce: 'ab'.repeat(16),
}

let message: Message
let onChange: ReturnType<typeof vi.fn<() => void>>
let onEncrypt: ReturnType<typeof vi.fn<(text: string) => void>>
let onDecrypt: ReturnType<typeof vi.fn<(ciphertext: string) => void>>
let report: ReturnType<typeof vi.fn<(text: string, failed: boolean) => void>>

beforeEach(() => {
  document.body.innerHTML = ''
  onChange = vi.fn<() => void>()
  onEncrypt = vi.fn<(text: string) => void>()
  onDecrypt = vi.fn<(ciphertext: string) => void>()
  report = vi.fn<(text: string, failed: boolean) => void>()
  message = createMessage(document.body, onChange, onEncrypt, onDecrypt, report)
})

afterEach(() => {
  vi.restoreAllMocks()
})

function type(field: HTMLTextAreaElement | HTMLInputElement, text: string): void {
  field.value = text
  field.dispatchEvent(new Event('input'))
}

describe('Encrypt and Decrypt', () => {
  it('are both off without a secret key, which the note asks for', () => {
    type(message.text, 'Meet at nine')
    type(message.paste, '33626b31')
    showActions(message, { ...READY, keySet: false, canDecrypt: false })
    expect(message.encrypt.disabled).toBe(true)
    expect(message.decrypt.disabled).toBe(true)
    expect(message.note.textContent).toBe('Set a secret key in Keys first')
  })

  it('wait for the keyed orbit to encrypt, though a ciphertext can be decrypted meanwhile', () => {
    type(message.paste, '33626b31')
    showActions(message, { ...READY, cap: null })
    expect(message.encrypt.disabled).toBe(true)
    expect(message.note.textContent).toBe('Waiting for the keyed orbit')
    expect(message.decrypt.disabled).toBe(false)
  })

  it('refuse a message over the keystream cap, counted in utf-8 bytes', () => {
    type(message.text, 'é'.repeat(9))
    showActions(message, { ...READY, cap: 18 })
    expect(message.encrypt.disabled).toBe(false)
    expect(message.note.textContent).toBe('Uses 18 of 18 keystream bytes')
    type(message.text, 'é'.repeat(9) + '!')
    showActions(message, { ...READY, cap: 18 })
    expect(message.encrypt.disabled).toBe(true)
    expect(message.note.textContent).toBe('19 bytes, over the 18 byte cap')
  })

  it('are both off while either runs', () => {
    type(message.paste, '33626b31')
    showActions(message, { ...READY, busy: true })
    expect(message.encrypt.disabled).toBe(true)
    expect(message.decrypt.disabled).toBe(true)
    expect(message.note.textContent).toBe('Uses 0 of 16032 keystream bytes')
  })

  it('to a public key wait for a recipient and a usable system, but no keyed orbit', () => {
    const publicKeys: ActionState = { ...READY, mode: 'public', keySet: false, cap: null }
    type(message.text, 'Meet at nine')
    showActions(message, publicKeys)
    expect(message.encrypt.disabled).toBe(true)
    expect(message.note.textContent).toBe("Set the recipient's public key in Keys first")
    showActions(message, { ...publicKeys, recipientSet: true, usable: false })
    expect(message.encrypt.disabled).toBe(true)
    expect(message.note.textContent).toBe('Waiting for a usable system')
    showActions(message, { ...publicKeys, recipientSet: true })
    expect(message.encrypt.disabled).toBe(false)
    expect(message.note.textContent).toBe('Encrypts 12 bytes for the recipient')
  })

  it('encrypt nothing while the message box is empty, though the note still counts', () => {
    showActions(message, READY)
    expect(message.encrypt.disabled).toBe(true)
    expect(message.note.textContent).toBe('Uses 0 of 16032 keystream bytes')
    type(message.text, ' ')
    showActions(message, READY)
    expect(message.encrypt.disabled).toBe(false)
  })

  it('decrypt with either kind of key', () => {
    type(message.paste, '33627031')
    showActions(message, { ...READY, mode: 'public', keySet: false, canDecrypt: true })
    expect(message.decrypt.disabled).toBe(false)
    showActions(message, { ...READY, canDecrypt: false })
    expect(message.decrypt.disabled).toBe(true)
  })

  it('decrypt only once something is pasted, and sends it trimmed', () => {
    type(message.paste, '  \n')
    showActions(message, READY)
    expect(message.decrypt.disabled).toBe(true)
    type(message.paste, ' 33626b31\n')
    showActions(message, READY)
    message.decrypt.click()
    expect(onDecrypt).toHaveBeenCalledWith('33626b31')
  })

  it('encrypt the message as typed, and report every edit to either field', () => {
    type(message.text, 'Meet at nine ')
    type(message.paste, '3362')
    expect(onChange).toHaveBeenCalledTimes(2)
    showActions(message, READY)
    message.encrypt.click()
    expect(onEncrypt).toHaveBeenCalledWith('Meet at nine ')
  })
})

describe('the ciphertext', () => {
  it('shows with its size and copies whole', async () => {
    const writeText = vi.fn(async (_text: string) => {})
    Object.defineProperty(navigator, 'clipboard', { value: { writeText }, configurable: true })
    expect(message.ciphertext.copy.disabled).toBe(true)
    const ciphertext = '33626b31' + 'ab'.repeat(200)
    showCiphertext(message, ciphertext)
    expect(message.ciphertext.size.textContent).toBe('204 bytes')
    expect(message.ciphertext.value.classList.contains('hex')).toBe(true)
    message.ciphertext.copy.click()
    await vi.waitFor(() => expect(report).toHaveBeenCalledWith('Copied the ciphertext', false))
    expect(writeText).toHaveBeenCalledWith(ciphertext)
  })
})

describe('the decrypted message', () => {
  it('shows as text when it is text', () => {
    showDecrypted(message, { plaintext: 'Meet at nine', hex: false, ...HEADER })
    expect(message.decrypted.label.textContent).toBe('Decrypted')
    expect(message.decrypted.value.textContent).toBe('Meet at nine')
    expect(message.decrypted.value.classList.contains('hex')).toBe(false)
    expect(message.decrypted.size.textContent).toBe('12 bytes')
  })

  it('shows as hex, labeled as not text, when a wrong key gives bytes that are not', () => {
    showDecrypted(message, { plaintext: '3a807783', hex: true, ...HEADER })
    expect(message.decrypted.label.textContent).toBe('Decrypted bytes, not text')
    expect(message.decrypted.value.textContent).toBe('3a807783')
    expect(message.decrypted.value.classList.contains('hex')).toBe(true)
    expect(message.decrypted.size.textContent).toBe('4 bytes')
  })

  it('clears after a decrypt that failed', () => {
    showDecrypted(message, { plaintext: '3a807783', hex: true, ...HEADER })
    showDecrypted(message, null)
    expect(message.decrypted.label.textContent).toBe('Decrypted')
    expect(message.decrypted.value.textContent).toBe('None')
    expect(message.decrypted.value.classList.contains('hex')).toBe(false)
    expect(message.decrypted.copy.disabled).toBe(true)
  })
})
