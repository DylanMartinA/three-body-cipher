import { type Keypair, generateKeypair, hasX25519, keypairFrom } from '../keypair'
import { type Copyable, button, copyable } from './copyable'
import { masked, row } from './keys'

export type KeypairView = {
  publicKey: Copyable
  shown: HTMLElement
  copy: HTMLButtonElement
  generate: HTMLButtonElement
  paste: HTMLInputElement
  missing: HTMLElement
}

// the private key lives only in this closure; the page shows its first digits, and nothing here
// logs it or stores it. The public key is shown in full
export function createKeypair(
  container: HTMLElement,
  report: (text: string, failed: boolean) => void,
): KeypairView {
  let privateKey = ''

  const controls = document.createElement('div')
  const publicKey = copyable(controls, 'Your public key', 'your public key', report)
  publicKey.value.classList.add('hex')

  const shown = document.createElement('span')
  shown.className = 'key-value'
  shown.textContent = 'None'
  const copy = button('Copy')
  copy.disabled = true
  copy.setAttribute('aria-label', 'Copy your private key')
  copy.addEventListener('click', () => {
    void navigator.clipboard.writeText(privateKey).then(
      () => report('Copied your private key', false),
      () => report('Could not copy to the clipboard', true),
    )
  })

  const generate = button('Generate')
  generate.setAttribute('aria-label', 'Generate a keypair')
  generate.addEventListener('click', () => {
    void generateKeypair().then((keypair) => {
      use(keypair)
      report('Generated a keypair', false)
    })
  })

  const paste = document.createElement('input')
  paste.type = 'password'
  paste.autocomplete = 'off'
  paste.spellcheck = false
  paste.placeholder = 'Paste a key'
  paste.setAttribute('aria-label', 'Paste a private key')
  paste.addEventListener('input', () => {
    const text = paste.value.trim()
    if (/^[0-9a-fA-F]{64}$/.test(text)) {
      paste.value = ''
      paste.removeAttribute('aria-invalid')
      void keypairFrom(text.toLowerCase()).then((keypair) => {
        use(keypair)
        report('Took the pasted private key and worked out its public key', false)
      })
    } else if (text === '') {
      paste.removeAttribute('aria-invalid')
    } else {
      paste.setAttribute('aria-invalid', 'true')
      report('A private key is 64 hex digits', true)
    }
  })
  controls.append(row('Private key', shown, copy), row('', generate, paste))

  const missing = document.createElement('p')
  missing.className = 'keys-note'
  missing.textContent = "This browser's WebCrypto has no X25519, so it can't make keypairs"
  missing.hidden = true

  function use(keypair: Keypair): void {
    privateKey = keypair.privateKey
    publicKey.value.textContent = keypair.publicKey
    publicKey.copy.disabled = false
    shown.textContent = masked(privateKey)
    copy.disabled = false
  }

  // off until webcrypto is known to have x25519
  generate.disabled = true
  paste.disabled = true
  void hasX25519().then((available) => {
    generate.disabled = !available
    paste.disabled = !available
    controls.hidden = !available
    missing.hidden = available
  })
  container.append(controls, missing)
  return { publicKey, shown, copy, generate, paste, missing }
}
