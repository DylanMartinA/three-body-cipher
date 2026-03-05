import { afterEach, describe, expect, it, vi } from 'vitest'
import { NOT_RUNNING, UNREACHABLE, decrypt, demoKeys, derive, encrypt, runTwins } from '../client'

const SEED = 'ab'.repeat(32)
const NONCE = 'cd'.repeat(16)

function stubFetch(response: Response | Error) {
  const fetch = vi.fn<typeof globalThis.fetch>(async () => {
    if (response instanceof Error) throw response
    return response.clone()
  })
  vi.stubGlobal('fetch', fetch)
  return fetch
}

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'content-type': 'application/json' },
  })
}

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('requests', () => {
  it('gets the demo keys', async () => {
    const keys = { seeds: ['demo seed 2'], nonces: [{ name: 'demo nonce 2', nonce: NONCE }] }
    const fetch = stubFetch(json(keys))
    expect(await demoKeys()).toEqual(keys)
    expect(fetch).toHaveBeenCalledWith('/api/demo-keys', undefined)
  })

  it('posts a key as json in the body', async () => {
    const fetch = stubFetch(json({}))
    await derive({ key: { seed: SEED, nonce: NONCE } })
    expect(fetch).toHaveBeenCalledWith('/api/derive', {
      method: 'POST',
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify({ key: { seed: SEED, nonce: NONCE } }),
    })
  })

  it('posts to each endpoint without putting anything in the url', async () => {
    const fetch = stubFetch(json({}))
    await runTwins({ preset: 'figure eight' })
    await encrypt({ key: { seed: SEED, nonce: NONCE }, message: 'hello' })
    await decrypt({ key: { seed: SEED }, ciphertext: NONCE })
    expect(fetch.mock.calls.map((call) => call[0])).toEqual([
      '/api/run',
      '/api/encrypt',
      '/api/decrypt',
    ])
  })
})

describe('errors', () => {
  it('reads the detail of an api error as a sentence', async () => {
    stubFetch(json({ detail: 'seed must be 32 bytes' }, 400))
    await expect(derive({ key: { seed: 'ab', nonce: NONCE } })).rejects.toThrow(
      'Seed must be 32 bytes',
    )
  })

  it('says how to start the api when the proxy finds nothing listening', async () => {
    stubFetch(new Response('', { status: 502 }))
    await expect(demoKeys()).rejects.toThrow(NOT_RUNNING)
  })

  it('gives the status when an error is not the api reporting a problem', async () => {
    stubFetch(new Response('Internal Server Error', { status: 500 }))
    await expect(demoKeys()).rejects.toThrow('The API failed with status 500')
  })

  it('says the server is unreachable when the request never gets an answer', async () => {
    stubFetch(new TypeError('Failed to fetch'))
    await expect(demoKeys()).rejects.toThrow(UNREACHABLE)
  })
})
