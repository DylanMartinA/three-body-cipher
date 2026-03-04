import type {
  DecryptRequest,
  DemoKeys,
  DeriveRequest,
  Derivation,
  EncryptRequest,
  Opened,
  RunRequest,
  Sealed,
  TwinRun,
} from './types'

export const NOT_RUNNING = 'The API is not running. Start it with uv run threebody serve'
export const UNREACHABLE = 'Could not reach the server'

export function demoKeys(): Promise<DemoKeys> {
  return request('/api/demo-keys')
}

export function derive(body: DeriveRequest): Promise<Derivation> {
  return request('/api/derive', body)
}

export function runTwins(body: RunRequest): Promise<TwinRun> {
  return request('/api/run', body)
}

export function encrypt(body: EncryptRequest): Promise<Sealed> {
  return request('/api/encrypt', body)
}

export function decrypt(body: DecryptRequest): Promise<Opened> {
  return request('/api/decrypt', body)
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
