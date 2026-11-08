import type {
  BodyValues,
  KeyedDerivation,
  KeyedDecryptRequest,
  KeyedDeriveRequest,
  KeyedEncryptRequest,
  KeyedOpened,
  PublicKeyDecryptRequest,
  PublicKeyEncryptRequest,
  PublicKeyOpened,
  PublicKeySealed,
  Sealed,
  StartingSystem,
  SystemRequest,
  Validation,
} from './types'

export const NOT_RUNNING = 'The API is not running. Start it with uv run threebody serve'
export const UNREACHABLE = 'Could not reach the server'

export function startingSystems(): Promise<StartingSystem[]> {
  return request('/api/systems')
}

// drawn from a fresh seed the server keeps to itself
export function randomSystem(): Promise<BodyValues[]> {
  return request('/api/systems/random')
}

export function validate(body: SystemRequest): Promise<Validation> {
  return request('/api/validate', body)
}

export function keyedDerive(body: KeyedDeriveRequest): Promise<KeyedDerivation> {
  return request('/api/keyed/derive', body)
}

export function keyedEncrypt(body: KeyedEncryptRequest): Promise<Sealed> {
  return request('/api/keyed/encrypt', body)
}

export function keyedDecrypt(body: KeyedDecryptRequest): Promise<KeyedOpened> {
  return request('/api/keyed/decrypt', body)
}

// the server makes the one-time key, so the keyed orbit comes back with the ciphertext
export function publicKeyEncrypt(body: PublicKeyEncryptRequest): Promise<PublicKeySealed> {
  return request('/api/public-key/encrypt', body)
}

export function publicKeyDecrypt(body: PublicKeyDecryptRequest): Promise<PublicKeyOpened> {
  return request('/api/public-key/decrypt', body)
}

// keys and messages only ever travel in a POST body, never in the url
async function request<T>(path: string, body?: object): Promise<T> {
  const init = body && {
    method: 'POST',
    headers: { 'content-type': 'application/json' },
    body: JSON.stringify(body),
  }
  let response: Response
  try {
    response = await fetch(path, init)
  } catch {
    throw new Error(UNREACHABLE)
  }
  if (!response.ok) throw new Error(await errorMessage(response))
  return (await response.json()) as T
}

async function errorMessage(response: Response): Promise<string> {
  // vite's proxy answers 502 with an empty body when nothing listens on the api's port
  if (response.status === 502) return NOT_RUNNING
  // the api's own errors are {"detail": "..."}; anything else is a crash
  if (!response.headers.get('content-type')?.startsWith('application/json')) {
    return `The API failed with status ${response.status}`
  }
  const { detail } = (await response.json()) as { detail: string }
  return detail.charAt(0).toUpperCase() + detail.slice(1)
}
