import type { KeyedOpened } from '../api/types'
import { type Copyable, button, copyable, showValue } from './copyable'

export type Message = {
  text: HTMLTextAreaElement
  encrypt: HTMLButtonElement
  note: HTMLElement
  ciphertext: Copyable
  paste: HTMLInputElement
  decrypt: HTMLButtonElement
  decrypted: Copyable
}

export type ActionState = {
  keySet: boolean
  // the keystream's length in bytes, known once a keyed orbit is derived
  cap: number | null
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
export function showActions(message: Message, { keySet, cap, busy }: ActionState): void {
  const bytes = messageBytes(message.text.value)
  let blocked = true
  if (!keySet) message.note.textContent = 'Set a secret key in Keys first'
  else if (cap === null) message.note.textContent = 'Waiting for the keyed orbit'
  else if (bytes > cap) message.note.textContent = `${bytes} bytes, over the ${cap} byte cap`
  else {
    message.note.textContent = `Uses ${bytes} of ${cap} keystream bytes`
    blocked = false
  }
  message.encrypt.disabled = blocked || busy
  message.decrypt.disabled = !keySet || busy || message.paste.value.trim() === ''
}

export function showCiphertext(message: Message, ciphertext: string): void {
  showValue(message.ciphertext, ciphertext, ciphertext.length / 2)
}

// null clears what an earlier decrypt showed
export function showDecrypted(message: Message, opened: KeyedOpened | null): void {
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
export function plaintextBytes({ plaintext, hex }: KeyedOpened): number {
  return hex ? plaintext.length / 2 : messageBytes(plaintext)
}
