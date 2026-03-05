import { describe, expect, it, vi } from 'vitest'
import type { Derivation, Key } from '../api/types'
import { keyChooser } from '../keyChooser'

const demo2 = { demo_seed: 'demo seed 2', demo_nonce: 'demo nonce 2' }
const demo3 = { demo_seed: 'demo seed 3', demo_nonce: 'demo nonce 2' }
const random = { seed: 'ab'.repeat(32), nonce: 'cd'.repeat(16) }

function derivationFor(key: Key): Derivation {
  return { keystream: JSON.stringify(key) } as Derivation
}

// derivations that finish only when the test resolves or rejects them
function pending() {
  const settle = new Map<Key, { resolve: () => void; reject: (error: Error) => void }>()
  function derive(key: Key): Promise<Derivation> {
    return new Promise((resolve, reject) => {
      settle.set(key, { resolve: () => resolve(derivationFor(key)), reject })
    })
  }
  return { derive, settle }
}

function setup() {
  const { derive, settle } = pending()
  const show = vi.fn<(derivation: Derivation) => void>()
  const report = vi.fn<(text: string, failed: boolean) => void>()
  const choose = keyChooser({ derive, show, report })
  return { choose, settle, show, report }
}

describe('keyChooser', () => {
  it('says what it is deriving, then shows the result', async () => {
    const { choose, settle, show, report } = setup()
    const chosen = choose(demo2)
    expect(report).toHaveBeenLastCalledWith('Deriving demo seed 2 with demo nonce 2', false)
    expect(show).not.toHaveBeenCalled()
    settle.get(demo2)?.resolve()
    await chosen
    expect(show).toHaveBeenCalledWith(derivationFor(demo2))
    expect(report).toHaveBeenLastCalledWith('Showing demo seed 2 with demo nonce 2', false)
  })

  it('names a random key without its seed', async () => {
    const { choose, settle, report } = setup()
    const chosen = choose(random)
    settle.get(random)?.resolve()
    await chosen
    expect(report.mock.calls.map(([text]) => text)).toEqual([
      'Deriving a random key',
      'Showing a random key',
    ])
  })

  it('ignores a response that arrives after a newer choice', async () => {
    const { choose, settle, show, report } = setup()
    const first = choose(demo2)
    const second = choose(demo3)
    settle.get(demo3)?.resolve()
    await second
    settle.get(demo2)?.resolve()
    await first
    expect(show).toHaveBeenCalledTimes(1)
    expect(show).toHaveBeenCalledWith(derivationFor(demo3))
    expect(report).toHaveBeenLastCalledWith('Showing demo seed 3 with demo nonce 2', false)
  })

  it('keeps reporting the newer choice while an older one finishes first', async () => {
    const { choose, settle, show, report } = setup()
    const first = choose(demo2)
    void choose(demo3)
    settle.get(demo2)?.resolve()
    await first
    expect(show).not.toHaveBeenCalled()
    expect(report).toHaveBeenLastCalledWith('Deriving demo seed 3 with demo nonce 2', false)
  })

  it('reports an error in the status', async () => {
    const { choose, settle, show, report } = setup()
    const chosen = choose(demo2)
    settle.get(demo2)?.reject(new Error('The API is not running'))
    await chosen
    expect(show).not.toHaveBeenCalled()
    expect(report).toHaveBeenLastCalledWith('The API is not running', true)
  })

  it('ignores an error from a choice that has been replaced', async () => {
    const { choose, settle, report } = setup()
    const first = choose(demo2)
    void choose(demo3)
    settle.get(demo2)?.reject(new Error('Seed must be 32 bytes'))
    await first
    expect(report).toHaveBeenLastCalledWith('Deriving demo seed 3 with demo nonce 2', false)
  })
})
