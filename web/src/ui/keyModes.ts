import type { Keypair } from '../keypair'
import { type Key, masked } from './keys'

export type KeyMode = 'secret' | 'public'

export type KeyModes = {
  choices: Record<KeyMode, HTMLInputElement>
  blocks: Record<KeyMode, HTMLElement>
}

export const KEY_KINDS: Record<KeyMode, string> = {
  secret: 'Shared secret key',
  public: 'Public keys',
}

// a secret key both sides hold, or a keypair each; only the chosen kind's keys show
export function createKeyModes(
  container: HTMLElement,
  labels: Record<KeyMode, string>,
  onMode: (mode: KeyMode) => void,
): KeyModes {
  const group = document.createElement('div')
  group.className = 'key-modes'
  group.setAttribute('role', 'radiogroup')
  group.setAttribute('aria-label', 'Kind of keys')
  const modes: KeyModes = {
    choices: {} as Record<KeyMode, HTMLInputElement>,
    blocks: {} as Record<KeyMode, HTMLElement>,
  }
  for (const mode of ['secret', 'public'] as const) {
    const input = document.createElement('input')
    input.type = 'radio'
    input.name = 'key-mode'
    input.value = mode
    input.addEventListener('change', () => {
      showMode(modes, mode)
      onMode(mode)
    })
    const label = document.createElement('label')
    label.className = 'key-mode'
    label.append(input, labels[mode])
    group.append(label)
    modes.choices[mode] = input
    modes.blocks[mode] = document.createElement('div')
    modes.blocks[mode].className = 'key-block'
  }
  showMode(modes, 'secret')
  container.append(group, modes.blocks.secret, modes.blocks.public)
  return modes
}

// also for a decrypted ciphertext, whose format picks the kind of keys
export function showMode(modes: KeyModes, chosen: KeyMode): void {
  for (const mode of ['secret', 'public'] as const) {
    modes.choices[mode].checked = mode === chosen
    modes.blocks[mode].hidden = mode !== chosen
  }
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
