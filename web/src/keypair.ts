// x25519 keypairs from webcrypto, as the hex src/threebody/api.py takes
const ALGORITHM = { name: 'X25519' }
// the der that wraps a bare 32 byte x25519 private key as pkcs8, which webcrypto imports
const PKCS8_PREFIX = '302e020100300506032b656e04220420'

export type Keypair = { privateKey: string; publicKey: string }

// webcrypto can lack x25519, and outside a secure context there is no webcrypto at all
export async function hasX25519(): Promise<boolean> {
  try {
    await crypto.subtle.generateKey(ALGORITHM, false, ['deriveBits'])
    return true
  } catch {
    return false
  }
}

export async function generateKeypair(): Promise<Keypair> {
  const pair = (await crypto.subtle.generateKey(ALGORITHM, true, ['deriveBits'])) as CryptoKeyPair
  return exported(pair.privateKey)
}

// any 32 bytes are an x25519 private key, which webcrypto clamps as the server does
export async function keypairFrom(privateKey: string): Promise<Keypair> {
  const der = Uint8Array.from((PKCS8_PREFIX + privateKey).match(/../g)!, (pair) =>
    parseInt(pair, 16),
  )
  const key = await crypto.subtle.importKey('pkcs8', der, ALGORITHM, true, ['deriveBits'])
  return exported(key)
}

// a private key's jwk carries its public key as x
async function exported(privateKey: CryptoKey): Promise<Keypair> {
  const { d, x } = await crypto.subtle.exportKey('jwk', privateKey)
  return { privateKey: base64urlToHex(d!), publicKey: base64urlToHex(x!) }
}

function base64urlToHex(text: string): string {
  const binary = atob(text.replace(/-/g, '+').replace(/_/g, '/'))
  return Array.from(binary, (char) => char.charCodeAt(0).toString(16).padStart(2, '0')).join('')
}
