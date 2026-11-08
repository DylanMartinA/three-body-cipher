import { afterEach, describe, expect, it, vi } from 'vitest'
import { generateKeypair, hasX25519, keypairFrom } from '../keypair'

// the public key src/threebody/public_key.py works out for this private key
const PRIVATE = 'ab12'.repeat(16)
const PUBLIC = '5cdcf6054aedbb5ededf92c8d30984d11341fdc81020526009bec26bf4df244b'

afterEach(() => {
  vi.restoreAllMocks()
})

describe('a keypair', () => {
  it('is 32 random private bytes and their public key, both as hex', async () => {
    const keypair = await generateKeypair()
    expect(keypair.privateKey).toMatch(/^[0-9a-f]{64}$/)
    expect(keypair.publicKey).toMatch(/^[0-9a-f]{64}$/)
    expect(await keypairFrom(keypair.privateKey)).toEqual(keypair)
    expect((await generateKeypair()).privateKey).not.toBe(keypair.privateKey)
  })

  it('from a pasted private key has the public key the server works out', async () => {
    expect(await keypairFrom(PRIVATE)).toEqual({ privateKey: PRIVATE, publicKey: PUBLIC })
  })
})

describe('hasX25519', () => {
  it('is true where webcrypto has x25519, and false where generating one throws', async () => {
    expect(await hasX25519()).toBe(true)
    vi.spyOn(crypto.subtle, 'generateKey').mockRejectedValue(
      new DOMException('Unrecognized name', 'NotSupportedError'),
    )
    expect(await hasX25519()).toBe(false)
  })
})
