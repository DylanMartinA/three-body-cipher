import { type Copyable, copyable, showValue } from '../ui/copyable'
import type { KeyMode } from '../ui/keyModes'
import { row } from '../ui/keys'
import type { SiteIndex } from './data'

// the demo key decrypts what this page encrypts; the wrong key shows what any other key gives
export type DecryptKey = 'demo' | 'wrong'

export type SiteKeys = { nonce: HTMLElement }

const DECRYPT_KEYS: Record<DecryptKey, string> = { demo: 'Demo key', wrong: 'Wrong key' }

// every key here is published with the page, so each shows in full and none is called secret
export function createSiteKeys(
  blocks: Record<KeyMode, HTMLElement>,
  index: SiteIndex,
  onDecryptKey: (key: DecryptKey) => void,
  report: (text: string, failed: boolean) => void,
): SiteKeys {
  const demo = copyable(blocks.secret, 'Demo key, published', 'the demo key', report)
  shownHex(demo, index.demo_key)
  const nonce = document.createElement('span')
  nonce.className = 'key-value nonce'
  const group = document.createElement('div')
  group.className = 'key-modes'
  group.setAttribute('role', 'radiogroup')
  group.setAttribute('aria-label', 'Decrypt with')
  for (const key of ['demo', 'wrong'] as const) {
    const input = document.createElement('input')
    input.type = 'radio'
    input.name = 'decrypt-key'
    input.value = key
    input.checked = key === 'demo'
    input.addEventListener('change', () => onDecryptKey(key))
    const label = document.createElement('label')
    label.className = 'key-mode'
    label.append(input, DECRYPT_KEYS[key])
    group.append(label)
  }
  blocks.secret.append(
    row('Nonce', nonce),
    row('Decrypt with', group),
    note('Both keys are published with this page, so anyone can decrypt with them'),
  )

  const privateKey = copyable(
    blocks.public,
    'Demo private key, published',
    'the demo private key',
    report,
  )
  shownHex(privateKey, index.public_key.private_key)
  const publicKey = copyable(blocks.public, 'Demo public key', 'the demo public key', report)
  shownHex(publicKey, index.public_key.public_key)
  blocks.public.append(note('Published with this page, so anyone can decrypt messages to it'))
  return { nonce }
}

// the nonce of the keyed orbit on screen
export function showNonce(keys: SiteKeys, nonce: string | null): void {
  keys.nonce.textContent = nonce ?? 'None'
}

function shownHex(block: Copyable, hex: string): void {
  block.value.classList.add('hex')
  showValue(block, hex, hex.length / 2)
}

export function note(text: string): HTMLElement {
  const element = document.createElement('p')
  element.className = 'keys-note'
  element.textContent = text
  return element
}
