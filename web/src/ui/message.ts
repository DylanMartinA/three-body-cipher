import type { KeyedOpened } from '../api/types'
import { type Copyable, button, copyable, showValue } from './copyable'
import { byteCount } from './format'
import type { KeyMode } from './keyModes'

export type Message = {
  text: HTMLTextAreaElement
  encrypt: HTMLButtonElement
  note: HTMLElement
  ciphertext: Copyable
  paste: HTMLInputElement
  decrypt: HTMLButtonElement
  decrypted: Copyable
}

// what a decrypt gives back, from the api or opened in the page
export type Opened = Pick<KeyedOpened, 'plaintext' | 'hex'>

export type ActionState = {
  mode: KeyMode
  keySet: boolean
  recipientSet: boolean
  // the keystream's length in bytes, known once a secret key's keyed orbit is derived
  cap: number | null
  // the system on screen passed its checks, which a public key message needs before the server
  // derives its keyed orbit
  usable: boolean
  // a secret key or a keypair to decrypt with
  canDecrypt: boolean
  // while an encrypt or decrypt runs, so only one does at a time
  busy: boolean
}

const encoder = new TextEncoder()

export function createMessage(
  container: HTMLElement,
  onChange: () => void,
  onEncrypt: (text: string) => void,
  onDecrypt: (ciphertext: string) => void,
  report: (text: string, failed: boolean) => void,
): Message {
  const text = document.createElement('textarea')
  text.className = 'message-text'
  text.rows = 3
  text.placeholder = 'Type a message'
  text.setAttribute('aria-label', 'Message')
  text.addEventListener('input', onChange)

  const encrypt = button('Encrypt')
  encrypt.addEventListener('click', () => onEncrypt(text.value))
  const note = document.createElement('span')
  note.className = 'message-note'
  const encryptRow = document.createElement('div')
  encryptRow.className = 'message-actions'
  encryptRow.append(encrypt, note)
  container.append(text, encryptRow)
  const ciphertext = copyable(container, 'Ciphertext', 'the ciphertext', report)
  ciphertext.value.classList.add('hex')

  const paste = document.createElement('input')
  paste.type = 'text'
  paste.className = 'message-paste'
  paste.autocomplete = 'off'
  paste.spellcheck = false
  paste.placeholder = 'Paste a ciphertext'
  paste.setAttribute('aria-label', 'Ciphertext to decrypt')
  paste.addEventListener('input', onChange)
  const decrypt = button('Decrypt')
  decrypt.addEventListener('click', () => onDecrypt(paste.value.trim()))
  const decryptRow = document.createElement('div')
  decryptRow.className = 'message-actions decrypt'
  decryptRow.append(paste, decrypt)
  container.append(decryptRow)
  const decrypted = copyable(container, 'Decrypted', 'the decrypted message', report)

  return { text, encrypt, note, ciphertext, paste, decrypt, decrypted }
}

export function messageBytes(text: string): number {
  return encoder.encode(text).length
}

// Encrypt says what it would use, or why it can't run
export function showActions(message: Message, state: ActionState): void {
  const bytes = messageBytes(message.text.value)
  const note = encryptNote(bytes, state)
  message.note.textContent = note.text
  message.encrypt.disabled = note.blocked || state.busy || bytes === 0
  message.decrypt.disabled = !state.canDecrypt || state.busy || message.paste.value.trim() === ''
}

function encryptNote(
  bytes: number,
  { mode, keySet, recipientSet, cap, usable }: ActionState,
): { text: string; blocked: boolean } {
  if (mode === 'public') {
    if (!recipientSet)
      return { text: "Set the recipient's public key in Keys first", blocked: true }
    if (!usable) return { text: 'Waiting for a usable system', blocked: true }
    return { text: `Encrypts ${byteCount(bytes)} for the recipient`, blocked: false }
  }
  if (!keySet) return { text: 'Set a secret key in Keys first', blocked: true }
  if (cap === null) return { text: 'Waiting for the keyed orbit', blocked: true }
  if (bytes > cap) return { text: `${bytes} bytes, over the ${cap} byte cap`, blocked: true }
  return { text: `Uses ${bytes} of ${cap} keystream bytes`, blocked: false }
}

export function showCiphertext(message: Message, ciphertext: string): void {
  showValue(message.ciphertext, ciphertext, ciphertext.length / 2)
}

// null clears what an earlier decrypt showed
export function showDecrypted(message: Message, opened: Opened | null): void {
  const { decrypted } = message
  const hex = opened !== null && opened.hex
  decrypted.label.textContent = hex ? 'Decrypted bytes, not text' : 'Decrypted'
  decrypted.value.classList.toggle('hex', hex)
  if (opened === null) {
    decrypted.value.textContent = 'None'
    decrypted.size.textContent = ''
    decrypted.copy.disabled = true
    return
  }
  showValue(decrypted, opened.plaintext, plaintextBytes(opened))
}

// a plaintext that isn't text comes as hex
export function plaintextBytes({ plaintext, hex }: Opened): number {
  return hex ? plaintext.length / 2 : messageBytes(plaintext)
}
