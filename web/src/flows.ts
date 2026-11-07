import { keyedDecrypt, keyedEncrypt } from './api/client'
import type { KeyedDeriveRequest, KeyedOpened, Sealed } from './api/types'
import type { Keyed } from './drawing'
import { type Keystream, markMessage } from './ui/keystream'
import {
  type Message,
  messageBytes,
  plaintextBytes,
  showCiphertext,
  showDecrypted,
} from './ui/message'
import { type Status, showProgress, showStatus } from './ui/status'

// Encrypt and Decrypt: what they send, and what the message section shows of the answer
export type Flows = {
  status: Status
  message: Message
  keystream: Keystream
  // every nonce that has encrypted a message, so none encrypts a second
  usedNonces: Set<string>
  // a message to encrypt once the keyed orbit for a fresh nonce is derived
  waitingMessage: string | null
  encrypting: boolean
  decrypting: boolean
  // the page gives the key a fresh nonce and derives its keyed orbit
  onNonceUsed: () => void
  // the page shows the system, spread and nonce from a decrypted ciphertext's header
  onOpened: (opened: KeyedOpened) => void
  // Encrypt and Decrypt stay off while either runs
  onBusy: () => void
}

export function createFlows(
  status: Status,
  message: Message,
  keystream: Keystream,
  onNonceUsed: () => void,
  onOpened: (opened: KeyedOpened) => void,
  onBusy: () => void,
): Flows {
  return {
    status,
    message,
    keystream,
    usedNonces: new Set(),
    waitingMessage: null,
    encrypting: false,
    decrypting: false,
    onNonceUsed,
    onOpened,
    onBusy,
  }
}

export function isBusy(flows: Flows): boolean {
  return flows.encrypting || flows.waitingMessage !== null || flows.decrypting
}

// with the request that derived the keyed orbit on screen, so the ciphertext matches it
export function encrypt(flows: Flows, keyed: Keyed, text: string): void {
  if (!flows.usedNonces.has(keyed.request.nonce)) {
    void sendEncrypt(flows, keyed.request, text, false)
    return
  }
  // a nonce never encrypts two messages, so a fresh one gets its keyed orbit first
  flows.waitingMessage = text
  flows.onNonceUsed()
}

// false when no message was waiting for this keyed orbit
export function encryptWaiting(flows: Flows, keyed: Keyed): boolean {
  if (flows.waitingMessage === null) return false
  const text = flows.waitingMessage
  flows.waitingMessage = null
  void sendEncrypt(flows, keyed.request, text, true)
  return true
}

async function sendEncrypt(
  flows: Flows,
  request: KeyedDeriveRequest,
  text: string,
  afterFreshNonce: boolean,
): Promise<void> {
  flows.usedNonces.add(request.nonce)
  flows.encrypting = true
  flows.onBusy()
  showProgress(flows.status, 'Encrypting')
  let answer: Sealed | Error
  try {
    answer = await keyedEncrypt({ ...request, message: text })
  } catch (error) {
    answer = error as Error
  }
  flows.encrypting = false
  flows.onBusy()
  if (answer instanceof Error) {
    showStatus(flows.status, answer.message, true)
    return
  }
  showCiphertext(flows.message, answer.ciphertext)
  const bytes = messageBytes(text)
  markMessage(flows.keystream, bytes)
  const encrypted = `Encrypted ${bytes} ${bytes === 1 ? 'byte' : 'bytes'}`
  showStatus(flows.status, afterFreshNonce ? `${encrypted} with a fresh nonce` : encrypted, false)
}

// the page then loads the header's system, spread and nonce, which derive the keyed orbit; with
// the wrong key that is the wrong key's orbit
export async function decrypt(flows: Flows, secret: string, ciphertext: string): Promise<void> {
  flows.decrypting = true
  flows.onBusy()
  showProgress(flows.status, 'Decrypting')
  let answer: KeyedOpened | Error
  try {
    answer = await keyedDecrypt({ secret, ciphertext })
  } catch (error) {
    answer = error as Error
  }
  flows.decrypting = false
  flows.onBusy()
  // a malformed or tampered header comes back as the error's message
  if (answer instanceof Error) {
    showDecrypted(flows.message, null)
    showStatus(flows.status, answer.message, true)
    return
  }
  showDecrypted(flows.message, answer)
  markMessage(flows.keystream, plaintextBytes(answer))
  flows.usedNonces.add(answer.nonce)
  flows.onOpened(answer)
}
