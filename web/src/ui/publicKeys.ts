import { type Keypair, generateKeypair, hasX25519, keypairFrom } from '../keypair'
import { type Copyable, button, copyable } from './copyable'
import { masked, reloadNote, row } from './keys'

// either kind of key, 32 bytes as hex
const KEY_HEX = /^[0-9a-fA-F]{64}$/

export type PublicKeys = {
  publicKey: Copyable
  shown: HTMLElement
  copy: HTMLButtonElement
  generate: HTMLButtonElement
  paste: HTMLInputElement
  missing: HTMLElement
  recipient: HTMLElement
  useMine: HTMLButtonElement
  recipientPaste: HTMLInputElement
}

// your keypair and the recipient's public key. The private key lives only in this closure and in
// what onKeypair is handed; the page shows its first digits, and nothing here logs it or stores
// it. Public keys show in full
export function createPublicKeys(
  container: HTMLElement,
  onKeypair: (keypair: Keypair) => void,
  onRecipient: (publicKey: string) => void,
  report: (text: string, failed: boolean) => void,
): PublicKeys {
  let keypair: Keypair | null = null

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
    void navigator.clipboard.writeText(keypair!.privateKey).then(
      () => report('Copied your private key', false),
      () => report('Could not copy to the clipboard', true),
    )
  })

  const generate = button('Generate')
  generate.setAttribute('aria-label', 'Generate a keypair')
  generate.addEventListener('click', () => {
    void generateKeypair().then((next) => {
      use(next)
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
    if (KEY_HEX.test(text)) {
      paste.value = ''
      paste.removeAttribute('aria-invalid')
      void keypairFrom(text.toLowerCase()).then((next) => {
        use(next)
        report('Took the pasted private key and worked out its public key', false)
      })
    } else if (text === '') {
      paste.removeAttribute('aria-invalid')
    } else {
      paste.setAttribute('aria-invalid', 'true')
      report('A private key is 64 hex digits', true)
    }
  })
  controls.append(row('Private key', shown, copy), row('', generate, paste), reloadNote())

  const missing = document.createElement('p')
  missing.className = 'keys-note'
  missing.textContent =
    "This browser's WebCrypto has no X25519, so there is no keypair here. You can still " +
    'encrypt to a recipient'
  missing.hidden = true

  const recipientLabel = document.createElement('span')
  recipientLabel.className = 'value-label'
  recipientLabel.textContent = "Recipient's public key"
  const useMine = button('Use mine')
  useMine.disabled = true
  useMine.addEventListener('click', () => {
    choose(keypair!.publicKey)
    report('Set the recipient to your own public key', false)
  })
  const recipientHead = document.createElement('div')
  recipientHead.className = 'value-head'
  recipientHead.append(recipientLabel, useMine)
  const recipient = document.createElement('p')
  recipient.className = 'value-lines hex'
  recipient.textContent = 'None'
  const recipientPaste = document.createElement('input')
  recipientPaste.type = 'text'
  recipientPaste.autocomplete = 'off'
  recipientPaste.spellcheck = false
  recipientPaste.placeholder = 'Paste a public key'
  recipientPaste.setAttribute('aria-label', "Paste the recipient's public key")
  recipientPaste.addEventListener('input', () => {
    const text = recipientPaste.value.trim()
    if (KEY_HEX.test(text)) {
      recipientPaste.value = ''
      recipientPaste.removeAttribute('aria-invalid')
      choose(text.toLowerCase())
      report("Took the recipient's public key", false)
    } else if (text === '') {
      recipientPaste.removeAttribute('aria-invalid')
    } else {
      recipientPaste.setAttribute('aria-invalid', 'true')
      report('A public key is 64 hex digits', true)
    }
  })
  const recipientRow = document.createElement('div')
  recipientRow.className = 'key-row'
  recipientRow.append(recipientPaste)

  function use(next: Keypair): void {
    keypair = next
    publicKey.value.textContent = next.publicKey
    publicKey.copy.disabled = false
    shown.textContent = masked(next.privateKey)
    copy.disabled = false
    useMine.disabled = false
    onKeypair(next)
  }

  function choose(next: string): void {
    recipient.textContent = next
    onRecipient(next)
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
  container.append(controls, missing, recipientHead, recipient, recipientRow)
  return {
    publicKey,
    shown,
    copy,
    generate,
    paste,
    missing,
    recipient,
    useMine,
    recipientPaste,
  }
}
