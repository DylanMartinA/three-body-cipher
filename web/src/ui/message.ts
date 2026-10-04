export type Message = {
  text: HTMLTextAreaElement
  encrypt: HTMLButtonElement
  note: HTMLElement
  ciphertext: HTMLElement
  size: HTMLElement
  copy: HTMLButtonElement
}

export type EncryptState = {
  keySet: boolean
  // the keystream's length in bytes, known once a keyed orbit is derived
  cap: number | null
  busy: boolean
}

const encoder = new TextEncoder()

export function createMessage(
  container: HTMLElement,
  onInput: () => void,
  onEncrypt: (text: string) => void,
  report: (text: string, failed: boolean) => void,
): Message {
  const text = document.createElement('textarea')
  text.className = 'message-text'
  text.rows = 3
  text.placeholder = 'Type a message'
  text.setAttribute('aria-label', 'Message')
  text.addEventListener('input', onInput)

  const encrypt = document.createElement('button')
  encrypt.type = 'button'
  encrypt.textContent = 'Encrypt'
  encrypt.addEventListener('click', () => onEncrypt(text.value))
  const note = document.createElement('span')
  note.className = 'message-note'
  const actions = document.createElement('div')
  actions.className = 'message-actions'
  actions.append(encrypt, note)

  const label = document.createElement('span')
  label.className = 'value-label'
  label.textContent = 'Ciphertext'
  const size = document.createElement('span')
  size.className = 'value-size'
  const copy = document.createElement('button')
  copy.type = 'button'
  copy.textContent = 'Copy'
  copy.disabled = true
  copy.addEventListener('click', () => {
    void navigator.clipboard.writeText(ciphertext.textContent).then(
      () => report('Copied the ciphertext', false),
      () => report('Could not copy to the clipboard', true),
    )
  })
  const head = document.createElement('div')
  head.className = 'value-head'
  head.append(label, size, copy)
  const ciphertext = document.createElement('p')
  ciphertext.className = 'value-lines hex'
  ciphertext.textContent = 'None'

  container.append(text, actions, head, ciphertext)
  return { text, encrypt, note, ciphertext, size, copy }
}

export function messageBytes(text: string): number {
  return encoder.encode(text).length
}

// Encrypt says what it would use, or why it can't run
export function showEncrypt(message: Message, { keySet, cap, busy }: EncryptState): void {
  const bytes = messageBytes(message.text.value)
  let blocked = true
  if (!keySet) message.note.textContent = 'Set a secret key in Keys first'
  else if (cap === null) message.note.textContent = 'Waiting for the keyed orbit'
  else if (bytes > cap) message.note.textContent = `${bytes} bytes, over the ${cap} byte cap`
  else {
    message.note.textContent = `Uses ${bytes} of ${cap} keystream bytes`
    blocked = false
  }
  message.encrypt.disabled = blocked || busy
}

export function showCiphertext(message: Message, ciphertext: string): void {
  message.ciphertext.textContent = ciphertext
  message.size.textContent = `${ciphertext.length / 2} bytes`
  message.copy.disabled = false
}
