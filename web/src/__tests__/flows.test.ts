import { describe, expect, it } from 'vitest'
import { formatOf } from '../flows'

describe('the format tag', () => {
  it.each([
    ['33627031abcd', 'public'],
    ['33627031ABCD', 'public'],
    ['33626b31abcd', 'secret'],
    ['ffffffff', 'secret'],
    ['3362', 'secret'],
  ])('of %s picks the %s key', (ciphertext, mode) => {
    expect(formatOf(ciphertext)).toBe(mode)
  })
})
