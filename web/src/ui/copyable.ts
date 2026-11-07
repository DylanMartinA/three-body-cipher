import { byteCount } from './format'

// a long value in a fixed number of lines, with Copy for all of it
export type Copyable = {
  label: HTMLElement
  size: HTMLElement
  copy: HTMLButtonElement
  value: HTMLElement
}

// what names the value for Copy and the status, as in "the ciphertext"
export function copyable(
  container: HTMLElement,
  name: string,
  what: string,
  report: (text: string, failed: boolean) => void,
): Copyable {
  const label = document.createElement('span')
  label.className = 'value-label'
  label.textContent = name
  const size = document.createElement('span')
  size.className = 'value-size'
  const copy = button('Copy')
  copy.disabled = true
  copy.setAttribute('aria-label', `Copy ${what}`)
  copy.addEventListener('click', () => {
    void navigator.clipboard.writeText(value.textContent).then(
      () => report(`Copied ${what}`, false),
      () => report('Could not copy to the clipboard', true),
    )
  })
  const head = document.createElement('div')
  head.className = 'value-head'
  head.append(label, size, copy)
  const value = document.createElement('p')
  value.className = 'value-lines'
  value.textContent = 'None'
  container.append(head, value)
  return { label, size, copy, value }
}

export function showValue(block: Copyable, value: string, bytes: number): void {
  block.value.textContent = value
  block.size.textContent = byteCount(bytes)
  block.copy.disabled = false
}

export function button(text: string): HTMLButtonElement {
  const element = document.createElement('button')
  element.type = 'button'
  element.textContent = text
  return element
}
