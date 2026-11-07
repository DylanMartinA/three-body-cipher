import { keyedDecrypt, keyedEncrypt, publicKeyDecrypt, publicKeyEncrypt } from './api/client'
import type {
  KeyedDerivation,
  KeyedDeriveRequest,
  KeyedOpened,
  PublicKeyEncryptRequest,
  PublicKeyOpened,
} from './api/types'
import { byteCount } from './ui/format'
import type { KeyMode } from './ui/keyModes'
import { type Keystream, markMessage } from './ui/keystream'
import {
  type Message,
  messageBytes,
  plaintextBytes,
  showCiphertext,
  showDecrypted,
} from './ui/message'
import { type Status, showProgress, showStatus } from './ui/status'

// "3bp1", the public key format's tag, as hex
const PUBLIC_KEY_TAG = '33627031'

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
  // the page draws the keyed orbit a public key message came with
  onSealed: (request: PublicKeyEncryptRequest, orbit: KeyedDerivation) => void
  // the page shows the system, spread and nonce from a decrypted ciphertext's header, and the
  // keyed orbit when the server derived it
  onOpened: (opened: KeyedOpened) => void
  onOpenedWithOrbit: (opened: PublicKeyOpened) => void
  // Encrypt and Decrypt stay off while either runs
  onBusy: () => void
}

export function createFlows(
  status: Status,
  message: Message,
  keystream: Keystream,
  handlers: Pick<Flows, 'onNonceUsed' | 'onSealed' | 'onOpened' | 'onOpenedWithOrbit' | 'onBusy'>,
): Flows {
  return {
    status,
    message,
    keystream,
    usedNonces: new Set(),
    waitingMessage: null,
    encrypting: false,
    decrypting: false,
    ...handlers,
  }
}

export function isBusy(flows: Flows): boolean {
  return flows.encrypting || flows.waitingMessage !== null || flows.decrypting
}

// the key a ciphertext needs; anything but the public key format goes to the secret key, and the
// server says what is wrong with it
export function formatOf(ciphertext: string): KeyMode {
  return ciphertext.slice(0, PUBLIC_KEY_TAG.length).toLowerCase() === PUBLIC_KEY_TAG
    ? 'public'
    : 'secret'
}

// with the request that derived the keyed orbit on screen, so the ciphertext matches it
export function encrypt(flows: Flows, request: KeyedDeriveRequest, text: string): void {
  if (!flows.usedNonces.has(request.nonce)) {
    void sendEncrypt(flows, request, text, false)
    return
  }
  // a nonce never encrypts two messages, so a fresh one gets its keyed orbit first
  flows.waitingMessage = text
  flows.onNonceUsed()
}

// false when no message was waiting for this keyed orbit
export function encryptWaiting(flows: Flows, request: KeyedDeriveRequest): boolean {
  if (flows.waitingMessage === null) return false
  const text = flows.waitingMessage
  flows.waitingMessage = null
  void sendEncrypt(flows, request, text, true)
  return true
}

async function sendEncrypt(
  flows: Flows,
  request: KeyedDeriveRequest,
  text: string,
  afterFreshNonce: boolean,
): Promise<void> {
  flows.usedNonces.add(request.nonce)
  const answer = await busyWith(flows, 'encrypting', 'Encrypting', () =>
    keyedEncrypt({ ...request, message: text }),
  )
  if (answer === null) return
  const encrypted = showSealed(flows, answer.ciphertext, text)
  showStatus(flows.status, afterFreshNonce ? `${encrypted} with a fresh nonce` : encrypted, false)
}

// a fresh one-time key for every message, so there is no nonce to keep track of
export async function encryptToPublicKey(
  flows: Flows,
  request: PublicKeyEncryptRequest,
): Promise<void> {
  const answer = await busyWith(flows, 'encrypting', 'Encrypting with a one-time key', () =>
    publicKeyEncrypt(request),
  )
  if (answer === null) return
  flows.onSealed(request, answer.orbit)
  const encrypted = showSealed(flows, answer.ciphertext, request.message)
  showStatus(flows.status, `${encrypted} with a one-time key`, false)
}

// the page then loads the header's system, spread and nonce, which derive the keyed orbit; with
// the wrong key that is the wrong key's orbit
export async function decrypt(flows: Flows, secret: string, ciphertext: string): Promise<void> {
  const answer = await busyWith(flows, 'decrypting', 'Decrypting', () =>
    keyedDecrypt({ secret, ciphertext }),
  )
  if (answer === null) {
    showDecrypted(flows.message, null)
    return
  }
  showOpened(flows, answer)
  flows.usedNonces.add(answer.nonce)
  flows.onOpened(answer)
}

// with the wrong private key, the orbit that comes back is the one its secret key derives
export async function decryptWithPrivateKey(
  flows: Flows,
  privateKey: string,
  ciphertext: string,
): Promise<void> {
  const answer = await busyWith(flows, 'decrypting', 'Decrypting with your private key', () =>
    publicKeyDecrypt({ private_key: privateKey, ciphertext }),
  )
  if (answer === null) {
    showDecrypted(flows.message, null)
    return
  }
  showOpened(flows, answer)
  flows.onOpenedWithOrbit(answer)
  showStatus(
    flows.status,
    `Decrypted ${byteCount(plaintextBytes(answer))} with your private key`,
    false,
  )
}

// one at a time, with its progress on the status line; a failure goes there too, as null
async function busyWith<Answer>(
  flows: Flows,
  flag: 'encrypting' | 'decrypting',
  progress: string,
  send: () => Promise<Answer>,
): Promise<Answer | null> {
  flows[flag] = true
  flows.onBusy()
  showProgress(flows.status, progress)
  let answer: Answer | Error
  try {
    answer = await send()
  } catch (error) {
    answer = error as Error
  }
  flows[flag] = false
  flows.onBusy()
  // a malformed or tampered header comes back as the error's message
  if (answer instanceof Error) {
    showStatus(flows.status, answer.message, true)
    return null
  }
  return answer
}

function showSealed(flows: Flows, ciphertext: string, text: string): string {
  showCiphertext(flows.message, ciphertext)
  const bytes = messageBytes(text)
  markMessage(flows.keystream, bytes)
  return `Encrypted ${byteCount(bytes)}`
}

function showOpened(flows: Flows, opened: KeyedOpened): void {
  showDecrypted(flows.message, opened)
  markMessage(flows.keystream, plaintextBytes(opened))
}
