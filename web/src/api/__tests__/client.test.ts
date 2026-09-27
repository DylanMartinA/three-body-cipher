import { afterEach, describe, expect, it, vi } from 'vitest'
import type { BodyValues } from '../types'
import { NOT_RUNNING, UNREACHABLE, startingSystems, validate } from '../client'

const BODY: BodyValues = { mass: 1, x: 0.97, y: -0.24, z: 0, vx: 0.47, vy: 0.43, vz: 0 }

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
  it('gets the starting systems', async () => {
    const systems = [{ name: 'figure eight', system: [BODY, BODY, BODY] }]
    const fetch = stubFetch(json(systems))
    expect(await startingSystems()).toEqual(systems)
    expect(fetch).toHaveBeenCalledWith('/api/systems', undefined)
  })

  it('posts a system as json in the body', async () => {
    const fetch = stubFetch(json({}))
    await validate({ system: [BODY, BODY, BODY] })
    expect(fetch).toHaveBeenCalledWith('/api/validate', {
      method: 'POST',
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify({ system: [BODY, BODY, BODY] }),
    })
  })
})

describe('errors', () => {
  it('reads the detail of an api error as a sentence', async () => {
    stubFetch(json({ detail: 'bodies 1 and 3 start within 1e-05 of each other' }, 422))
    await expect(validate({ system: [BODY, BODY, BODY] })).rejects.toThrow(
      'Bodies 1 and 3 start within 1e-05 of each other',
    )
  })

  it('says how to start the api when the proxy finds nothing listening', async () => {
    stubFetch(new Response('', { status: 502 }))
    await expect(startingSystems()).rejects.toThrow(NOT_RUNNING)
  })

  it('gives the status when an error is not the api reporting a problem', async () => {
    stubFetch(new Response('Internal Server Error', { status: 500 }))
    await expect(startingSystems()).rejects.toThrow('The API failed with status 500')
  })

  it('says the server is unreachable when the request never gets an answer', async () => {
    stubFetch(new TypeError('Failed to fetch'))
    await expect(startingSystems()).rejects.toThrow(UNREACHABLE)
  })
})
