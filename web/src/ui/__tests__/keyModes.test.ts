import { beforeEach, describe, expect, it, vi } from 'vitest'
import type { Keypair } from '../../keypair'
import {
  KEY_KINDS,
  type KeyMode,
  type KeyModes,
  createKeyModes,
  keysSummary,
  showMode,
} from '../keyModes'

const KEY = { secret: 'ab12'.repeat(16), nonce: 'cd34'.repeat(8) }
const MINE: Keypair = { privateKey: 'ef56'.repeat(16), publicKey: '0a1b'.repeat(16) }
const THEIRS = '9f'.repeat(32)

let modes: KeyModes
let onMode: ReturnType<typeof vi.fn<(mode: KeyMode) => void>>

beforeEach(() => {
  document.body.innerHTML = ''
  onMode = vi.fn<(mode: KeyMode) => void>()
  modes = createKeyModes(document.body, KEY_KINDS, onMode)
})

function shown(): boolean[] {
  return [!modes.blocks.secret.hidden, !modes.blocks.public.hidden]
}

describe('the choice of keys', () => {
  it('is a labeled pair of radio buttons, starting on a shared secret key', () => {
    const group = document.querySelector('[role="radiogroup"]')!
    expect(group.getAttribute('aria-label')).toBe('Kind of keys')
    const labels = [...group.querySelectorAll('label')].map((label) => label.textContent)
    expect(labels).toEqual(['Shared secret key', 'Public keys'])
    expect(modes.choices.secret.checked).toBe(true)
    expect(shown()).toEqual([true, false])
  })

  it('shows only the chosen kind of keys and says which was chosen', () => {
    modes.choices.public.click()
    expect(onMode).toHaveBeenLastCalledWith('public')
    expect(shown()).toEqual([false, true])
    modes.choices.secret.click()
    expect(onMode).toHaveBeenLastCalledWith('secret')
    expect(shown()).toEqual([true, false])
  })

  it('can follow a decrypted ciphertext without counting as a choice', () => {
    showMode(modes, 'public')
    expect([modes.choices.secret.checked, modes.choices.public.checked]).toEqual([false, true])
    expect(shown()).toEqual([false, true])
    expect(onMode).not.toHaveBeenCalled()
  })
})

describe('the summary', () => {
  it.each([
    ['secret', null, MINE, THEIRS, 'No secret key'],
    ['secret', KEY, null, null, 'Secret key ab12… · nonce cd34…'],
    ['public', KEY, null, null, 'No keypair · no recipient'],
    ['public', null, MINE, null, 'Your key 0a1b… · no recipient'],
    ['public', null, MINE, MINE.publicKey, 'Your key 0a1b… · to yourself'],
    ['public', null, MINE, THEIRS, 'Your key 0a1b… · to 9f9f…'],
    ['public', null, null, THEIRS, 'No keypair · to 9f9f…'],
  ] as const)('in %s mode reads as expected', (mode, key, keypair, recipient, expected) => {
    const summary = keysSummary(mode, key, keypair, recipient)
    expect(summary).toBe(expected)
    expect(summary).not.toContain(MINE.privateKey.slice(0, 4))
  })
})
