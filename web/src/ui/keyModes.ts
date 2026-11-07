import type { Keypair } from '../keypair'
import { type Key, masked } from './keys'

export type KeyMode = 'secret' | 'public'

export type KeyModes = {
  choices: Record<KeyMode, HTMLInputElement>
  blocks: Record<KeyMode, HTMLElement>
}

const LABELS: Record<KeyMode, string> = { secret: 'Shared secret key', public: 'Public keys' }

// a secret key both sides hold, or a keypair each; only the chosen kind's keys show
export function createKeyModes(container: HTMLElement, onMode: (mode: KeyMode) => void): KeyModes {
  const group = document.createElement('div')
  group.className = 'key-modes'
  group.setAttribute('role', 'radiogroup')
  group.setAttribute('aria-label', 'Kind of keys')
  const choices = {} as Record<KeyMode, HTMLInputElement>
  const blocks = {} as Record<KeyMode, HTMLElement>
  for (const mode of ['secret', 'public'] as const) {
    const input = document.createElement('input')
    input.type = 'radio'
    input.name = 'key-mode'
    input.value = mode
    input.addEventListener('change', () => {
      show(mode)
      onMode(mode)
    })
    const label = document.createElement('label')
    label.className = 'key-mode'
    label.append(input, LABELS[mode])
    group.append(label)
    choices[mode] = input
    blocks[mode] = document.createElement('div')
    blocks[mode].className = 'key-block'
  }

  function show(chosen: KeyMode): void {
    for (const mode of ['secret', 'public'] as const) {
      choices[mode].checked = mode === chosen
      blocks[mode].hidden = mode !== chosen
    }
  }

  show('secret')
  container.append(group, blocks.secret, blocks.public)
  return { choices, blocks }
}

// the Keys section's one line when closed
export function keysSummary(
  mode: KeyMode,
  key: Key | null,
  keypair: Keypair | null,
  recipient: string | null,
): string {
  if (mode === 'secret') {
    if (key === null) return 'No secret key'
    return `Secret key ${masked(key.secret)} · nonce ${masked(key.nonce)}`
  }
  const yours = keypair === null ? 'No keypair' : `Your key ${masked(keypair.publicKey)}`
  if (recipient === null) return `${yours} · no recipient`
  if (recipient === keypair?.publicKey) return `${yours} · to yourself`
  return `${yours} · to ${masked(recipient)}`
}
