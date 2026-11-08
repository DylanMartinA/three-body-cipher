// the sizes src/threebody/keyed.py expects
const SECRET_BYTES = 32
const NONCE_BYTES = 16
// enough to tell keys apart, few enough to give away nothing that matters
const SHOWN_DIGITS = 4

export type Key = { secret: string; nonce: string }

export type Keys = {
  shown: HTMLElement
  copy: HTMLButtonElement
  paste: HTMLInputElement
  nonce: HTMLElement
}

// the secret key lives only in this closure and in what onKey is handed; the page shows its
// first digits, and nothing here logs it or stores it
export function createKeys(
  container: HTMLElement,
  onKey: (key: Key) => void,
  report: (text: string, failed: boolean) => void,
): Keys {
  let secret = ''

  const shown = document.createElement('span')
  shown.className = 'key-value'
  const copy = document.createElement('button')
  copy.type = 'button'
  copy.textContent = 'Copy'
  copy.addEventListener('click', () => {
    void navigator.clipboard.writeText(secret).then(
      () => report('Copied the secret key', false),
      () => report('Could not copy to the clipboard', true),
    )
  })

  const generate = document.createElement('button')
  generate.type = 'button'
  generate.textContent = 'Generate'
  generate.setAttribute('aria-label', 'Generate a secret key')
  generate.addEventListener('click', () => {
    use(randomHex(SECRET_BYTES))
    report('Generated a secret key and a nonce', false)
  })

  // a password field, so a pasted key shows as dots until it is taken and cleared
  const paste = document.createElement('input')
  paste.type = 'password'
  paste.autocomplete = 'off'
  paste.spellcheck = false
  paste.placeholder = 'Paste a key'
  paste.setAttribute('aria-label', 'Paste a secret key')
  paste.addEventListener('input', () => {
    const text = paste.value.trim()
    if (/^[0-9a-fA-F]{64}$/.test(text)) {
      paste.value = ''
      paste.removeAttribute('aria-invalid')
      use(text.toLowerCase())
      report('Took the pasted secret key, with a new nonce', false)
    } else if (text === '') {
      paste.removeAttribute('aria-invalid')
    } else {
      paste.setAttribute('aria-invalid', 'true')
      report('A secret key is 64 hex digits', true)
    }
  })

  const nonce = document.createElement('span')
  nonce.className = 'key-value nonce'

  function use(next: string): void {
    secret = next
    const key = { secret, nonce: freshNonce() }
    shown.textContent = masked(secret)
    copy.disabled = false
    nonce.textContent = key.nonce
    onKey(key)
  }

  shown.textContent = 'None'
  copy.disabled = true
  nonce.textContent = 'None'
  container.append(
    row('Secret key', shown, copy),
    row('', generate, paste),
    row('Nonce', nonce),
    reloadNote(),
  )
  return { shown, copy, paste, nonce }
}

export function freshNonce(): string {
  return randomHex(NONCE_BYTES)
}

// for a nonce drawn after the key, since a nonce never encrypts two messages
export function showNonce(keys: Keys, nonce: string): void {
  keys.nonce.textContent = nonce
}

export function masked(secret: string): string {
  return `${secret.slice(0, SHOWN_DIGITS)}…`
}

// next to Copy, since nothing keeps a key past the page
export function reloadNote(): HTMLElement {
  const note = document.createElement('p')
  note.className = 'keys-note'
  note.textContent = 'Keys live only in this page and are lost on reload'
  return note
}

export function row(label: string, ...items: HTMLElement[]): HTMLElement {
  const element = document.createElement('div')
  element.className = 'key-row'
  const name = document.createElement('span')
  name.className = 'key-label'
  name.textContent = label
  element.append(name, ...items)
  return element
}

function randomHex(size: number): string {
  const bytes = crypto.getRandomValues(new Uint8Array(size))
  return Array.from(bytes, (byte) => byte.toString(16).padStart(2, '0')).join('')
}
